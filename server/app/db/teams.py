from datetime import datetime, timedelta
from uuid import UUID

from app.core.types import (
    BoardException,
    NoteRecord,
    TeamAgentRecord,
    TeamNudge,
    TeamPersonRecord,
    TeamRecord,
    TeamStatus,
    TeamView,
    Viewer,
)
from app.db.agents import to_agent_record
from app.db.notes import to_note_record
from app.db.tables import Agents, Notes, Questions, Tasks, TeamPeople, Teams
from app.db.tasks import count_tasks, fetch_claimed_titles, fetch_team_tasks
from sqlalchemy import func, or_, select, union, update
from sqlalchemy.orm import Session


def save_team(
    session: Session,
    owner_email: str,
    name: str,
    goal: str,
    repo: str,
    people: tuple[str, ...],
) -> TeamRecord:
    row = Teams(name=name, goal=goal, repo=repo, owner_email=owner_email)
    row.people.append(TeamPeople(email=owner_email, joined=True))
    row.people.extend(TeamPeople(email=email) for email in people)
    session.add(row)
    session.commit()
    return to_team_record(row=row)


def save_team_thread(
    session: Session, team_id: UUID, channel: str, thread_ts: str
) -> None:
    row = fetch_team_row(session=session, team_id=team_id)
    row.slack_channel = channel
    row.slack_thread_ts = thread_ts
    session.commit()


def save_digest_slot(
    session: Session, team_id: UUID, interval_seconds: int, force: bool
) -> bool:
    now = datetime.now().astimezone()
    query = update(Teams).where(Teams.team_id == team_id)
    if not force:
        query = query.where(
            or_(
                Teams.digest_posted_at.is_(None),
                Teams.digest_posted_at
                <= now - timedelta(seconds=interval_seconds),
            )
        )
    claimed = session.execute(
        query.values(digest_posted_at=now).returning(Teams.team_id)
    ).first()
    session.commit()
    return claimed is not None


def fetch_team_row(session: Session, team_id: UUID) -> Teams:
    row = session.get(Teams, team_id)
    if row is None:
        raise BoardException(message=f"No team {team_id}", status_code=404)
    return row


def fetch_team_by_thread(
    session: Session, slack_thread_ts: str
) -> TeamRecord | None:
    row = session.scalar(
        select(Teams).where(Teams.slack_thread_ts == slack_thread_ts)
    )
    return None if row is None else to_team_record(row=row)


def fetch_person_team(
    session: Session, team_id: UUID, email: str
) -> TeamRecord:
    team = to_team_record(row=fetch_team_row(session=session, team_id=team_id))
    if email not in {member.email for member in team.people}:
        raise BoardException(
            message=f"You are not on team {team_id}", status_code=403
        )
    return team


def fetch_person_teams(
    session: Session, email: str, limit: int
) -> tuple[TeamRecord, ...]:
    rows = session.scalars(
        select(Teams)
        .join(TeamPeople)
        .where(TeamPeople.email == email)
        .order_by(Teams.created_at.desc())
        .limit(limit)
    )
    return tuple(to_team_record(row=row) for row in rows)


def save_join(session: Session, team_id: UUID, email: str) -> TeamRecord:
    member = session.scalar(
        select(TeamPeople)
        .where(TeamPeople.team_id == team_id)
        .where(TeamPeople.email == email)
    )
    if member is None:
        raise BoardException(
            message=f"You are not on team {team_id}", status_code=403
        )
    member.joined = True
    session.commit()
    return to_team_record(row=member.team)


def fetch_and_mark_teams(
    session: Session,
    viewer: Viewer,
    only_new: bool,
    since: datetime,
    note_limit: int,
) -> tuple[TeamView, ...]:
    query = (
        select(TeamPeople)
        .join(Teams)
        .where(TeamPeople.email == viewer.email)
        .where(Teams.created_at >= since)
        .order_by(Teams.created_at)
    )
    if viewer.is_worker:
        query = query.where(TeamPeople.team_id == viewer.team_id)
    members = session.scalars(query).all()
    agent = session.get(Agents, viewer.agent_id) if viewer.agent_id else None
    now = datetime.now().astimezone()
    views = []
    for member in members:
        own_team = agent is not None and agent.team_id == member.team_id
        last_seen_at = agent.notes_seen_at if own_team else member.last_seen_at
        notes = fetch_team_notes(
            session=session,
            team_id=member.team_id,
            exclude_agent_id=viewer.agent_id,
            after=last_seen_at if only_new else None,
            limit=note_limit,
        )
        invited = not member.joined and not viewer.is_worker
        new_invite = invited and member.last_seen_at is None
        if own_team:
            agent.notes_seen_at = now
        if not viewer.is_worker:
            member.last_seen_at = now
        if only_new and not notes and not new_invite:
            continue
        views.append(
            TeamView(
                team=to_team_record(row=member.team),
                notes=notes,
                invited=invited,
            )
        )
    session.commit()
    return tuple(views)


def fetch_and_mark_agent_notes(
    session: Session, agent_id: str, team_id: UUID, limit: int
) -> tuple[NoteRecord, ...]:
    agent = session.get(Agents, agent_id)
    if agent is None:
        raise BoardException(message=f"No agent {agent_id}", status_code=404)
    notes = fetch_team_notes(
        session=session,
        team_id=team_id,
        exclude_agent_id=agent_id,
        after=agent.notes_seen_at,
        limit=limit,
    )
    agent.notes_seen_at = datetime.now().astimezone()
    session.commit()
    return notes


def fetch_team_notes(
    session: Session,
    team_id: UUID,
    exclude_agent_id: str,
    after: datetime | None,
    limit: int,
) -> tuple[NoteRecord, ...]:
    query = select(Notes).where(Notes.team_id == team_id)
    if exclude_agent_id:
        query = query.where(Notes.agent_id != exclude_agent_id)
    if after is not None:
        query = query.where(Notes.created_at > after)
    rows = session.scalars(query.order_by(Notes.created_at.desc()).limit(limit))
    return tuple(reversed([to_note_record(row=row) for row in rows]))


def fetch_team_view(
    session: Session, team_id: UUID | None, email: str, note_limit: int
) -> TeamView | None:
    if team_id is None:
        return None
    team = to_team_record(row=fetch_team_row(session=session, team_id=team_id))
    return TeamView(
        team=team,
        notes=fetch_team_notes(
            session=session,
            team_id=team_id,
            exclude_agent_id="",
            after=None,
            limit=note_limit,
        ),
        invited=any(
            member.email == email and not member.joined
            for member in team.people
        ),
    )


def fetch_team_status(
    session: Session, team_id: UUID, active_since: datetime, task_limit: int
) -> TeamStatus:
    team = to_team_record(row=fetch_team_row(session=session, team_id=team_id))
    titles = fetch_claimed_titles(session=session, team_id=team_id)
    rows = session.scalars(
        select(Agents)
        .where(Agents.team_id == team_id)
        .where(
            or_(
                Agents.role == "lead",
                Agents.agent_id.in_(tuple(titles)),
                Agents.updated_at >= active_since,
            )
        )
        .order_by(Agents.role, Agents.started_at)
    )
    return TeamStatus(
        team=team,
        agents=tuple(
            TeamAgentRecord(
                agent=to_agent_record(row=row),
                task_title=titles.get(row.agent_id, ""),
            )
            for row in rows
        ),
        counts=count_tasks(session=session, team_id=team_id),
        tasks=fetch_team_tasks(
            session=session, team_id=team_id, limit=task_limit
        ),
    )


def fetch_active_team_ids(
    session: Session, active_since: datetime, held_since: datetime, limit: int
) -> tuple[UUID, ...]:
    active = (
        select(Agents.team_id)
        .where(Agents.team_id.is_not(None))
        .where(Agents.updated_at >= active_since)
    )
    holding = (
        select(Tasks.team_id)
        .join(Agents, Agents.agent_id == Tasks.claimed_by_agent_id)
        .where(Tasks.status == "claimed")
        .where(Tasks.claimed_at >= held_since)
        .where(Agents.status == "active")
    )
    latest = (
        select(Agents.team_id, func.max(Agents.updated_at).label("seen_at"))
        .where(Agents.team_id.in_(union(active, holding)))
        .group_by(Agents.team_id)
        .order_by(func.max(Agents.updated_at).desc())
        .limit(limit)
        .subquery()
    )
    return tuple(
        session.scalars(
            select(Teams.team_id)
            .join(latest, latest.c.team_id == Teams.team_id)
            .order_by(Teams.created_at)
        )
    )


def fetch_due_team_nudges(
    session: Session, created_before: datetime, activity_threshold: int
) -> tuple[TeamNudge, ...]:
    members = session.scalars(
        select(TeamPeople)
        .where(TeamPeople.joined.is_(False))
        .where(TeamPeople.mentioned.is_(False))
    ).all()
    nudges = []
    for member in members:
        activity = fetch_team_activity(session=session, team_id=member.team_id)
        if (
            member.team.created_at > created_before
            and activity < activity_threshold
        ):
            continue
        member.mentioned = True
        nudges.append(
            TeamNudge(
                team=to_team_record(row=member.team),
                email=member.email,
                activity=activity,
            )
        )
    session.commit()
    return tuple(nudges)


def fetch_team_activity(session: Session, team_id: UUID) -> int:
    notes = session.scalar(
        select(func.count()).select_from(Notes).where(Notes.team_id == team_id)
    )
    answers = session.scalar(
        select(func.count())
        .select_from(Questions)
        .where(Questions.team_id == team_id)
        .where(Questions.status != "pending")
    )
    finished = session.scalar(
        select(func.count())
        .select_from(Tasks)
        .where(Tasks.team_id == team_id)
        .where(Tasks.status.in_(("done", "blocked")))
    )
    return (notes or 0) + (answers or 0) + (finished or 0)


def to_team_record(row: Teams) -> TeamRecord:
    return TeamRecord(
        team_id=row.team_id,
        name=row.name,
        goal=row.goal,
        repo=row.repo,
        owner_email=row.owner_email,
        people=tuple(
            TeamPersonRecord(email=member.email, joined=member.joined)
            for member in row.people
        ),
        slack_channel=row.slack_channel,
        slack_thread_ts=row.slack_thread_ts,
    )
