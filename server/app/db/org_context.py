from uuid import UUID

from app.core.types import FoundContext, OrgContextRecord
from app.db.tables import Notes, OrgContext
from sqlalchemy import select
from sqlalchemy.orm import Session


def fetch_delivered_note_ids(session: Session, agent_id: str) -> set[UUID]:
    return set(
        session.scalars(
            select(OrgContext.note_id).where(OrgContext.agent_id == agent_id)
        )
    )


def save_org_context(
    session: Session,
    agent_id: str,
    found: tuple[FoundContext, ...],
) -> None:
    for item in found:
        session.add(
            OrgContext(
                agent_id=agent_id,
                note_id=item.note_id,
                why=item.why,
            )
        )
    session.commit()


def fetch_and_mark_org_context(
    session: Session, agent_id: str
) -> tuple[OrgContextRecord, ...]:
    rows = session.execute(
        select(OrgContext, Notes)
        .join(Notes, Notes.note_id == OrgContext.note_id)
        .where(OrgContext.agent_id == agent_id)
        .where(OrgContext.seen.is_(False))
        .order_by(OrgContext.created_at)
    ).all()
    records = tuple(
        OrgContextRecord(
            author_email=note.email,
            repo=note.repo,
            kind=note.kind,
            text=note.text,
            why=item.why,
        )
        for item, note in rows
    )
    for item, _note in rows:
        item.seen = True
    session.commit()
    return records
