from datetime import datetime, timedelta
from uuid import UUID

from app.core.config import (
    ACTIVE_WINDOW_SECONDS,
    BRIEFING_CONNECTION_LIMIT,
    BRIEFING_LOOKBACK_DAYS,
    BRIEFING_NOTE_LIMIT,
    BRIEFING_SUMMARY_LIMIT,
    CONNECTIONS_LOOKBACK_DAYS,
    TEAM_LOOKBACK_DAYS,
    TEAM_STATUS_TASK_LIMIT,
    TEAM_UPDATE_NOTE_LIMIT,
)
from app.core.types import TeamStatus, Viewer
from app.db.agents import fetch_active_agents, fetch_recent_summaries
from app.db.connections import (
    fetch_and_mark_connections,
    fetch_recent_connections,
)
from app.db.notes import fetch_recent_notes
from app.db.org_context import fetch_and_mark_org_context
from app.db.questions import fetch_and_mark_inbox, fetch_open_escalations
from app.db.teams import fetch_and_mark_teams, fetch_team_status
from app.utils.formatting import (
    render_briefing,
    render_inbox,
    render_org_context,
    render_related_work,
    render_teams,
)
from app.utils.team_formatting import render_team_briefing
from sqlalchemy.orm import Session


def build_briefing(session: Session, viewer: Viewer, repo: str) -> str:
    now = datetime.now().astimezone()
    briefing = (
        ""
        if viewer.is_worker
        else render_briefing(
            repo=repo,
            viewer=viewer,
            active=fetch_active_agents(
                session=session,
                repo=repo,
                exclude_agent_id=viewer.agent_id,
                active_since=now - timedelta(seconds=ACTIVE_WINDOW_SECONDS),
            ),
            notes=fetch_recent_notes(
                session=session,
                repo=repo,
                exclude_agent_id=viewer.agent_id,
                since=now - timedelta(days=BRIEFING_LOOKBACK_DAYS),
                limit=BRIEFING_NOTE_LIMIT,
            ),
            summaries=fetch_recent_summaries(
                session=session,
                repo=repo,
                exclude_agent_id=viewer.agent_id,
                limit=BRIEFING_SUMMARY_LIMIT,
            ),
            escalations=fetch_open_escalations(
                session=session, email=viewer.email
            ),
        )
    )
    answers_for_me, sent_to_me = fetch_and_mark_inbox(
        session=session,
        viewer=viewer,
        active_since=now - timedelta(seconds=ACTIVE_WINDOW_SECONDS),
    )
    inbox = render_inbox(
        answers_for_me=answers_for_me,
        sent_to_me=tuple(
            question for question in sent_to_me if question.status == "answered"
        ),
    )
    sections = (
        build_own_team(session=session, viewer=viewer),
        briefing,
        build_team_updates(session=session, viewer=viewer, only_new=False),
        build_related_work(session=session, viewer=viewer, only_new=False),
        render_org_context(
            items=fetch_and_mark_org_context(
                session=session, agent_id=viewer.agent_id
            )
        ),
        inbox,
    )
    return "\n\n".join(text for text in sections if text)


def build_inbox(session: Session, viewer: Viewer) -> str:
    answers_for_me, sent_to_me = fetch_and_mark_inbox(
        session=session,
        viewer=viewer,
        active_since=datetime.now().astimezone()
        - timedelta(seconds=ACTIVE_WINDOW_SECONDS),
    )
    sections = (
        render_inbox(answers_for_me=answers_for_me, sent_to_me=sent_to_me),
        build_team_updates(session=session, viewer=viewer, only_new=True),
        build_related_work(session=session, viewer=viewer, only_new=True),
        render_org_context(
            items=fetch_and_mark_org_context(
                session=session, agent_id=viewer.agent_id
            )
        ),
    )
    return "\n\n".join(text for text in sections if text)


def build_own_team(session: Session, viewer: Viewer) -> str:
    if viewer.team_id is None:
        return ""
    return render_team_briefing(
        status=load_team_status(session=session, team_id=viewer.team_id),
        viewer=viewer,
    )


def load_team_status(session: Session, team_id: UUID) -> TeamStatus:
    return fetch_team_status(
        session=session,
        team_id=team_id,
        active_since=datetime.now().astimezone()
        - timedelta(seconds=ACTIVE_WINDOW_SECONDS),
        task_limit=TEAM_STATUS_TASK_LIMIT,
    )


def build_related_work(session: Session, viewer: Viewer, only_new: bool) -> str:
    if viewer.is_worker:
        return ""
    connections = fetch_and_mark_connections(
        session=session, agent_id=viewer.agent_id
    )
    if not only_new:
        connections = fetch_recent_connections(
            session=session,
            agent_id=viewer.agent_id,
            since=datetime.now().astimezone()
            - timedelta(days=CONNECTIONS_LOOKBACK_DAYS),
            limit=BRIEFING_CONNECTION_LIMIT,
        )
    return render_related_work(connections=connections, viewer=viewer)


def build_team_updates(session: Session, viewer: Viewer, only_new: bool) -> str:
    return render_teams(
        views=fetch_and_mark_teams(
            session=session,
            viewer=viewer,
            only_new=only_new,
            since=datetime.now().astimezone()
            - timedelta(days=TEAM_LOOKBACK_DAYS),
            note_limit=TEAM_UPDATE_NOTE_LIMIT,
        ),
        viewer=viewer,
    )
