import time
from datetime import datetime, timedelta
from typing import Annotated

from app.answering.dispatch import Dispatcher
from app.board.briefing import build_briefing
from app.board.notes import post_note_to_board
from app.core.auth import verify_person
from app.core.config import (
    ACTIVE_WINDOW_SECONDS,
    BOARD_LINK_SECONDS,
    SEARCH_RESULT_LIMIT,
)
from app.core.dependencies import (
    get_dispatcher,
    get_notifier,
    get_session,
)
from app.core.requests import NoteRequest, TextResponse
from app.core.types import Person
from app.db.agents import fetch_active_agents, fetch_viewer
from app.db.installs import fetch_plugin_installs
from app.db.search import search_board
from app.notify.notifiers import Notifier
from app.utils.formatting import render_active, render_installs, render_search
from app.utils.links import board_link
from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

router = APIRouter()


@router.post("/notes")
def post_note(
    body: NoteRequest,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
    notifier: Annotated[Notifier, Depends(get_notifier)],
    dispatcher: Annotated[Dispatcher, Depends(get_dispatcher)],
    background: BackgroundTasks,
) -> TextResponse:
    scan_wanted = post_note_to_board(
        session=session, email=person.email, note=body, notifier=notifier
    )
    if scan_wanted:
        dispatcher.scan(agent_id=body.agent_id, background=background)
    return TextResponse(text="Posted to the board.")


@router.get("/search")
def search(
    query: str,
    _person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
    repo: str = "",
) -> TextResponse:
    hits = search_board(
        session=session, query=query, repo=repo, limit=SEARCH_RESULT_LIMIT
    )
    return TextResponse(text=render_search(hits=hits))


@router.get("/active")
def active(
    repo: str,
    _person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
    agent_id: str = "",
) -> TextResponse:
    agents = fetch_active_agents(
        session=session,
        repo=repo,
        exclude_agent_id=agent_id,
        active_since=datetime.now().astimezone()
        - timedelta(seconds=ACTIVE_WINDOW_SECONDS),
    )
    return TextResponse(text=render_active(agents=agents))


@router.get("/briefing")
def briefing(
    repo: str,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
    agent_id: str = "",
) -> TextResponse:
    return TextResponse(
        text=build_briefing(
            session=session,
            viewer=fetch_viewer(
                session=session, agent_id=agent_id, email=person.email
            ),
            repo=repo,
        )
    )


@router.get("/installs")
def installs(
    _person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
) -> TextResponse:
    return TextResponse(
        text=render_installs(installs=fetch_plugin_installs(session=session))
    )


@router.get("/board-link")
def link(
    person: Annotated[Person, Depends(verify_person)],
) -> TextResponse:
    return TextResponse(
        text=board_link(
            until=int(time.time()) + BOARD_LINK_SECONDS, email=person.email
        )
    )
