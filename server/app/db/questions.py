from datetime import datetime
from uuid import UUID

from app.core.requests import QuestionRequest
from app.core.types import (
    BoardException,
    QuestionRecord,
    StandInAnswer,
    ThreadMessage,
)
from app.db.tables import QuestionMessages, Questions, Sessions
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session


def save_question(
    session: Session,
    asker_email: str,
    recipient_email: str,
    request: QuestionRequest,
) -> QuestionRecord:
    row = Questions(
        asker_email=asker_email,
        asker_session_id=request.session_id,
        recipient_email=recipient_email,
        repo=request.repo,
        text=request.text,
        blocking=request.blocking,
        project_id=request.project_id,
        status="pending",
        sources=[],
    )
    session.add(row)
    session.commit()
    return to_question_record(row=row)


def count_questions_since(
    session: Session, asker_email: str, since: datetime
) -> int:
    count = session.scalar(
        select(func.count())
        .select_from(Questions)
        .where(Questions.asker_email == asker_email)
        .where(Questions.created_at >= since)
    )
    return count or 0


def fetch_question(session: Session, question_id: UUID) -> QuestionRecord:
    return to_question_record(
        row=fetch_question_row(session=session, question_id=question_id)
    )


def fetch_question_by_thread(
    session: Session, slack_thread_ts: str
) -> QuestionRecord | None:
    row = session.scalar(
        select(Questions).where(Questions.slack_thread_ts == slack_thread_ts)
    )
    return None if row is None else to_question_record(row=row)


def save_stand_in_answer(
    session: Session, question_id: UUID, answer: StandInAnswer
) -> QuestionRecord:
    row = fetch_question_row(session=session, question_id=question_id)
    row.status = "answered"
    row.answer = answer.answer
    row.summary = answer.summary
    row.answered_by = "stand_in"
    row.sources = list(answer.sources)
    row.answered_at = datetime.now().astimezone()
    session.commit()
    return to_question_record(row=row)


def save_escalation(
    session: Session, question_id: UUID, answer: StandInAnswer
) -> QuestionRecord:
    row = fetch_question_row(session=session, question_id=question_id)
    row.status = "escalated"
    row.stand_in_guess = answer.answer
    row.summary = answer.summary
    row.sources = list(answer.sources)
    start_waiting(row=row)
    session.commit()
    return to_question_record(row=row)


def save_slack_thread(
    session: Session, question_id: UUID, channel: str, thread_ts: str
) -> None:
    row = fetch_question_row(session=session, question_id=question_id)
    row.slack_channel = channel
    row.slack_thread_ts = thread_ts
    session.commit()


def save_reply(
    session: Session, question_id: UUID, email: str, text: str
) -> QuestionRecord:
    row = fetch_question_row(session=session, question_id=question_id)
    if email not in (row.asker_email, row.recipient_email):
        raise BoardException(
            message="Only the asker and the person asked can reply",
            status_code=403,
        )
    if email == row.recipient_email:
        row.asker_seen = False
        row.waiting_since = None
        row.status = "answered"
        row.answer = text
        row.answered_by = "human"
        row.answered_at = datetime.now().astimezone()
    else:
        row.recipient_seen = False
    row.messages.append(QuestionMessages(author_email=email, text=text))
    session.commit()
    return to_question_record(row=row)


def start_waiting(row: Questions) -> None:
    row.waiting_since = datetime.now().astimezone()
    row.mentioned = False


def fetch_due_reminders(
    session: Session, waiting_before: datetime
) -> tuple[QuestionRecord, ...]:
    rows = session.scalars(
        select(Questions)
        .where(Questions.status == "escalated")
        .where(Questions.mentioned.is_(False))
        .where(Questions.waiting_since <= waiting_before)
    ).all()
    for row in rows:
        row.mentioned = True
    records = tuple(to_question_record(row=row) for row in rows)
    session.commit()
    return records


def fetch_question_row(session: Session, question_id: UUID) -> Questions:
    row = session.get(Questions, question_id)
    if row is None:
        raise BoardException(
            message=f"No question {question_id}", status_code=404
        )
    return row


def fetch_and_mark_inbox(
    session: Session, email: str, session_id: str, active_since: datetime
) -> tuple[tuple[QuestionRecord, ...], tuple[QuestionRecord, ...]]:
    live_sessions = (
        select(Sessions.session_id)
        .where(Sessions.email == email)
        .where(Sessions.status == "active")
        .where(Sessions.updated_at >= active_since)
    )
    answers_for_me = session.scalars(
        select(Questions)
        .where(Questions.asker_email == email)
        .where(Questions.status == "answered")
        .where(Questions.asker_seen.is_(False))
        .where(
            or_(
                Questions.asker_session_id.in_(("", session_id)),
                Questions.asker_session_id.not_in(live_sessions),
            )
        )
        .order_by(Questions.created_at)
    ).all()
    sent_to_me = session.scalars(
        select(Questions)
        .where(Questions.recipient_email == email)
        .where(Questions.status != "pending")
        .where(Questions.recipient_seen.is_(False))
        .order_by(Questions.created_at)
    ).all()
    for row in answers_for_me:
        row.asker_seen = True
    for row in sent_to_me:
        row.recipient_seen = True
    records = (
        tuple(to_question_record(row=row) for row in answers_for_me),
        tuple(to_question_record(row=row) for row in sent_to_me),
    )
    session.commit()
    return records


def fetch_open_escalations(
    session: Session, email: str
) -> tuple[QuestionRecord, ...]:
    rows = session.scalars(
        select(Questions)
        .where(Questions.recipient_email == email)
        .where(Questions.status == "escalated")
        .order_by(Questions.created_at)
    )
    return tuple(to_question_record(row=row) for row in rows)


def to_question_record(row: Questions) -> QuestionRecord:
    return QuestionRecord(
        question_id=row.question_id,
        asker_email=row.asker_email,
        recipient_email=row.recipient_email,
        repo=row.repo,
        text=row.text,
        blocking=row.blocking,
        status=row.status,
        answer=row.answer,
        answered_by=row.answered_by,
        sources=tuple(row.sources),
        stand_in_guess=row.stand_in_guess,
        summary=row.summary,
        slack_channel=row.slack_channel,
        slack_thread_ts=row.slack_thread_ts,
        messages=tuple(
            ThreadMessage(author_email=message.author_email, text=message.text)
            for message in row.messages
        ),
        project_id=row.project_id,
    )
