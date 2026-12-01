from collections.abc import Generator
from typing import Annotated

from app.answering.answer import AnsweringContext
from app.answering.dispatch import Dispatcher
from app.answering.summarize import SummaryContext
from app.core.auth import verify_teammate
from app.core.types import Teammate
from app.db.installs import save_plugin_version
from app.notify.notifiers import Notifier
from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session


def get_session(request: Request) -> Generator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


def get_dispatcher(request: Request) -> Dispatcher:
    return request.app.state.dispatcher


def get_notifier(request: Request) -> Notifier:
    return request.app.state.notifier


def get_answering_context(request: Request) -> AnsweringContext:
    return request.app.state.answering_context


def get_summary_context(request: Request) -> SummaryContext:
    return request.app.state.summary_context


def get_plugin_version(
    teammate: Annotated[Teammate, Depends(verify_teammate)],
    session: Annotated[Session, Depends(get_session)],
    x_agent_board_version: Annotated[str, Header(max_length=50)] = "",
) -> str:
    save_plugin_version(
        session=session, email=teammate.email, version=x_agent_board_version
    )
    return x_agent_board_version
