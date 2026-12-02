import logging
from datetime import datetime, timedelta

import anthropic
from app.core.config import (
    ACTIVE_WINDOW_SECONDS,
    CANDIDATE_NOTE_LIMIT,
    CONNECTIONS_CANDIDATE_LIMIT,
    CONNECTIONS_LOOKBACK_DAYS,
    ORG_NOTE_LIMIT,
    ORG_NOTE_LOOKBACK_DAYS,
    SOURCE_NOTE_LIMIT,
)
from app.core.types import CandidateWork, ScanInput, ScanResult
from app.db.connections import fetch_connection_kinds, save_connections
from app.db.notes import fetch_org_notes, fetch_teammate_notes
from app.db.org_context import fetch_delivered_note_ids, save_org_context
from app.db.sessions import (
    fetch_connection_candidates,
    fetch_session_row,
    to_session_record,
)
from app.models.connections import OrgScanModel
from app.notify.notifiers import Notifier, render_new_connection
from sqlalchemy import Engine
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def scan_org(
    session_id: str,
    engine: Engine,
    client: anthropic.Anthropic,
    notifier: Notifier,
) -> None:
    with Session(engine) as session:
        scan = load_scan_input(session=session, session_id=session_id)
    if not (scan.source.goal or scan.source_notes) or not (
        scan.candidates or scan.org_notes
    ):
        return
    result = OrgScanModel.generate(scan=scan, client=client)
    already_related = {
        work.session.session_id
        for work in scan.candidates
        if work.already_related
    }
    connections = tuple(
        connection
        for connection in result.connections
        if connection.kind == "conflict"
        or connection.other_session_id not in already_related
    )
    by_id = {work.session.session_id: work.session for work in scan.candidates}
    with Session(engine) as session:
        save_connections(
            session=session,
            source=scan.source,
            candidates=by_id,
            found=connections,
        )
        save_org_context(
            session=session,
            session_id=session_id,
            email=scan.source.email,
            found=result.context,
        )
    for connection in connections:
        other = by_id[connection.other_session_id]
        if other.email == scan.source.email:
            continue
        notifier.start_thread(
            text=render_new_connection(
                source=scan.source, other=other, connection=connection
            ),
            mention_emails=(scan.source.email, other.email)
            if connection.kind == "conflict"
            else (),
        )
    log_scan(session_id=session_id, result=result, kept=len(connections))


def load_scan_input(session: Session, session_id: str) -> ScanInput:
    source = to_session_record(
        row=fetch_session_row(session=session, session_id=session_id)
    )
    now = datetime.now().astimezone()
    kinds = fetch_connection_kinds(session=session, session_id=session_id)
    candidates = tuple(
        CandidateWork(
            session=candidate,
            notes=fetch_teammate_notes(
                session=session,
                email=candidate.email,
                limit=CANDIDATE_NOTE_LIMIT,
            ),
            already_related="related" in kinds.get(candidate.session_id, set()),
        )
        for candidate in fetch_connection_candidates(
            session=session,
            source=source,
            since=now - timedelta(days=CONNECTIONS_LOOKBACK_DAYS),
            active_since=now - timedelta(seconds=ACTIVE_WINDOW_SECONDS),
            limit=CONNECTIONS_CANDIDATE_LIMIT,
        )
        if "conflict" not in kinds.get(candidate.session_id, set())
    )
    return ScanInput(
        source=source,
        source_notes=fetch_teammate_notes(
            session=session, email=source.email, limit=SOURCE_NOTE_LIMIT
        ),
        candidates=candidates,
        org_notes=fetch_org_notes(
            session=session,
            exclude_email=source.email,
            exclude_ids=fetch_delivered_note_ids(
                session=session, session_id=session_id
            ),
            since=now - timedelta(days=ORG_NOTE_LOOKBACK_DAYS),
            limit=ORG_NOTE_LIMIT,
        ),
    )


def log_scan(session_id: str, result: ScanResult, kept: int) -> None:
    conflicts = sum(
        connection.kind == "conflict" for connection in result.connections
    )
    logger.info(
        f"Org scan for {session_id}: {kept} new connections "
        f"({conflicts} conflicts), {len(result.context)} context notes"
    )
