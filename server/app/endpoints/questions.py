from typing import Annotated
from uuid import UUID

from app.answering.dispatch import Dispatcher
from app.board.asking import ask_question
from app.board.briefing import build_inbox
from app.board.replies import handle_reply
from app.board.threads import start_question_thread
from app.core.auth import verify_person
from app.core.dependencies import get_dispatcher, get_notifier, get_session
from app.core.requests import (
    QuestionRequest,
    QuestionResponse,
    ReplyRequest,
    TextResponse,
)
from app.core.types import Person
from app.db.agents import fetch_viewer
from app.notify.notifiers import Notifier
from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

router = APIRouter()


@router.post("/questions")
def ask(
    body: QuestionRequest,
    background: BackgroundTasks,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
    dispatcher: Annotated[Dispatcher, Depends(get_dispatcher)],
    notifier: Annotated[Notifier, Depends(get_notifier)],
) -> QuestionResponse:
    question = ask_question(
        session=session, asker_email=person.email, request=body
    )
    start_question_thread(session=session, question=question, notifier=notifier)
    dispatcher.answer(question_id=question.question_id, background=background)
    return QuestionResponse(
        question_id=question.question_id,
        recipient_email=question.recipient_email,
    )


@router.get("/inbox")
def inbox(
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
    agent_id: str = "",
) -> TextResponse:
    return TextResponse(
        text=build_inbox(
            session=session,
            viewer=fetch_viewer(
                session=session, agent_id=agent_id, email=person.email
            ),
        )
    )


@router.post("/questions/{question_id}/reply")
def reply(
    question_id: UUID,
    body: ReplyRequest,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
    notifier: Annotated[Notifier, Depends(get_notifier)],
) -> TextResponse:
    return TextResponse(
        text=handle_reply(
            session=session,
            question_id=question_id,
            email=person.email,
            text=body.text,
            notifier=notifier,
            from_slack=False,
        )
    )
