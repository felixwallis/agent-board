import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import anthropic
from app.answering.answer import AnsweringContext
from app.answering.dispatch import (
    CloudTasksDispatcher,
    Dispatcher,
    InlineDispatcher,
)
from app.answering.summarize import SummaryContext
from app.core.auth import GoogleTokenVerifier
from app.core.config import (
    ANTHROPIC_API_KEY,
    DB_URL,
    DISPATCH_MODE,
    ENVIRONMENT,
    GITHUB_TOKEN,
    NOTIFIER,
    SERVICE_URL,
    SLACK_BOT_TOKEN,
    SLACK_MIRROR_CHANNEL,
    TASK_DISPATCH_DEADLINE_SECONDS,
    TASKS_QUEUE,
    TASKS_SERVICE_ACCOUNT,
    TEAMMATE_AUDIENCES,
    TOKEN_CACHE_SIZE,
)
from app.core.dependencies import get_plugin_version
from app.core.logging import setup_logging
from app.core.types import BoardException
from app.db.migrations import apply_migrations
from app.db.tables import Base
from app.endpoints import (
    board,
    health,
    keys,
    pages,
    projects,
    questions,
    sessions,
    slack,
    tasks,
)
from app.notify.notifiers import LogNotifier, Notifier, SlackNotifier
from app.notify.slack_client import SlackClient
from fastapi import Depends, FastAPI
from fastapi.requests import Request
from fastapi.responses import JSONResponse
from google.cloud import tasks_v2
from sqlalchemy import create_engine

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    setup_logging(use_json=ENVIRONMENT != "local")
    engine = create_engine(DB_URL, pool_pre_ping=True, pool_recycle=300)
    Base.metadata.create_all(engine)
    apply_migrations(engine=engine)
    notifier = build_notifier()
    answering_context = AnsweringContext(
        engine=engine, notifier=notifier, github_token=GITHUB_TOKEN
    )
    anthropic_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    summary_context = SummaryContext(
        engine=engine, anthropic_client=anthropic_client, notifier=notifier
    )
    _app.state.engine = engine
    _app.state.notifier = notifier
    _app.state.answering_context = answering_context
    _app.state.summary_context = summary_context
    _app.state.dispatcher = build_dispatcher(
        answering_context=answering_context,
        summary_context=summary_context,
    )
    _app.state.teammate_verifier = GoogleTokenVerifier(
        audience=TEAMMATE_AUDIENCES, cache_size=TOKEN_CACHE_SIZE
    )
    _app.state.task_verifier = GoogleTokenVerifier(
        audience=SERVICE_URL, cache_size=TOKEN_CACHE_SIZE
    )
    yield
    engine.dispose()


def build_notifier() -> Notifier:
    match NOTIFIER:
        case "slack":
            return SlackNotifier(
                client=SlackClient(bot_token=SLACK_BOT_TOKEN),
                channel=SLACK_MIRROR_CHANNEL,
            )
        case "log":
            return LogNotifier()
    raise BoardException(message=f"Unknown NOTIFIER {NOTIFIER}")


def build_dispatcher(
    answering_context: AnsweringContext,
    summary_context: SummaryContext,
) -> Dispatcher:
    match DISPATCH_MODE:
        case "cloud_tasks":
            return CloudTasksDispatcher(
                client=tasks_v2.CloudTasksClient(),
                queue=TASKS_QUEUE,
                service_url=SERVICE_URL,
                service_account=TASKS_SERVICE_ACCOUNT,
                deadline_seconds=TASK_DISPATCH_DEADLINE_SECONDS,
            )
        case "inline":
            return InlineDispatcher(
                answering_context=answering_context,
                summary_context=summary_context,
            )
    raise BoardException(message=f"Unknown DISPATCH_MODE {DISPATCH_MODE}")


app = FastAPI(lifespan=lifespan)

for router in (
    sessions.router,
    board.router,
    questions.router,
    keys.router,
    projects.router,
):
    app.include_router(
        router, prefix="/api", dependencies=[Depends(get_plugin_version)]
    )

app.include_router(tasks.router)
app.include_router(slack.router)
app.include_router(health.router)
app.include_router(pages.router)


@app.exception_handler(BoardException)
async def board_exception_handler(
    _request: Request, exc: BoardException
) -> JSONResponse:
    logger.error(f"Board exception: {exc.message}")
    return JSONResponse(
        content={"message": exc.message}, status_code=exc.status_code
    )
