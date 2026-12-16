from uuid import UUID

from app.core.config import TEAM_DIGEST_INTERVAL_SECONDS
from app.core.requests import FinishTaskRequest, TasksRequest
from app.core.types import (
    BoardException,
    FinishedTask,
    NoteDraft,
    TaskRecord,
    TeamRecord,
)
from app.db.agents import fetch_agent, save_stop_nudges
from app.db.notes import save_note
from app.db.tasks import save_claim, save_finish, save_tasks
from app.db.teams import fetch_person_team, save_digest_slot
from app.notify.notifiers import (
    Notifier,
    SlackThread,
    render_task_blocked,
    render_team_digest,
    render_team_progress,
)
from app.utils.team_formatting import render_task_note
from sqlalchemy.orm import Session


def add_tasks(
    session: Session, email: str, team_id: UUID, request: TasksRequest
) -> tuple[TeamRecord, tuple[TaskRecord, ...]]:
    team = fetch_person_team(session=session, team_id=team_id, email=email)
    tasks = save_tasks(
        session=session,
        team_id=team_id,
        agent_id=request.agent_id,
        email=email,
        drafts=tuple(request.tasks),
    )
    return team, tasks


def take_task(
    session: Session, email: str, team_id: UUID, agent_id: str
) -> TaskRecord | None:
    fetch_person_team(session=session, team_id=team_id, email=email)
    agent = fetch_agent(session=session, agent_id=agent_id)
    if (
        agent is None
        or agent.email != email
        or agent.team_id != team_id
        or agent.role != "worker"
    ):
        raise BoardException(
            message=f"Only a worker on team {team_id} takes its tasks. Join "
            "it as a worker with `join_team` first.",
            status_code=403,
        )
    task = save_claim(
        session=session, team_id=team_id, agent_id=agent_id, email=email
    )
    save_stop_nudges(session=session, agent_id=agent_id, count=0)
    return task


def finish_task(
    session: Session,
    email: str,
    team_id: UUID,
    task_id: UUID,
    request: FinishTaskRequest,
    notifier: Notifier,
) -> TaskRecord:
    team = fetch_person_team(session=session, team_id=team_id, email=email)
    finished = save_finish(
        session=session,
        team_id=team_id,
        task_id=task_id,
        agent_id=request.agent_id,
        result=request.result,
        blocked=request.blocked,
    )
    save_note(
        session=session,
        draft=NoteDraft(
            agent_id=request.agent_id,
            email=email,
            repo=team.repo,
            branch="",
            kind="blocker" if request.blocked else "finding",
            text=render_task_note(task=finished.task),
            team_id=team_id,
        ),
    )
    save_stop_nudges(session=session, agent_id=request.agent_id, count=0)
    report_task(
        session=session, team=team, finished=finished, notifier=notifier
    )
    return finished.task


def report_task(
    session: Session,
    team: TeamRecord,
    finished: FinishedTask,
    notifier: Notifier,
) -> None:
    thread = SlackThread(
        channel=team.slack_channel, thread_ts=team.slack_thread_ts
    )
    if finished.task.status == "blocked":
        notifier.reply_in_thread(
            thread=thread,
            text=render_task_blocked(task=finished.task),
            mention_email=team.owner_email,
        )
    if finished.counts.finished:
        save_digest_slot(
            session=session,
            team_id=team.team_id,
            interval_seconds=TEAM_DIGEST_INTERVAL_SECONDS,
            force=True,
        )
        notifier.reply_in_thread(
            thread=thread,
            text=render_team_digest(team=team, counts=finished.counts),
            mention_email=team.owner_email,
        )
        return
    if save_digest_slot(
        session=session,
        team_id=team.team_id,
        interval_seconds=TEAM_DIGEST_INTERVAL_SECONDS,
        force=False,
    ):
        notifier.reply_in_thread(
            thread=thread,
            text=render_team_progress(team=team, counts=finished.counts),
        )
