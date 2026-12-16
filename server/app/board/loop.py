from app.core.config import STOP_NUDGE_LIMIT, TEAM_NOTE_LIMIT
from app.core.types import NoteDraft
from app.db.agents import fetch_agent, save_stop_nudges
from app.db.notes import save_note
from app.db.tasks import count_tasks, fetch_held_task, save_release
from app.db.teams import fetch_and_mark_agent_notes
from app.utils.team_formatting import render_finish_step, render_take_step
from sqlalchemy.orm import Session


def decide_next_step(session: Session, agent_id: str) -> str:
    agent = fetch_agent(session=session, agent_id=agent_id)
    if agent is None or agent.role != "worker" or agent.team_id is None:
        return ""
    if agent.stop_nudges >= STOP_NUDGE_LIMIT:
        release_held_task(
            session=session,
            agent_id=agent_id,
            reason=f"the worker stopped {STOP_NUDGE_LIMIT} times without "
            "finishing it",
        )
        return ""
    held = fetch_held_task(session=session, agent_id=agent_id)
    if held is not None:
        save_stop_nudges(
            session=session, agent_id=agent_id, count=agent.stop_nudges + 1
        )
        return render_finish_step(task=held)
    counts = count_tasks(session=session, team_id=agent.team_id)
    if counts.open == 0:
        return ""
    save_stop_nudges(
        session=session, agent_id=agent_id, count=agent.stop_nudges + 1
    )
    return render_take_step(
        team_id=agent.team_id,
        counts=counts,
        notes=fetch_and_mark_agent_notes(
            session=session,
            agent_id=agent_id,
            team_id=agent.team_id,
            limit=TEAM_NOTE_LIMIT,
        ),
    )


def release_held_task(session: Session, agent_id: str, reason: str) -> None:
    agent = fetch_agent(session=session, agent_id=agent_id)
    if agent is None:
        return
    released = save_release(session=session, agent_id=agent_id)
    save_stop_nudges(session=session, agent_id=agent_id, count=0)
    if released is None:
        return
    save_note(
        session=session,
        draft=NoteDraft(
            agent_id=agent.agent_id,
            email=agent.email,
            repo=agent.repo,
            branch=agent.branch,
            kind="note",
            text=f'Put "{released.title}" back in the queue: {reason}.',
            team_id=agent.team_id,
        ),
    )
