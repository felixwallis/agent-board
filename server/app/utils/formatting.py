from datetime import datetime

from app.core.types import (
    AgentRecord,
    ConnectionRecord,
    NoteRecord,
    OrgContextRecord,
    PersonHistory,
    PluginInstallRecord,
    QuestionRecord,
    SearchHit,
    TeamRecord,
    TeamView,
    Viewer,
)
from app.utils.links import details_link

CLIENT_NAMES = {"claude-code": "Claude Code", "antigravity": "Antigravity"}


def render_briefing(
    repo: str,
    viewer: Viewer,
    active: tuple[AgentRecord, ...],
    notes: tuple[NoteRecord, ...],
    summaries: tuple[AgentRecord, ...],
    escalations: tuple[QuestionRecord, ...],
) -> str:
    sections = [f"# Team board for {repo}"]
    mine = tuple(item for item in active if item.email == viewer.email)
    teammates = tuple(item for item in active if item.email != viewer.email)
    if mine:
        sections.append(
            "## Your other agents here now\n"
            "If one works on the same task, tell the user before you start.\n"
            + render_active(agents=mine)
        )
    if teammates:
        sections.append(
            "## Teammates working here now\n" + render_active(agents=teammates)
        )
    if notes:
        sections.append(
            "## Recent notes from teammates\n" + render_notes(notes=notes)
        )
    if summaries:
        sections.append(
            "## Recent work by teammates\n" + render_agents(agents=summaries)
        )
    if escalations:
        sections.append(
            "## Questions waiting for you\n"
            + "\n\n".join(
                render_open_escalation(question=question)
                for question in escalations
            )
        )
    if len(sections) == 1:
        sections.append(
            "Nobody else has used the board in this repository recently."
        )
    return "\n\n".join(sections)


def render_active(agents: tuple[AgentRecord, ...]) -> str:
    if not agents:
        return "Nobody else is working in this repository right now."
    return "\n".join(
        f"- {agent.email} on `{agent.branch or 'no branch'}`"
        f"{render_client(agent=agent)} "
        f"(last active {render_time(moment=agent.updated_at)}): "
        f"{agent.goal or 'goal not summarised yet'}"
        for agent in agents
    )


def render_client(agent: AgentRecord) -> str:
    name = CLIENT_NAMES.get(agent.client, agent.client)
    details = ", ".join(part for part in (name, agent.model) if part)
    return f" in {details}" if details else ""


def render_open_escalation(question: QuestionRecord) -> str:
    return (
        f"- {question.asker_email} asked you (question "
        f"`{question.question_id}`): {question.text}\n"
        f"  Your stand-in's take, which needs you: {brief(question=question)}\n"
        f"  Details: {details_link(question_id=question.question_id)}"
        f"{render_conversation(question=question)}"
    )


def brief(question: QuestionRecord) -> str:
    text = question.summary or question.stand_in_guess or question.answer
    flat = " ".join(text.split())
    return flat if len(flat) <= 280 else f"{flat[:279]}…"


def render_conversation(question: QuestionRecord) -> str:
    if not question.messages:
        return ""
    return "\n  Conversation so far:" + "".join(
        f"\n  - {message.author_email}: {message.text}"
        for message in question.messages
    )


def render_inbox(
    answers_for_me: tuple[QuestionRecord, ...],
    sent_to_me: tuple[QuestionRecord, ...],
) -> str:
    items = [
        render_answer_for_me(question=question) for question in answers_for_me
    ]
    items.extend(
        render_sent_to_me(question=question) for question in sent_to_me
    )
    if not items:
        return ""
    return "# New on the team board\n\n" + "\n\n".join(items)


def render_answer_for_me(question: QuestionRecord) -> str:
    link = details_link(question_id=question.question_id)
    if question.messages:
        return (
            f"- {question.recipient_email} replied about your question "
            f"`{question.question_id}` ({question.text}): "
            f"{question.messages[-1].text}\n  Details: {link}"
        )
    return (
        f"- {question.recipient_email}'s stand-in answered your question "
        f"`{question.question_id}` ({question.text}) from their history and "
        f"code: {question.answer}\n"
        f"  You can act on it. They can correct it later. Details: {link}"
    )


def render_sent_to_me(question: QuestionRecord) -> str:
    link = details_link(question_id=question.question_id)
    if question.messages and question.messages[-1].author_email == (
        question.asker_email
    ):
        return (
            f"- {question.asker_email} replied about question "
            f"`{question.question_id}` ({question.text}): "
            f"{question.messages[-1].text}\n  Details: {link}"
        )
    if question.status == "escalated":
        return render_open_escalation(question=question)
    return (
        f"- Your stand-in answered {question.asker_email} for you (question "
        f"`{question.question_id}`): {question.text}\n"
        f"  It said: {brief(question=question)}\n  Details: {link}"
    )


def render_search(hits: tuple[SearchHit, ...]) -> str:
    if not hits:
        return "Nothing on the board matches that search."
    return "\n\n".join(
        f"- {hit.email} · {hit.kind} · {hit.repo} · "
        f"{render_time(moment=hit.created_at)}\n  {hit.text}"
        for hit in hits
    )


def render_agents(agents: tuple[AgentRecord, ...]) -> str:
    if not agents:
        return "(none)"
    return "\n\n".join(render_agent(agent=agent) for agent in agents)


def render_sessions(history: PersonHistory) -> str:
    lines = [
        *(
            f"- `{agent.agent_id}` ({agent.role}): "
            f"{agent.goal or 'goal not summarised yet'}"
            for agent in history.agents
        ),
        *(
            f"- `{worker.agent.agent_id}` (worker): "
            f"{'; '.join(worker.task_titles) or 'no tasks yet'}"
            for worker in history.workers
        ),
    ]
    return "\n".join(lines) or "(none)"


def render_agent(agent: AgentRecord) -> str:
    lines = [
        f"- {render_time(moment=agent.updated_at)} · {agent.repo}"
        f" @ {agent.branch or 'no branch'} · {agent.status}",
        f"  Goal: {agent.goal or '(not summarised yet)'}",
    ]
    if agent.summary:
        lines.append(f"  Summary: {agent.summary}")
    if agent.uncommitted:
        lines.append(f"  Uncommitted changes: {agent.uncommitted}")
    return "\n".join(lines)


def render_notes(notes: tuple[NoteRecord, ...]) -> str:
    if not notes:
        return "(none)"
    return "\n".join(
        f"- {render_time(moment=note.created_at)} · {note.email} · "
        f"{note.repo}: {note.text}"
        for note in notes
    )


def render_time(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M %Z")


def render_related_work(
    connections: tuple[ConnectionRecord, ...], viewer: Viewer
) -> str:
    if not connections:
        return ""
    return "# Related work\n\n" + "\n\n".join(
        render_connection(connection=connection, viewer=viewer)
        for connection in connections
    )


def render_connection(connection: ConnectionRecord, viewer: Viewer) -> str:
    is_first = connection.first_agent_id == viewer.agent_id
    email = connection.second_email if is_first else connection.first_email
    repo = connection.second_repo if is_first else connection.first_repo
    goal = connection.second_goal if is_first else connection.first_goal
    owner = (
        "Another of your agents"
        if connection.same_person
        else f"{email}'s work"
    )
    relation = (
        "may conflict with yours"
        if connection.kind == "conflict"
        else "relates to yours"
    )
    return (
        f"- {owner} in `{repo}` {relation}: "
        f"{goal or '(goal not summarised yet)'}\n"
        f"  {connection.reason} {connection.suggestion}"
    )


def render_org_context(items: tuple[OrgContextRecord, ...]) -> str:
    if not items:
        return ""
    return "# From the team\n\n" + "\n\n".join(
        f"- {item.author_email} in `{item.repo}`: {item.text}\n"
        f"  Why it matters here: {item.why}"
        for item in items
    )


def render_teams(views: tuple[TeamView, ...], viewer: Viewer) -> str:
    if not views:
        return ""
    return "# Your teams\n\n" + "\n\n".join(
        render_team_view(view=view, viewer=viewer) for view in views
    )


def render_team_view(view: TeamView, viewer: Viewer) -> str:
    team = view.team
    owner = "you" if team.owner_email == viewer.email else team.owner_email
    people = render_people(team=team, viewer_email=viewer.email)
    lines = [
        f'- "{team.name}" (team `{team.team_id}`), started by {owner}'
        f"{f' with {people}' if people else ''}. Goal: {team.goal}"
    ]
    if view.invited:
        lines.append(
            f"  {team.owner_email} started this with your agent, and the "
            "agents are already working on it. Ask the user once, in one "
            "short line, whether they are happy for it to continue and "
            "whether they want to add anything. Pass on what they said with "
            "`respond_to_team`."
        )
    if view.notes:
        lines.append("  Latest from the team:")
        lines.extend(
            f"  - {render_time(moment=note.created_at)} · {note.email}: "
            f"{note.text}"
            for note in view.notes
        )
    return "\n".join(lines)


def render_people(team: TeamRecord, viewer_email: str) -> str:
    return ", ".join(
        "you" if member.email == viewer_email else member.email
        for member in team.people
        if member.email != team.owner_email
    )


def render_installs(installs: tuple[PluginInstallRecord, ...]) -> str:
    if not installs:
        return "Nobody has used the board yet."
    return "\n".join(
        f"- {install.email}: {install.version or 'older than 0.10.2'} "
        f"(last seen {render_time(moment=install.seen_at)})"
        for install in installs
    )
