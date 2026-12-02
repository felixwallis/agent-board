from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.requests import SessionPlaceRequest, SessionTurnRequest
from app.core.types import BoardException, SessionRecord, TeammateHistory
from app.db.notes import fetch_teammate_notes
from app.db.tables import Connections, OrgContext, Sessions
from sqlalchemy import case, delete, or_, select
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class SummaryInput:
    session: SessionRecord
    transcript: str


def save_session_start(
    session: Session, email: str, place: SessionPlaceRequest
) -> None:
    row = fetch_owned_session(session=session, email=email, place=place)
    apply_place(row=row, place=place)
    row.status = "active"
    row.updated_at = datetime.now().astimezone()
    session.commit()


def save_session_turn(
    session: Session,
    email: str,
    turn: SessionTurnRequest,
    summary_interval_seconds: int,
) -> bool:
    row = fetch_owned_session(session=session, email=email, place=turn)
    now = datetime.now().astimezone()
    apply_place(row=row, place=turn)
    row.head_commit = turn.head_commit
    row.uncommitted = turn.uncommitted
    row.status = "active"
    row.updated_at = now
    if turn.transcript_tail:
        row.pending_transcript = turn.transcript_tail
    session.commit()
    if not row.pending_transcript:
        return False
    if row.summarized_at is None:
        return True
    due_at = row.summarized_at + timedelta(seconds=summary_interval_seconds)
    return now >= due_at


def apply_place(row: Sessions, place: SessionPlaceRequest) -> None:
    row.repo = place.repo
    row.branch = place.branch
    if place.client:
        row.client = place.client
    if place.model:
        row.model = place.model


def save_session_end(
    session: Session, email: str, place: SessionPlaceRequest
) -> bool:
    row = fetch_owned_session(session=session, email=email, place=place)
    row.status = "idle"
    row.updated_at = datetime.now().astimezone()
    session.commit()
    return bool(row.pending_transcript)


def save_session_summary(
    session: Session, session_id: str, goal: str, summary: str
) -> None:
    row = fetch_session_row(session=session, session_id=session_id)
    row.goal = goal
    row.summary = summary
    row.pending_transcript = ""
    row.summarized_at = datetime.now().astimezone()
    session.commit()


def fetch_summary_input(session: Session, session_id: str) -> SummaryInput:
    row = fetch_session_row(session=session, session_id=session_id)
    return SummaryInput(
        session=to_session_record(row=row), transcript=row.pending_transcript
    )


def fetch_session_row(session: Session, session_id: str) -> Sessions:
    row = session.get(Sessions, session_id)
    if row is None:
        raise BoardException(message=f"No session {session_id}")
    return row


def fetch_owned_session(
    session: Session, email: str, place: SessionPlaceRequest
) -> Sessions:
    row = session.get(Sessions, place.session_id)
    if row is None:
        row = Sessions(
            session_id=place.session_id,
            email=email,
            repo=place.repo,
            branch=place.branch,
        )
        session.add(row)
        return row
    if row.email != email:
        raise BoardException(
            message="This session belongs to someone else", status_code=403
        )
    return row


def fetch_active_sessions(
    session: Session,
    repo: str,
    exclude_session_id: str,
    active_since: datetime,
) -> tuple[SessionRecord, ...]:
    rows = session.scalars(
        select(Sessions)
        .where(Sessions.repo == repo)
        .where(Sessions.session_id != exclude_session_id)
        .where(Sessions.status == "active")
        .where(Sessions.updated_at >= active_since)
        .order_by(Sessions.updated_at.desc())
    )
    return tuple(to_session_record(row=row) for row in rows)


def fetch_recent_summaries(
    session: Session, repo: str, exclude_email: str, limit: int
) -> tuple[SessionRecord, ...]:
    rows = session.scalars(
        select(Sessions)
        .where(Sessions.repo == repo)
        .where(Sessions.email != exclude_email)
        .where(Sessions.summary != "")
        .order_by(Sessions.updated_at.desc())
        .limit(limit)
    )
    return tuple(to_session_record(row=row) for row in rows)


def fetch_latest_teammate_in_repo(
    session: Session, repo: str, exclude_email: str
) -> str:
    email = session.scalar(
        select(Sessions.email)
        .where(Sessions.repo == repo)
        .where(Sessions.email != exclude_email)
        .order_by(Sessions.updated_at.desc())
        .limit(1)
    )
    if email is None:
        raise BoardException(
            message=f"Nobody else has worked on {repo} with the board yet. "
            "Name a recipient_email instead.",
            status_code=404,
        )
    return email


def fetch_teammate_history(
    session: Session,
    email: str,
    repo: str,
    session_limit: int,
    note_limit: int,
) -> TeammateHistory:
    same_repo_first = case((Sessions.repo == repo, 0), else_=1)
    rows = session.scalars(
        select(Sessions)
        .where(Sessions.email == email)
        .order_by(same_repo_first, Sessions.updated_at.desc())
        .limit(session_limit)
    )
    return TeammateHistory(
        sessions=tuple(to_session_record(row=row) for row in rows),
        notes=fetch_teammate_notes(
            session=session, email=email, limit=note_limit
        ),
    )


def to_session_record(row: Sessions) -> SessionRecord:
    return SessionRecord(
        session_id=row.session_id,
        email=row.email,
        repo=row.repo,
        branch=row.branch,
        goal=row.goal,
        summary=row.summary,
        uncommitted=row.uncommitted,
        status=row.status,
        updated_at=row.updated_at,
        client=row.client,
        model=row.model,
    )


def fetch_connection_candidates(
    session: Session,
    source: SessionRecord,
    since: datetime,
    active_since: datetime,
    limit: int,
) -> tuple[SessionRecord, ...]:
    own_active_session = (
        (Sessions.email == source.email)
        & (Sessions.status == "active")
        & (Sessions.updated_at >= active_since)
    )
    rows = session.scalars(
        select(Sessions)
        .where(Sessions.session_id != source.session_id)
        .where(or_(Sessions.email != source.email, own_active_session))
        .where(Sessions.updated_at >= since)
        .order_by(Sessions.updated_at.desc())
        .limit(limit)
    )
    return tuple(to_session_record(row=row) for row in rows)


def fetch_latest_session_id(
    session: Session, email: str, repo: str
) -> str | None:
    return session.scalar(
        select(Sessions.session_id)
        .where(Sessions.email == email)
        .where(Sessions.repo == repo)
        .order_by(Sessions.updated_at.desc())
        .limit(1)
    )


def delete_session(session: Session, email: str, session_id: str) -> None:
    row = session.get(Sessions, session_id)
    if row is None:
        return
    if row.email != email:
        raise BoardException(
            message="This session belongs to someone else", status_code=403
        )
    session.execute(
        delete(Connections).where(
            or_(
                Connections.first_session_id == session_id,
                Connections.second_session_id == session_id,
            )
        )
    )
    session.execute(
        delete(OrgContext).where(OrgContext.session_id == session_id)
    )
    session.delete(row)
    session.commit()
