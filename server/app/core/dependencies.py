from collections.abc import Generator
from typing import Annotated

from app.answering.answer import AnsweringContext
from app.answering.dispatch import Dispatcher
from app.answering.summarize import SummaryContext
from app.core.auth import verify_person
from app.core.config import MINIMUM_PLUGIN_VERSION, PLUGIN_UPDATE_COMMAND
from app.core.types import BoardException, Person
from app.db.installs import save_plugin_version
from app.notify.notifiers import Notifier
from app.utils.versions import version_is_supported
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
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
    x_agent_board_version: Annotated[str, Header(max_length=50)] = "",
) -> str:
    save_plugin_version(
        session=session, email=person.email, version=x_agent_board_version
    )
    if not version_is_supported(
        version=x_agent_board_version, minimum=MINIMUM_PLUGIN_VERSION
    ):
        raise BoardException(
            message="This board needs agent-board plugin "
            f"{MINIMUM_PLUGIN_VERSION} or later, and this one is "
            f"{x_agent_board_version or 'older than 0.10.2'}. Run "
            f"`{PLUGIN_UPDATE_COMMAND}`, then start a new session.",
            status_code=426,
        )
    return x_agent_board_version
