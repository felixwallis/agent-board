from datetime import datetime

from app.core.types import PluginInstallRecord
from app.db.tables import PluginInstalls
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session


def save_plugin_version(session: Session, email: str, version: str) -> None:
    now = datetime.now().astimezone()
    session.execute(
        insert(PluginInstalls)
        .values(email=email, version=version, seen_at=now)
        .on_conflict_do_update(
            index_elements=[PluginInstalls.email],
            set_={"version": version, "seen_at": now},
        )
    )
    session.commit()


def fetch_plugin_installs(session: Session) -> tuple[PluginInstallRecord, ...]:
    rows = session.scalars(
        select(PluginInstalls).order_by(PluginInstalls.seen_at.desc())
    )
    return tuple(
        PluginInstallRecord(
            email=row.email, version=row.version, seen_at=row.seen_at
        )
        for row in rows
    )
