from datetime import datetime

from app.core.types import (
    ConnectionKind,
    ConnectionRecord,
    FoundConnection,
    SessionRecord,
)
from app.db.tables import Connections
from sqlalchemy import or_, select
from sqlalchemy.orm import Session


def fetch_connection_kinds(
    session: Session, session_id: str
) -> dict[str, set[ConnectionKind]]:
    rows = session.execute(
        select(
            Connections.first_session_id,
            Connections.second_session_id,
            Connections.kind,
        ).where(
            or_(
                Connections.first_session_id == session_id,
                Connections.second_session_id == session_id,
            )
        )
    )
    kinds: dict[str, set[ConnectionKind]] = {}
    for first, second, kind in rows:
        other = second if first == session_id else first
        kinds.setdefault(other, set()).add(kind)
    return kinds


def save_connections(
    session: Session,
    source: SessionRecord,
    candidates: dict[str, SessionRecord],
    found: tuple[FoundConnection, ...],
) -> None:
    for connection in found:
        other = candidates[connection.other_session_id]
        session.add(
            Connections(
                first_session_id=source.session_id,
                first_email=source.email,
                first_repo=source.repo,
                first_goal=source.goal,
                second_session_id=other.session_id,
                second_email=other.email,
                second_repo=other.repo,
                second_goal=other.goal,
                kind=connection.kind,
                reason=connection.reason,
                suggestion=connection.suggestion,
            )
        )
    session.commit()


def fetch_and_mark_connections(
    session: Session, email: str, session_id: str
) -> tuple[ConnectionRecord, ...]:
    rows = session.scalars(
        select(Connections)
        .where(
            or_(
                (Connections.first_email == email)
                & Connections.first_seen.is_(False),
                (Connections.second_email == email)
                & Connections.second_seen.is_(False),
            )
        )
        .order_by(Connections.created_at)
    ).all()
    records = []
    for row in rows:
        record = to_connection_record(row=row)
        is_first, is_second = record.viewer_sides(
            email=email, session_id=session_id
        )
        if (is_first and not row.first_seen) or (
            is_second and not row.second_seen
        ):
            row.first_seen = row.first_seen or is_first
            row.second_seen = row.second_seen or is_second
            records.append(record)
    session.commit()
    return tuple(records)


def fetch_recent_connections(
    session: Session, email: str, session_id: str, since: datetime, limit: int
) -> tuple[ConnectionRecord, ...]:
    rows = session.scalars(
        select(Connections)
        .where(
            or_(
                Connections.first_email == email,
                Connections.second_email == email,
            )
        )
        .where(Connections.created_at >= since)
        .order_by(Connections.created_at.desc())
        .limit(limit)
    )
    records = (to_connection_record(row=row) for row in rows)
    return tuple(
        record
        for record in records
        if any(record.viewer_sides(email=email, session_id=session_id))
    )


def to_connection_record(row: Connections) -> ConnectionRecord:
    return ConnectionRecord(
        kind=row.kind,
        first_session_id=row.first_session_id,
        first_email=row.first_email,
        first_repo=row.first_repo,
        first_goal=row.first_goal,
        second_session_id=row.second_session_id,
        second_email=row.second_email,
        second_repo=row.second_repo,
        second_goal=row.second_goal,
        reason=row.reason,
        suggestion=row.suggestion,
    )
