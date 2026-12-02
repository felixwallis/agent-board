from datetime import datetime, timedelta

from app.core.config import (
    ACTIVE_WINDOW_SECONDS,
    BRIEFING_CONNECTION_LIMIT,
    BRIEFING_LOOKBACK_DAYS,
    BRIEFING_NOTE_LIMIT,
    BRIEFING_SUMMARY_LIMIT,
    CONNECTIONS_LOOKBACK_DAYS,
    PROJECT_LOOKBACK_DAYS,
    PROJECT_NOTE_LIMIT,
)
from app.db.connections import (
    fetch_and_mark_connections,
    fetch_recent_connections,
)
from app.db.notes import fetch_recent_notes
from app.db.org_context import fetch_and_mark_org_context
from app.db.projects import fetch_and_mark_projects
from app.db.questions import fetch_and_mark_inbox, fetch_open_escalations
from app.db.sessions import fetch_active_sessions, fetch_recent_summaries
from app.utils.formatting import (
    OUTDATED_PLUGIN_NOTICE,
    render_briefing,
    render_inbox,
    render_org_context,
    render_projects,
    render_related_work,
)
from sqlalchemy.orm import Session


def build_briefing(
    session: Session,
    email: str,
    repo: str,
    session_id: str,
    plugin_version: str,
) -> str:
    now = datetime.now().astimezone()
    briefing = render_briefing(
        repo=repo,
        viewer_email=email,
        active=fetch_active_sessions(
            session=session,
            repo=repo,
            exclude_session_id=session_id,
            active_since=now - timedelta(seconds=ACTIVE_WINDOW_SECONDS),
        ),
        notes=fetch_recent_notes(
            session=session,
            repo=repo,
            exclude_email=email,
            since=now - timedelta(days=BRIEFING_LOOKBACK_DAYS),
            limit=BRIEFING_NOTE_LIMIT,
        ),
        summaries=fetch_recent_summaries(
            session=session,
            repo=repo,
            exclude_email=email,
            limit=BRIEFING_SUMMARY_LIMIT,
        ),
        escalations=fetch_open_escalations(session=session, email=email),
    )
    answers_for_me, sent_to_me = fetch_and_mark_inbox(
        session=session,
        email=email,
        session_id=session_id,
        active_since=now - timedelta(seconds=ACTIVE_WINDOW_SECONDS),
    )
    inbox = render_inbox(
        answers_for_me=answers_for_me,
        sent_to_me=tuple(
            question for question in sent_to_me if question.status == "answered"
        ),
    )
    related = build_related_work(
        session=session, email=email, session_id=session_id, only_new=False
    )
    context = render_org_context(
        items=fetch_and_mark_org_context(session=session, email=email)
    )
    projects = build_project_updates(
        session=session, email=email, only_new=False
    )
    update = "" if plugin_version else OUTDATED_PLUGIN_NOTICE
    return "\n\n".join(
        text
        for text in (update, briefing, projects, related, context, inbox)
        if text
    )


def build_related_work(
    session: Session, email: str, session_id: str, only_new: bool
) -> str:
    connections = fetch_and_mark_connections(
        session=session, email=email, session_id=session_id
    )
    if not only_new:
        connections = fetch_recent_connections(
            session=session,
            email=email,
            session_id=session_id,
            since=datetime.now().astimezone()
            - timedelta(days=CONNECTIONS_LOOKBACK_DAYS),
            limit=BRIEFING_CONNECTION_LIMIT,
        )
    return render_related_work(
        connections=connections,
        viewer_email=email,
        viewer_session_id=session_id,
    )


def build_project_updates(session: Session, email: str, only_new: bool) -> str:
    return render_projects(
        views=fetch_and_mark_projects(
            session=session,
            email=email,
            only_new=only_new,
            since=datetime.now().astimezone()
            - timedelta(days=PROJECT_LOOKBACK_DAYS),
            note_limit=PROJECT_NOTE_LIMIT,
        ),
        viewer_email=email,
    )
