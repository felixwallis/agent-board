from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from app.core.requests import AgentPlaceRequest, AgentTurnRequest
from app.core.types import (
    AgentRecord,
    AgentRole,
    BoardException,
    PersonHistory,
    Viewer,
    WorkerHistory,
)
from app.db.notes import fetch_person_notes
from app.db.tables import Agents, Connections, OrgContext, Tasks
from sqlalchemy import case, delete, or_, select, update
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class SummaryInput:
    agent: AgentRecord
    transcript: str


def save_agent_start(
    session: Session, email: str, place: AgentPlaceRequest
) -> AgentRecord:
    row = fetch_owned_agent(session=session, email=email, place=place)
    apply_place(row=row, place=place)
    row.status = "active"
    row.updated_at = datetime.now().astimezone()
    session.commit()
    return to_agent_record(row=row)


def save_agent_team(
    session: Session,
    email: str,
    place: AgentPlaceRequest,
    team_id: UUID,
    role: AgentRole,
    parent_agent_id: str,
) -> AgentRecord:
    row = fetch_owned_agent(session=session, email=email, place=place)
    if row.team_id is not None and row.team_id != team_id:
        raise BoardException(
            message=f"This agent is already on team {row.team_id}. Start a "
            "new session to work on another team.",
            status_code=409,
        )
    apply_place(row=row, place=place)
    row.team_id = team_id
    row.role = role
    row.parent_agent_id = parent_agent_id
    row.status = "active"
    row.updated_at = datetime.now().astimezone()
    session.commit()
    return to_agent_record(row=row)


def save_agent_turn(
    session: Session,
    email: str,
    turn: AgentTurnRequest,
    summary_interval_seconds: int,
) -> bool:
    row = fetch_owned_agent(session=session, email=email, place=turn)
    now = datetime.now().astimezone()
    apply_place(row=row, place=turn)
    row.head_commit = turn.head_commit
    row.uncommitted = turn.uncommitted
    row.status = "active"
    row.updated_at = now
    if turn.transcript_tail and row.role != "worker":
        row.pending_transcript = turn.transcript_tail
    session.commit()
    if not row.pending_transcript:
        return False
    if row.summarized_at is None:
        return True
    due_at = row.summarized_at + timedelta(seconds=summary_interval_seconds)
    return now >= due_at


def apply_place(row: Agents, place: AgentPlaceRequest) -> None:
    row.repo = place.repo
    row.branch = place.branch
    if place.client:
        row.client = place.client
    if place.model:
        row.model = place.model
    if place.web_session_id:
        row.web_session_id = place.web_session_id


def save_agent_end(
    session: Session, email: str, place: AgentPlaceRequest
) -> bool:
    row = fetch_owned_agent(session=session, email=email, place=place)
    row.status = "idle"
    row.updated_at = datetime.now().astimezone()
    session.commit()
    return bool(row.pending_transcript)


def save_agent_summary(
    session: Session, agent_id: str, goal: str, summary: str
) -> None:
    row = fetch_agent_row(session=session, agent_id=agent_id)
    row.goal = goal
    row.summary = summary
    row.pending_transcript = ""
    row.summarized_at = datetime.now().astimezone()
    session.commit()


def save_stop_nudges(session: Session, agent_id: str, count: int) -> None:
    session.execute(
        update(Agents)
        .where(Agents.agent_id == agent_id)
        .values(stop_nudges=count)
    )
    session.commit()


def fetch_summary_input(session: Session, agent_id: str) -> SummaryInput:
    row = fetch_agent_row(session=session, agent_id=agent_id)
    return SummaryInput(
        agent=to_agent_record(row=row), transcript=row.pending_transcript
    )


def fetch_agent_row(session: Session, agent_id: str) -> Agents:
    row = session.get(Agents, agent_id)
    if row is None:
        raise BoardException(message=f"No agent {agent_id}", status_code=404)
    return row


def fetch_agent(session: Session, agent_id: str) -> AgentRecord | None:
    row = session.get(Agents, agent_id)
    return None if row is None else to_agent_record(row=row)


def fetch_owned_agent(
    session: Session, email: str, place: AgentPlaceRequest
) -> Agents:
    row = session.get(Agents, place.agent_id)
    if row is None:
        row = Agents(
            agent_id=place.agent_id,
            email=email,
            repo=place.repo,
            branch=place.branch,
            role="solo",
            parent_agent_id="",
            stop_nudges=0,
        )
        session.add(row)
        return row
    if row.email != email:
        raise BoardException(
            message="This agent belongs to someone else", status_code=403
        )
    return row


def fetch_viewer(session: Session, agent_id: str, email: str) -> Viewer:
    row = session.get(Agents, agent_id) if agent_id else None
    if row is None:
        return Viewer(agent_id=agent_id, email=email, team_id=None, role="solo")
    if row.email != email:
        raise BoardException(
            message="This agent belongs to someone else", status_code=403
        )
    return Viewer(
        agent_id=row.agent_id,
        email=row.email,
        team_id=row.team_id,
        role=row.role,
    )


def fetch_active_agents(
    session: Session,
    repo: str,
    exclude_agent_id: str,
    active_since: datetime,
) -> tuple[AgentRecord, ...]:
    rows = session.scalars(
        select(Agents)
        .where(Agents.repo == repo)
        .where(Agents.agent_id != exclude_agent_id)
        .where(Agents.role != "worker")
        .where(Agents.status == "active")
        .where(Agents.updated_at >= active_since)
        .order_by(Agents.updated_at.desc())
    )
    return tuple(to_agent_record(row=row) for row in rows)


def fetch_recent_summaries(
    session: Session, repo: str, exclude_agent_id: str, limit: int
) -> tuple[AgentRecord, ...]:
    rows = session.scalars(
        select(Agents)
        .where(Agents.repo == repo)
        .where(Agents.agent_id != exclude_agent_id)
        .where(Agents.summary != "")
        .order_by(Agents.updated_at.desc())
        .limit(limit)
    )
    return tuple(to_agent_record(row=row) for row in rows)


def fetch_latest_person_in_repo(
    session: Session, repo: str, exclude_email: str
) -> str:
    email = session.scalar(
        select(Agents.email)
        .where(Agents.repo == repo)
        .where(Agents.email != exclude_email)
        .order_by(Agents.updated_at.desc())
        .limit(1)
    )
    if email is None:
        raise BoardException(
            message=f"Nobody else has worked on {repo} with the board yet. "
            "Name a recipient_email instead.",
            status_code=404,
        )
    return email


def fetch_person_history(
    session: Session,
    email: str,
    repo: str,
    agent_limit: int,
    worker_limit: int,
    note_limit: int,
) -> PersonHistory:
    same_repo_first = case((Agents.repo == repo, 0), else_=1)
    rows = session.scalars(
        select(Agents)
        .where(Agents.email == email)
        .where(Agents.role != "worker")
        .order_by(same_repo_first, Agents.updated_at.desc())
        .limit(agent_limit)
    )
    return PersonHistory(
        agents=tuple(to_agent_record(row=row) for row in rows),
        workers=fetch_person_workers(
            session=session, email=email, limit=worker_limit
        ),
        notes=fetch_person_notes(
            session=session, email=email, limit=note_limit
        ),
    )


def fetch_person_workers(
    session: Session, email: str, limit: int
) -> tuple[WorkerHistory, ...]:
    rows = session.scalars(
        select(Agents)
        .where(Agents.email == email)
        .where(Agents.role == "worker")
        .order_by(Agents.updated_at.desc())
        .limit(limit)
    ).all()
    tasks = session.scalars(
        select(Tasks)
        .where(Tasks.claimed_by_agent_id.in_([row.agent_id for row in rows]))
        .order_by(Tasks.claimed_at.desc())
    ).all()
    return tuple(
        WorkerHistory(
            agent=to_agent_record(row=row),
            task_titles=tuple(
                task.title
                for task in tasks
                if task.claimed_by_agent_id == row.agent_id
            ),
        )
        for row in rows
    )


def fetch_solo_agents(
    session: Session, since: datetime
) -> tuple[AgentRecord, ...]:
    rows = session.scalars(
        select(Agents)
        .where(Agents.team_id.is_(None))
        .where(Agents.updated_at >= since)
        .order_by(Agents.updated_at.desc())
    )
    return tuple(to_agent_record(row=row) for row in rows)


def to_agent_record(row: Agents) -> AgentRecord:
    return AgentRecord(
        agent_id=row.agent_id,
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
        web_session_id=row.web_session_id,
        team_id=row.team_id,
        role=row.role,
        parent_agent_id=row.parent_agent_id,
        stop_nudges=row.stop_nudges,
    )


def fetch_connection_candidates(
    session: Session,
    source: AgentRecord,
    since: datetime,
    active_since: datetime,
    limit: int,
) -> tuple[AgentRecord, ...]:
    own_active_agent = (
        (Agents.email == source.email)
        & (Agents.status == "active")
        & (Agents.updated_at >= active_since)
    )
    query = (
        select(Agents)
        .where(Agents.agent_id != source.agent_id)
        .where(Agents.role != "worker")
        .where(or_(Agents.email != source.email, own_active_agent))
        .where(Agents.updated_at >= since)
    )
    if source.team_id is not None:
        query = query.where(
            or_(Agents.team_id.is_(None), Agents.team_id != source.team_id)
        )
    rows = session.scalars(
        query.order_by(Agents.updated_at.desc()).limit(limit)
    )
    return tuple(to_agent_record(row=row) for row in rows)


def delete_agent(session: Session, email: str, agent_id: str) -> None:
    row = session.get(Agents, agent_id)
    if row is None:
        return
    if row.email != email:
        raise BoardException(
            message="This agent belongs to someone else", status_code=403
        )
    session.execute(
        delete(Connections).where(
            or_(
                Connections.first_agent_id == agent_id,
                Connections.second_agent_id == agent_id,
            )
        )
    )
    session.execute(delete(OrgContext).where(OrgContext.agent_id == agent_id))
    session.execute(
        update(Tasks)
        .where(Tasks.claimed_by_agent_id == agent_id)
        .where(Tasks.status == "claimed")
        .values(
            status="open",
            claimed_by_agent_id="",
            claimed_by_email="",
            claimed_at=None,
        )
    )
    session.delete(row)
    session.commit()
