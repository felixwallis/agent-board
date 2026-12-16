from datetime import datetime, timedelta
from uuid import UUID

from app.core.requests import TaskDraft
from app.core.types import (
    BoardException,
    FinishedTask,
    TaskCounts,
    TaskRecord,
)
from app.db.tables import Tasks, Teams
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def save_tasks(
    session: Session,
    team_id: UUID,
    agent_id: str,
    email: str,
    drafts: tuple[TaskDraft, ...],
) -> tuple[TaskRecord, ...]:
    added_at = datetime.now().astimezone()
    rows = [
        Tasks(
            team_id=team_id,
            title=draft.title.strip(),
            detail=draft.detail.strip(),
            status="open",
            created_by_agent_id=agent_id,
            created_by_email=email,
            claimed_by_agent_id="",
            claimed_by_email="",
            result="",
            created_at=added_at + timedelta(microseconds=position),
        )
        for position, draft in enumerate(drafts)
    ]
    session.add_all(rows)
    session.commit()
    return tuple(to_task_record(row=row) for row in rows)


def save_claim(
    session: Session, team_id: UUID, agent_id: str, email: str
) -> TaskRecord | None:
    held = fetch_held_task(session=session, agent_id=agent_id)
    if held is not None:
        return held
    row = session.scalar(
        select(Tasks)
        .where(Tasks.team_id == team_id)
        .where(Tasks.status == "open")
        .order_by(Tasks.created_at, Tasks.task_id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if row is None:
        session.commit()
        return None
    row.status = "claimed"
    row.claimed_by_agent_id = agent_id
    row.claimed_by_email = email
    row.claimed_at = datetime.now().astimezone()
    session.commit()
    return to_task_record(row=row)


def save_finish(
    session: Session,
    team_id: UUID,
    task_id: UUID,
    agent_id: str,
    result: str,
    blocked: bool,
) -> FinishedTask:
    session.scalar(
        select(Teams.team_id).where(Teams.team_id == team_id).with_for_update()
    )
    row = session.get(Tasks, task_id)
    if row is None or row.team_id != team_id:
        raise BoardException(
            message=f"No task {task_id} on team {team_id}", status_code=404
        )
    if row.status != "claimed" or row.claimed_by_agent_id != agent_id:
        raise BoardException(
            message=f"Task {task_id} is {row.status}, and only the agent "
            "that took it can finish it",
            status_code=409,
        )
    row.status = "blocked" if blocked else "done"
    row.result = result
    row.finished_at = datetime.now().astimezone()
    session.flush()
    counts = count_tasks(session=session, team_id=team_id)
    task = to_task_record(row=row)
    session.commit()
    return FinishedTask(task=task, counts=counts)


def save_release(session: Session, agent_id: str) -> TaskRecord | None:
    row = session.scalar(
        select(Tasks)
        .where(Tasks.claimed_by_agent_id == agent_id)
        .where(Tasks.status == "claimed")
        .with_for_update()
    )
    if row is None:
        return None
    row.status = "open"
    row.claimed_by_agent_id = ""
    row.claimed_by_email = ""
    row.claimed_at = None
    session.commit()
    return to_task_record(row=row)


def fetch_held_task(session: Session, agent_id: str) -> TaskRecord | None:
    row = session.scalar(
        select(Tasks)
        .where(Tasks.claimed_by_agent_id == agent_id)
        .where(Tasks.status == "claimed")
        .order_by(Tasks.claimed_at)
        .limit(1)
    )
    return None if row is None else to_task_record(row=row)


def count_tasks(session: Session, team_id: UUID) -> TaskCounts:
    rows = session.execute(
        select(Tasks.status, func.count())
        .where(Tasks.team_id == team_id)
        .group_by(Tasks.status)
    ).all()
    counts = dict(rows)
    return TaskCounts(
        open=counts.get("open", 0),
        claimed=counts.get("claimed", 0),
        done=counts.get("done", 0),
        blocked=counts.get("blocked", 0),
    )


def fetch_team_tasks(
    session: Session, team_id: UUID, limit: int
) -> tuple[TaskRecord, ...]:
    unfinished_first = func.coalesce(Tasks.finished_at, func.now())
    rows = session.scalars(
        select(Tasks)
        .where(Tasks.team_id == team_id)
        .order_by(unfinished_first.desc(), Tasks.created_at)
        .limit(limit)
    )
    return tuple(to_task_record(row=row) for row in rows)


def fetch_claimed_titles(session: Session, team_id: UUID) -> dict[str, str]:
    rows = session.execute(
        select(Tasks.claimed_by_agent_id, Tasks.title)
        .where(Tasks.team_id == team_id)
        .where(Tasks.status == "claimed")
    ).all()
    return {row.claimed_by_agent_id: row.title for row in rows}


def to_task_record(row: Tasks) -> TaskRecord:
    return TaskRecord(
        task_id=row.task_id,
        team_id=row.team_id,
        title=row.title,
        detail=row.detail,
        status=row.status,
        created_by_email=row.created_by_email,
        claimed_by_agent_id=row.claimed_by_agent_id,
        claimed_by_email=row.claimed_by_email,
        result=row.result,
        created_at=row.created_at,
        claimed_at=row.claimed_at,
        finished_at=row.finished_at,
    )
