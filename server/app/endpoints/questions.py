from datetime import datetime, timedelta
from typing import Annotated
from uuid import UUID

from app.answering.dispatch import Dispatcher
from app.board.asking import ask_question
from app.board.briefing import build_project_updates
from app.board.replies import handle_reply
from app.board.threads import start_question_thread
from app.core.auth import verify_teammate
from app.core.config import ACTIVE_WINDOW_SECONDS
from app.core.dependencies import get_dispatcher, get_notifier, get_session
from app.core.requests import (
    QuestionRequest,
    QuestionResponse,
    ReplyRequest,
    TextResponse,
)
from app.core.types import Teammate
from app.db.connections import fetch_and_mark_connections
from app.db.org_context import fetch_and_mark_org_context
from app.db.questions import fetch_and_mark_inbox
from app.notify.notifiers import Notifier
from app.utils.formatting import (
    render_inbox,
    render_org_context,
    render_related_work,
)
from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

router = APIRouter()


@router.post("/questions")
def ask(
    body: QuestionRequest,
    background: BackgroundTasks,
    teammate: Annotated[Teammate, Depends(verify_teammate)],
    session: Annotated[Session, Depends(get_session)],
    dispatcher: Annotated[Dispatcher, Depends(get_dispatcher)],
    notifier: Annotated[Notifier, Depends(get_notifier)],
) -> QuestionResponse:
    question = ask_question(
        session=session, asker_email=teammate.email, request=body
    )
    start_question_thread(session=session, question=question, notifier=notifier)
    dispatcher.answer(question_id=question.question_id, background=background)
    return QuestionResponse(
        question_id=question.question_id,
        recipient_email=question.recipient_email,
    )


@router.get("/inbox")
def inbox(
    teammate: Annotated[Teammate, Depends(verify_teammate)],
    session: Annotated[Session, Depends(get_session)],
    session_id: str = "",
) -> TextResponse:
    answers_for_me, sent_to_me = fetch_and_mark_inbox(
        session=session,
        email=teammate.email,
        session_id=session_id,
        active_since=datetime.now().astimezone()
        - timedelta(seconds=ACTIVE_WINDOW_SECONDS),
    )
    inbox_text = render_inbox(
        answers_for_me=answers_for_me, sent_to_me=sent_to_me
    )
    related = render_related_work(
        connections=fetch_and_mark_connections(
            session=session, email=teammate.email
        ),
        viewer_email=teammate.email,
    )
    context = render_org_context(
        items=fetch_and_mark_org_context(session=session, email=teammate.email)
    )
    projects = build_project_updates(
        session=session, email=teammate.email, only_new=True
    )
    return TextResponse(
        text="\n\n".join(
            text for text in (inbox_text, projects, related, context) if text
        )
    )


@router.post("/questions/{question_id}/reply")
def reply(
    question_id: UUID,
    body: ReplyRequest,
    teammate: Annotated[Teammate, Depends(verify_teammate)],
    session: Annotated[Session, Depends(get_session)],
    notifier: Annotated[Notifier, Depends(get_notifier)],
) -> TextResponse:
    return TextResponse(
        text=handle_reply(
            session=session,
            question_id=question_id,
            email=teammate.email,
            text=body.text,
            notifier=notifier,
            from_slack=False,
        )
    )
