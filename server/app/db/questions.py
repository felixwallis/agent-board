from datetime import datetime
from uuid import UUID

from app.core.requests import QuestionRequest
from app.core.types import (
    BoardException,
    QuestionRecord,
    StandInAnswer,
    ThreadMessage,
    Viewer,
)
from app.db.tables import Agents, QuestionMessages, Questions
from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session, aliased

asker = aliased(Agents)
parent = aliased(Agents)


def save_question(
    session: Session,
    asker_email: str,
    recipient_email: str,
    request: QuestionRequest,
) -> QuestionRecord:
    row = Questions(
        asker_email=asker_email,
        asker_agent_id=request.agent_id,
        recipient_email=recipient_email,
        repo=request.repo,
        text=request.text,
        blocking=request.blocking,
        team_id=request.team_id,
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
    row.recipient_agent_id = answer.agent_id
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
    session: Session, viewer: Viewer, active_since: datetime
) -> tuple[tuple[QuestionRecord, ...], tuple[QuestionRecord, ...]]:
    answers_for_me = session.scalars(
        select(Questions)
        .outerjoin(asker, asker.agent_id == Questions.asker_agent_id)
        .outerjoin(parent, parent.agent_id == asker.parent_agent_id)
        .where(Questions.asker_email == viewer.email)
        .where(Questions.status == "answered")
        .where(Questions.asker_seen.is_(False))
        .where(answer_reaches(viewer=viewer, active_since=active_since))
        .order_by(Questions.created_at)
    ).all()
    sent_to_me = (
        ()
        if viewer.is_worker
        else session.scalars(
            select(Questions)
            .where(Questions.recipient_email == viewer.email)
            .where(Questions.status != "pending")
            .where(Questions.recipient_seen.is_(False))
            .order_by(Questions.created_at)
        ).all()
    )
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


def answer_reaches(
    viewer: Viewer, active_since: datetime
) -> ColumnElement[bool]:
    asker_ended = or_(
        asker.agent_id.is_(None),
        asker.status != "active",
        asker.updated_at < active_since,
    )
    parent_ended = or_(
        parent.agent_id.is_(None),
        parent.status != "active",
        parent.updated_at < active_since,
    )
    own = Questions.asker_agent_id == viewer.agent_id
    to_parent = and_(asker_ended, asker.parent_agent_id == viewer.agent_id)
    if viewer.is_worker:
        return or_(own, to_parent)
    return or_(own, to_parent, and_(asker_ended, parent_ended))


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
        asker_agent_id=row.asker_agent_id,
        recipient_email=row.recipient_email,
        recipient_agent_id=row.recipient_agent_id,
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
        team_id=row.team_id,
        created_at=row.created_at,
        answered_at=row.answered_at,
    )


def fetch_board_questions(
    session: Session,
    since: datetime,
    team_id: UUID | None,
    agent_ids: tuple[str, ...],
    limit: int,
) -> tuple[QuestionRecord, ...]:
    query = select(Questions).where(Questions.created_at >= since)
    if team_id is not None:
        query = query.where(
            or_(
                Questions.team_id == team_id,
                Questions.asker_agent_id.in_(agent_ids),
                Questions.recipient_agent_id.in_(agent_ids),
            )
        )
    rows = session.scalars(
        query.order_by(Questions.created_at.desc()).limit(limit)
    )
    return tuple(to_question_record(row=row) for row in rows)
