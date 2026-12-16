from typing import Annotated
from uuid import UUID

from app.answering.answer import AnsweringContext, answer_question
from app.answering.connections import scan_org
from app.answering.summarize import SummaryContext, summarize_agent
from app.board.reminders import send_due_reminders, send_team_nudges
from app.core.auth import verify_task_caller
from app.core.dependencies import (
    get_answering_context,
    get_notifier,
    get_session,
    get_summary_context,
)
from app.notify.notifiers import Notifier
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

router = APIRouter(prefix="/tasks", dependencies=[Depends(verify_task_caller)])


@router.post("/answer/{question_id}")
def answer(
    question_id: UUID,
    context: Annotated[AnsweringContext, Depends(get_answering_context)],
) -> dict[str, str]:
    answer_question(question_id=question_id, context=context)
    return {"status": "ok"}


@router.post("/summarize/{agent_id}")
def summarize(
    agent_id: str,
    context: Annotated[SummaryContext, Depends(get_summary_context)],
) -> dict[str, str]:
    summarize_agent(agent_id=agent_id, context=context)
    return {"status": "ok"}


@router.post("/sweep")
def sweep(
    session: Annotated[Session, Depends(get_session)],
    notifier: Annotated[Notifier, Depends(get_notifier)],
) -> dict[str, int]:
    return {
        "reminders": send_due_reminders(session=session, notifier=notifier),
        "team_nudges": send_team_nudges(session=session, notifier=notifier),
    }


@router.post("/scan/{agent_id}")
def scan(
    agent_id: str,
    context: Annotated[SummaryContext, Depends(get_summary_context)],
) -> dict[str, str]:
    scan_org(
        agent_id=agent_id,
        engine=context.engine,
        client=context.anthropic_client,
        notifier=context.notifier,
    )
    return {"status": "ok"}
