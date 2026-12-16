import logging
from datetime import timedelta
from typing import Protocol
from uuid import UUID

from app.answering.answer import AnsweringContext, answer_question
from app.answering.connections import scan_org
from app.answering.summarize import SummaryContext, summarize_agent
from fastapi import BackgroundTasks
from google.api_core.exceptions import AlreadyExists
from google.cloud import tasks_v2

logger = logging.getLogger(__name__)


class Dispatcher(Protocol):
    def answer(
        self, question_id: UUID, background: BackgroundTasks
    ) -> None: ...

    def summarize(self, agent_id: str, background: BackgroundTasks) -> None: ...

    def scan(self, agent_id: str, background: BackgroundTasks) -> None: ...


class InlineDispatcher:
    def __init__(
        self,
        answering_context: AnsweringContext,
        summary_context: SummaryContext,
    ):
        self._answering_context = answering_context
        self._summary_context = summary_context

    def answer(self, question_id: UUID, background: BackgroundTasks) -> None:
        background.add_task(
            answer_question,
            question_id=question_id,
            context=self._answering_context,
        )

    def summarize(self, agent_id: str, background: BackgroundTasks) -> None:
        background.add_task(
            summarize_agent,
            agent_id=agent_id,
            context=self._summary_context,
        )

    def scan(self, agent_id: str, background: BackgroundTasks) -> None:
        background.add_task(
            scan_org,
            agent_id=agent_id,
            engine=self._summary_context.engine,
            client=self._summary_context.anthropic_client,
            notifier=self._summary_context.notifier,
        )


class CloudTasksDispatcher:
    def __init__(
        self,
        client: tasks_v2.CloudTasksClient,
        queue: str,
        service_url: str,
        service_account: str,
        deadline_seconds: int,
    ):
        self._client = client
        self._queue = queue
        self._service_url = service_url
        self._service_account = service_account
        self._deadline_seconds = deadline_seconds

    def answer(self, question_id: UUID, background: BackgroundTasks) -> None:
        self._create(
            path=f"/tasks/answer/{question_id}", name=f"answer-{question_id}"
        )

    def summarize(self, agent_id: str, background: BackgroundTasks) -> None:
        self._create(path=f"/tasks/summarize/{agent_id}", name="")

    def scan(self, agent_id: str, background: BackgroundTasks) -> None:
        self._create(path=f"/tasks/scan/{agent_id}", name="")

    def _create(self, path: str, name: str) -> None:
        task = tasks_v2.Task(
            http_request=tasks_v2.HttpRequest(
                http_method=tasks_v2.HttpMethod.POST,
                url=f"{self._service_url}{path}",
                oidc_token=tasks_v2.OidcToken(
                    service_account_email=self._service_account,
                    audience=self._service_url,
                ),
            ),
            dispatch_deadline=timedelta(seconds=self._deadline_seconds),
            name=f"{self._queue}/tasks/{name}" if name else "",
        )
        try:
            self._client.create_task(parent=self._queue, task=task)
        except AlreadyExists:
            logger.info(f"Task {name} already exists")
