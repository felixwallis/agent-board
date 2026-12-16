from datetime import datetime

from app.core.types import (
    AgentRecord,
    ConnectionKind,
    ConnectionRecord,
    FoundConnection,
)
from app.db.tables import Connections
from sqlalchemy import or_, select
from sqlalchemy.orm import Session


def fetch_connection_kinds(
    session: Session, agent_id: str
) -> dict[str, set[ConnectionKind]]:
    rows = session.execute(
        select(
            Connections.first_agent_id,
            Connections.second_agent_id,
            Connections.kind,
        ).where(
            or_(
                Connections.first_agent_id == agent_id,
                Connections.second_agent_id == agent_id,
            )
        )
    )
    kinds: dict[str, set[ConnectionKind]] = {}
    for first, second, kind in rows:
        other = second if first == agent_id else first
        kinds.setdefault(other, set()).add(kind)
    return kinds


def save_connections(
    session: Session,
    source: AgentRecord,
    candidates: dict[str, AgentRecord],
    found: tuple[FoundConnection, ...],
) -> None:
    for connection in found:
        other = candidates[connection.other_agent_id]
        session.add(
            Connections(
                first_agent_id=source.agent_id,
                first_email=source.email,
                first_repo=source.repo,
                first_goal=source.goal,
                second_agent_id=other.agent_id,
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
    session: Session, agent_id: str
) -> tuple[ConnectionRecord, ...]:
    rows = session.scalars(
        select(Connections)
        .where(
            or_(
                (Connections.first_agent_id == agent_id)
                & Connections.first_seen.is_(False),
                (Connections.second_agent_id == agent_id)
                & Connections.second_seen.is_(False),
            )
        )
        .order_by(Connections.created_at)
    ).all()
    for row in rows:
        if row.first_agent_id == agent_id:
            row.first_seen = True
        if row.second_agent_id == agent_id:
            row.second_seen = True
    records = tuple(to_connection_record(row=row) for row in rows)
    session.commit()
    return records


def fetch_recent_connections(
    session: Session, agent_id: str, since: datetime, limit: int
) -> tuple[ConnectionRecord, ...]:
    rows = session.scalars(
        select(Connections)
        .where(
            or_(
                Connections.first_agent_id == agent_id,
                Connections.second_agent_id == agent_id,
            )
        )
        .where(Connections.created_at >= since)
        .order_by(Connections.created_at.desc())
        .limit(limit)
    )
    return tuple(to_connection_record(row=row) for row in rows)


def to_connection_record(row: Connections) -> ConnectionRecord:
    return ConnectionRecord(
        kind=row.kind,
        first_agent_id=row.first_agent_id,
        first_email=row.first_email,
        first_repo=row.first_repo,
        first_goal=row.first_goal,
        second_agent_id=row.second_agent_id,
        second_email=row.second_email,
        second_repo=row.second_repo,
        second_goal=row.second_goal,
        reason=row.reason,
        suggestion=row.suggestion,
    )
