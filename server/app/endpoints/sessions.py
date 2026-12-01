from typing import Annotated

from app.answering.dispatch import Dispatcher
from app.board.briefing import build_briefing
from app.core.auth import verify_teammate
from app.core.config import SUMMARY_INTERVAL_SECONDS
from app.core.dependencies import (
    get_dispatcher,
    get_plugin_version,
    get_session,
)
from app.core.requests import (
    SessionIdRequest,
    SessionPlaceRequest,
    SessionTurnRequest,
    TextResponse,
)
from app.core.types import Teammate
from app.db.sessions import (
    delete_session,
    save_session_end,
    save_session_start,
    save_session_turn,
)
from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

router = APIRouter(prefix="/sessions")


@router.post("/start")
def start_session(
    body: SessionPlaceRequest,
    teammate: Annotated[Teammate, Depends(verify_teammate)],
    session: Annotated[Session, Depends(get_session)],
    plugin_version: Annotated[str, Depends(get_plugin_version)],
) -> TextResponse:
    save_session_start(session=session, email=teammate.email, place=body)
    return TextResponse(
        text=build_briefing(
            session=session,
            email=teammate.email,
            repo=body.repo,
            session_id=body.session_id,
            plugin_version=plugin_version,
        )
    )


@router.post("/turn")
def record_turn(
    body: SessionTurnRequest,
    background: BackgroundTasks,
    teammate: Annotated[Teammate, Depends(verify_teammate)],
    session: Annotated[Session, Depends(get_session)],
    dispatcher: Annotated[Dispatcher, Depends(get_dispatcher)],
) -> TextResponse:
    summary_due = save_session_turn(
        session=session,
        email=teammate.email,
        turn=body,
        summary_interval_seconds=SUMMARY_INTERVAL_SECONDS,
    )
    if summary_due:
        dispatcher.summarize(session_id=body.session_id, background=background)
    return TextResponse(text="")


@router.post("/end")
def end_session(
    body: SessionPlaceRequest,
    background: BackgroundTasks,
    teammate: Annotated[Teammate, Depends(verify_teammate)],
    session: Annotated[Session, Depends(get_session)],
    dispatcher: Annotated[Dispatcher, Depends(get_dispatcher)],
) -> TextResponse:
    summary_due = save_session_end(
        session=session, email=teammate.email, place=body
    )
    if summary_due:
        dispatcher.summarize(session_id=body.session_id, background=background)
    return TextResponse(text="")


@router.post("/forget")
def forget_session(
    body: SessionIdRequest,
    teammate: Annotated[Teammate, Depends(verify_teammate)],
    session: Annotated[Session, Depends(get_session)],
) -> TextResponse:
    delete_session(
        session=session, email=teammate.email, session_id=body.session_id
    )
    return TextResponse(text="This session is off the team board.")
