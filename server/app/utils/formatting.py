from datetime import datetime

from app.core.types import (
    ConnectionRecord,
    NoteRecord,
    OrgContextRecord,
    PluginInstallRecord,
    ProjectRecord,
    ProjectView,
    QuestionRecord,
    SearchHit,
    SessionRecord,
)
from app.utils.links import details_link

CLIENT_NAMES = {"claude-code": "Claude Code", "antigravity": "Antigravity"}

OUTDATED_PLUGIN_NOTICE = (
    "The user's agent board plugin is out of date and cannot check for "
    "updates itself. At the start of your first reply, tell the user in one "
    "short line to run `claude plugin update agent-board@agent-board` and "
    "then start a new session."
)


def render_briefing(
    repo: str,
    viewer_email: str,
    active: tuple[SessionRecord, ...],
    notes: tuple[NoteRecord, ...],
    summaries: tuple[SessionRecord, ...],
    escalations: tuple[QuestionRecord, ...],
) -> str:
    sections = [f"# Team board for {repo}"]
    mine = tuple(item for item in active if item.email == viewer_email)
    teammates = tuple(item for item in active if item.email != viewer_email)
    if mine:
        sections.append(
            "## Your other sessions here now\n"
            "If one works on the same task, tell the user before you start.\n"
            + render_active(sessions=mine)
        )
    if teammates:
        sections.append(
            "## Teammates working here now\n"
            + render_active(sessions=teammates)
        )
    if notes:
        sections.append(
            "## Recent notes from teammates\n" + render_notes(notes=notes)
        )
    if summaries:
        sections.append(
            "## Recent sessions by teammates\n"
            + render_sessions(sessions=summaries)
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


def render_active(sessions: tuple[SessionRecord, ...]) -> str:
    if not sessions:
        return "Nobody else is working in this repository right now."
    return "\n".join(
        f"- {session.email} on `{session.branch or 'no branch'}`"
        f"{render_client(session=session)} "
        f"(last active {render_time(moment=session.updated_at)}): "
        f"{session.goal or 'goal not summarised yet'}"
        for session in sessions
    )


def render_client(session: SessionRecord) -> str:
    name = CLIENT_NAMES.get(session.client, session.client)
    details = ", ".join(part for part in (name, session.model) if part)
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


def render_sessions(sessions: tuple[SessionRecord, ...]) -> str:
    if not sessions:
        return "(none)"
    return "\n\n".join(render_session(session=session) for session in sessions)


def render_session(session: SessionRecord) -> str:
    lines = [
        f"- {render_time(moment=session.updated_at)} · {session.repo}"
        f" @ {session.branch or 'no branch'} · {session.status}",
        f"  Goal: {session.goal or '(not summarised yet)'}",
    ]
    if session.summary:
        lines.append(f"  Summary: {session.summary}")
    if session.uncommitted:
        lines.append(f"  Uncommitted changes: {session.uncommitted}")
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
    connections: tuple[ConnectionRecord, ...],
    viewer_email: str,
    viewer_session_id: str,
) -> str:
    if not connections:
        return ""
    return "# Related work\n\n" + "\n\n".join(
        render_connection(
            connection=connection,
            viewer_email=viewer_email,
            viewer_session_id=viewer_session_id,
        )
        for connection in connections
    )


def render_connection(
    connection: ConnectionRecord, viewer_email: str, viewer_session_id: str
) -> str:
    is_first, _ = connection.viewer_sides(
        email=viewer_email, session_id=viewer_session_id
    )
    email = connection.second_email if is_first else connection.first_email
    repo = connection.second_repo if is_first else connection.first_repo
    goal = connection.second_goal if is_first else connection.first_goal
    owner = (
        "Another of your sessions"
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


def render_projects(views: tuple[ProjectView, ...], viewer_email: str) -> str:
    if not views:
        return ""
    return "# Your projects\n\n" + "\n\n".join(
        render_project_view(view=view, viewer_email=viewer_email)
        for view in views
    )


def render_project_view(view: ProjectView, viewer_email: str) -> str:
    project = view.project
    owner = (
        "you" if project.owner_email == viewer_email else project.owner_email
    )
    members = render_members(project=project, viewer_email=viewer_email)
    lines = [
        f'- "{project.name}" (project `{project.project_id}`), started by '
        f"{owner} with {members}. Goal: {project.goal}"
    ]
    if view.invited:
        lines.append(
            f"  {project.owner_email} started this with your agent, and the "
            "agents are already working on it. Ask the user once, in one "
            "short line, whether they are happy for it to continue and "
            "whether they want to add anything. Pass their answer, in their "
            "words, with `join_project`."
        )
    if view.notes:
        lines.append("  Latest from the project:")
        lines.extend(
            f"  - {render_time(moment=note.created_at)} · {note.email}: "
            f"{note.text}"
            for note in view.notes
        )
    return "\n".join(lines)


def render_members(project: ProjectRecord, viewer_email: str) -> str:
    return ", ".join(
        "you" if member.email == viewer_email else member.email
        for member in project.members
        if member.email != project.owner_email
    )


def render_project_start(project: ProjectRecord) -> str:
    people = render_members(project=project, viewer_email=project.owner_email)
    return (
        f'Started "{project.name}" (project `{project.project_id}`) with '
        f"{people}. Their agents are giving their take now, and the answers "
        "arrive on later prompts. Pass this `project_id` to `post` and `ask` "
        f"for work on the project. {people} hear about it the next time they "
        "open Claude Code, and Slack mentions them only once the project is "
        "moving."
    )


def render_installs(installs: tuple[PluginInstallRecord, ...]) -> str:
    if not installs:
        return "Nobody has used the board yet."
    return "\n".join(
        f"- {install.email}: {install.version or 'older than 0.10.2'} "
        f"(last seen {render_time(moment=install.seen_at)})"
        for install in installs
    )
