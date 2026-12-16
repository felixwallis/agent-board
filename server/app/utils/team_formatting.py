# ruff: noqa: E501
from uuid import UUID

from app.core.types import (
    AgentRecord,
    NoteRecord,
    TaskCounts,
    TaskRecord,
    TeamAgentRecord,
    TeamRecord,
    TeamStatus,
    Viewer,
)
from app.utils.formatting import render_people, render_time
from app.utils.links import team_link

LEAD_GUIDANCE = """You lead the team "{name}" (team `{team_id}`). Its goal: {goal}
- Break the goal into tasks that one worker can finish on its own in one sitting, and add them with `add_tasks`. Put the most important first, because workers take them in order.
- Workers are separate Claude Code sessions that work through the queue. Give the user the worker command below, and tell them to run it once per worker, each in its own git worktree or checkout of the repository.
- Check progress with `team_status`. When a worker marks a task blocked, bring the decision to the user, then add a task with what they decided.
- Do not take tasks yourself."""

WORKER_GUIDANCE = """You are a worker on the team "{name}" (team `{team_id}`). Its goal: {goal}
- Work through the team's task queue one task at a time. Take a task with `take_task`, do it, then report with `finish_task`: what you changed, where, and anything the next worker needs to know.
- When a task needs a decision only a person can make, or you cannot finish it, call `finish_task` with `blocked` set and say what is needed. Do not decide for a person.
- Post findings other workers need with `post` and the team id. Ask other people's agents with `ask` when their context would help.
- When `take_task` says the queue is empty, stop."""

WORKER_COMMAND = """AGENT_BOARD_TEAM={team_id} AGENT_BOARD_PARENT={lead_agent_id} claude -p "Work through the team's task queue." --allowedTools "mcp__plugin_agent-board_agent-board__*\""""

WORKER_PERMISSIONS = "Add the permission flags the work needs, for example `--permission-mode acceptEdits` and `--allowedTools` for the commands workers run. A headless worker cannot answer permission prompts."

FINISH_STEP = """You still hold task `{task_id}` on team `{team_id}`: {title}
Finish it now. Call `finish_task` with the result, or with `blocked` set if it needs a person. Then carry on with the queue."""

TAKE_STEP = """Tasks are waiting in the team's queue: {open} open, {claimed} in progress, {done} done. Take the next one with `take_task` for team `{team_id}` and do it."""


def render_team_briefing(status: TeamStatus, viewer: Viewer) -> str:
    team = status.team
    guidance = LEAD_GUIDANCE if viewer.role == "lead" else WORKER_GUIDANCE
    sections = [
        guidance.format(name=team.name, team_id=team.team_id, goal=team.goal)
    ]
    if viewer.role == "lead":
        sections.append(
            render_worker_command(
                team_id=team.team_id, lead_agent_id=viewer.agent_id
            )
        )
    sections.append(
        render_team_status(status=status, viewer_email=viewer.email)
    )
    return "\n\n".join(sections)


def render_worker_command(team_id: UUID, lead_agent_id: str) -> str:
    command = WORKER_COMMAND.format(
        team_id=team_id, lead_agent_id=lead_agent_id
    )
    return f"Worker command:\n```bash\n{command}\n```\n{WORKER_PERMISSIONS}"


def render_team_status(status: TeamStatus, viewer_email: str) -> str:
    team = status.team
    lines = [
        f'# Team "{team.name}" (team `{team.team_id}`)',
        f"Goal: {team.goal}",
        f"Tasks: {render_counts(counts=status.counts)}",
        f"Team page: {team_link(team_id=team.team_id, email=viewer_email)}",
    ]
    if status.agents:
        lines.append("\n## Agents")
        lines.extend(
            render_team_agent(member=member) for member in status.agents
        )
    if status.tasks:
        lines.append("\n## Tasks")
        lines.extend(render_task_line(task=task) for task in status.tasks)
    return "\n".join(lines)


def render_counts(counts: TaskCounts) -> str:
    return (
        f"{counts.open} open, {counts.claimed} in progress, {counts.done} "
        f"done, {counts.blocked} blocked"
    )


def render_team_agent(member: TeamAgentRecord) -> str:
    agent = member.agent
    doing = (
        f"working on: {member.task_title}" if member.task_title else "no task"
    )
    return (
        f"- {agent.role} `{agent.agent_id}` ({agent.email}, {agent.status}, "
        f"last active {render_time(moment=agent.updated_at)}): {doing}"
    )


def render_task_line(task: TaskRecord) -> str:
    line = f"- [{task.status}] `{task.task_id}` {task.title}"
    if task.status == "claimed":
        return f"{line} (taken by {task.claimed_by_email})"
    if task.result:
        flat = " ".join(task.result.split())
        return f"{line}\n  Result: {flat[:300]}"
    return line


def render_team_start(team: TeamRecord, lead: AgentRecord) -> str:
    people = render_people(team=team, viewer_email=team.owner_email)
    invited = (
        f" Added to the team: {people}. Their agents are giving their take "
        "now, and the answers arrive on later prompts. They hear about it the "
        "next time they open Claude Code."
        if people
        else ""
    )
    guidance = LEAD_GUIDANCE.format(
        name=team.name, team_id=team.team_id, goal=team.goal
    )
    command = render_worker_command(
        team_id=team.team_id, lead_agent_id=lead.agent_id
    )
    return (
        f'Started the team "{team.name}" (team `{team.team_id}`), and this '
        f"session is its lead.{invited} Pass the `team_id` to `post` and "
        f"`ask` for work on the team.\n\n{guidance}\n\n{command}\n\n"
        "Give the user this page too. It shows the tasks and who is working "
        f"on them: {team_link(team_id=team.team_id, email=team.owner_email)}"
    )


def render_team_list(teams: tuple[TeamRecord, ...]) -> str:
    if not teams:
        return "The user is not on any team yet."
    lines = [
        f'- "{team.name}" (team `{team.team_id}`), started by '
        f"{team.owner_email}"
        for team in teams
    ]
    return "The user's teams, newest first:\n" + "\n".join(lines)


def render_team_joined(team: TeamRecord, agent: AgentRecord) -> str:
    guidance = LEAD_GUIDANCE if agent.role == "lead" else WORKER_GUIDANCE
    return (
        f'This session joined the team "{team.name}" as a {agent.role}, and '
        "it is now on the team board.\n\n"
        + guidance.format(name=team.name, team_id=team.team_id, goal=team.goal)
    )


def render_tasks_added(team: TeamRecord, tasks: tuple[TaskRecord, ...]) -> str:
    return f'Added to the queue of "{team.name}":\n' + "\n".join(
        f"- `{task.task_id}` {task.title}" for task in tasks
    )


def render_task_taken(task: TaskRecord | None) -> str:
    if task is None:
        return "The team's queue is empty. Stop here."
    detail = f"\n\n{task.detail}" if task.detail else ""
    return (
        f"You took task `{task.task_id}`: {task.title}{detail}\n\nDo it, "
        "then call `finish_task` with this task id."
    )


def render_task_finished(task: TaskRecord) -> str:
    if task.status == "blocked":
        return (
            f'Marked "{task.title}" blocked. The team lead and its person '
            "hear about it. Take the next task."
        )
    return f'Finished "{task.title}". Take the next task.'


def render_task_note(task: TaskRecord) -> str:
    state = "Blocked on" if task.status == "blocked" else "Finished"
    return f'{state} task "{task.title}": {task.result}'


def render_finish_step(task: TaskRecord) -> str:
    return FINISH_STEP.format(
        task_id=task.task_id, team_id=task.team_id, title=task.title
    )


def render_take_step(
    team_id: UUID, counts: TaskCounts, notes: tuple[NoteRecord, ...]
) -> str:
    step = TAKE_STEP.format(
        open=counts.open,
        claimed=counts.claimed,
        done=counts.done,
        team_id=team_id,
    )
    if not notes:
        return step
    return f"{step}\n\nNew from the team:\n" + "\n".join(
        f"- {note.email}: {note.text}" for note in notes
    )
