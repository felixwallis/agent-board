from datetime import datetime
from uuid import UUID

from app.core.types import NoteDraft, NoteRecord
from app.db.tables import Notes
from sqlalchemy import select
from sqlalchemy.orm import Session


def save_note(session: Session, draft: NoteDraft) -> None:
    session.add(
        Notes(
            agent_id=draft.agent_id,
            email=draft.email,
            repo=draft.repo,
            branch=draft.branch,
            kind=draft.kind,
            text=draft.text,
            team_id=draft.team_id,
        )
    )
    session.commit()


def fetch_recent_notes(
    session: Session,
    repo: str,
    exclude_agent_id: str,
    since: datetime,
    limit: int,
) -> tuple[NoteRecord, ...]:
    rows = session.scalars(
        select(Notes)
        .where(Notes.repo == repo)
        .where(Notes.agent_id != exclude_agent_id)
        .where(Notes.created_at >= since)
        .order_by(Notes.created_at.desc())
        .limit(limit)
    )
    return tuple(to_note_record(row=row) for row in rows)


def fetch_person_notes(
    session: Session, email: str, limit: int
) -> tuple[NoteRecord, ...]:
    rows = session.scalars(
        select(Notes)
        .where(Notes.email == email)
        .order_by(Notes.created_at.desc())
        .limit(limit)
    )
    return tuple(to_note_record(row=row) for row in rows)


def to_note_record(row: Notes) -> NoteRecord:
    return NoteRecord(
        note_id=row.note_id,
        agent_id=row.agent_id,
        email=row.email,
        repo=row.repo,
        kind=row.kind,
        text=row.text,
        created_at=row.created_at,
    )


def fetch_org_notes(
    session: Session,
    exclude_email: str,
    exclude_ids: set[UUID],
    since: datetime,
    limit: int,
) -> tuple[NoteRecord, ...]:
    rows = session.scalars(
        select(Notes)
        .where(Notes.email != exclude_email)
        .where(Notes.created_at >= since)
        .order_by(Notes.created_at.desc())
        .limit(limit)
    )
    return tuple(
        to_note_record(row=row)
        for row in rows
        if row.note_id not in exclude_ids
    )


def fetch_board_notes(
    session: Session, since: datetime, team_id: UUID | None, limit: int
) -> tuple[NoteRecord, ...]:
    query = (
        select(Notes)
        .where(Notes.created_at >= since)
        .where(Notes.kind.not_in(("finding", "blocker")))
    )
    if team_id is not None:
        query = query.where(Notes.team_id == team_id)
    rows = session.scalars(query.order_by(Notes.created_at.desc()).limit(limit))
    return tuple(to_note_record(row=row) for row in rows)
