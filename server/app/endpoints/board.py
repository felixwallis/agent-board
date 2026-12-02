from datetime import datetime, timedelta
from typing import Annotated

from app.answering.dispatch import Dispatcher
from app.board.briefing import build_briefing
from app.board.notes import post_note_to_board
from app.core.auth import verify_teammate
from app.core.config import ACTIVE_WINDOW_SECONDS, SEARCH_RESULT_LIMIT
from app.core.dependencies import (
    get_dispatcher,
    get_notifier,
    get_plugin_version,
    get_session,
)
from app.core.requests import NoteRequest, TextResponse
from app.core.types import Teammate
from app.db.installs import fetch_plugin_installs
from app.db.search import search_board
from app.db.sessions import fetch_active_sessions, fetch_latest_session_id
from app.notify.notifiers import Notifier
from app.utils.formatting import render_active, render_installs, render_search
from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

router = APIRouter()


@router.post("/notes")
def post_note(
    body: NoteRequest,
    teammate: Annotated[Teammate, Depends(verify_teammate)],
    session: Annotated[Session, Depends(get_session)],
    notifier: Annotated[Notifier, Depends(get_notifier)],
    dispatcher: Annotated[Dispatcher, Depends(get_dispatcher)],
    background: BackgroundTasks,
) -> TextResponse:
    post_note_to_board(
        session=session, email=teammate.email, note=body, notifier=notifier
    )
    session_id = fetch_latest_session_id(
        session=session, email=teammate.email, repo=body.repo
    )
    if session_id is not None:
        dispatcher.scan(session_id=session_id, background=background)
    return TextResponse(text="Posted to the board.")


@router.get("/search")
def search(
    query: str,
    _teammate: Annotated[Teammate, Depends(verify_teammate)],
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
    _teammate: Annotated[Teammate, Depends(verify_teammate)],
    session: Annotated[Session, Depends(get_session)],
    session_id: str = "",
) -> TextResponse:
    sessions = fetch_active_sessions(
        session=session,
        repo=repo,
        exclude_session_id=session_id,
        active_since=datetime.now().astimezone()
        - timedelta(seconds=ACTIVE_WINDOW_SECONDS),
    )
    return TextResponse(text=render_active(sessions=sessions))


@router.get("/briefing")
def briefing(
    repo: str,
    teammate: Annotated[Teammate, Depends(verify_teammate)],
    session: Annotated[Session, Depends(get_session)],
    plugin_version: Annotated[str, Depends(get_plugin_version)],
    session_id: str = "",
) -> TextResponse:
    return TextResponse(
        text=build_briefing(
            session=session,
            email=teammate.email,
            repo=repo,
            session_id=session_id,
            plugin_version=plugin_version,
        )
    )


@router.get("/installs")
def installs(
    _teammate: Annotated[Teammate, Depends(verify_teammate)],
    session: Annotated[Session, Depends(get_session)],
) -> TextResponse:
    return TextResponse(
        text=render_installs(installs=fetch_plugin_installs(session=session))
    )
