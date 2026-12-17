import hashlib
import html
import json
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from string import Template

from app.core.config import ACTIVE_WINDOW_SECONDS, BOARD_MESSAGE_LIMIT
from app.core.types import (
    AgentRecord,
    BoardHub,
    BoardMessage,
    BoardPage,
    BoardSource,
    BoardTask,
    BoardTeam,
    HubState,
    NoteRecord,
    QuestionRecord,
    TaskRecord,
    TeamRecord,
    TeamStatus,
)
from app.utils.gist import plain_text, question_gist, rest_of_summary
from app.utils.links import session_link, team_link, viewer_code
from app.utils.pages import render_text

PAGES_DIRECTORY = Path(__file__).parent.parent / "pages"
BOARD_TEMPLATE = Template((PAGES_DIRECTORY / "board.html").read_text())
BOARD_STYLE = (PAGES_DIRECTORY / "board.css").read_text()
BOARD_SCRIPT = (PAGES_DIRECTORY / "board.js").read_text()


def render_board_page(page: BoardPage) -> str:
    return BOARD_TEMPLATE.substitute(
        title=html.escape(page.title),
        style=BOARD_STYLE,
        script=BOARD_SCRIPT,
        data=json.dumps(asdict(page)).replace("<", "\\u003c"),
    )


def build_board_page(source: BoardSource) -> BoardPage:
    team_hubs = tuple(
        hub
        for position, status in enumerate(source.statuses)
        for hub in build_team_hubs(
            status=status, position=position, source=source
        )
    )
    people = find_people(source=source)
    places = find_places(source=source, team_hubs=team_hubs)
    messages = build_messages(source=source, people=people, places=places)
    return BoardPage(
        title=source.title,
        whole_board=source.whole_board,
        teams=tuple(
            BoardTeam(
                id=hash_id(text=f"team/{status.team.team_id}"),
                name=status.team.name,
                goal=status.team.goal,
                counts=status.counts,
                link=find_team_link(team=status.team, source=source),
            )
            for status in source.statuses
        ),
        hubs=(
            *team_hubs,
            *(
                build_solo(agent=agent, source=source)
                for agent in source.solo_agents
                if is_running(agent=agent, source=source)
            ),
            *(
                build_person(email=email, source=source)
                for email in find_people_to_show(
                    people=people, messages=messages
                )
            ),
        ),
        tasks=tuple(
            build_task(
                task=task, position=position, places=places, source=source
            )
            for position, status in enumerate(source.statuses)
            for task in sorted(status.tasks, key=task_position)
        ),
        messages=messages,
    )


def build_team_hubs(
    status: TeamStatus, position: int, source: BoardSource
) -> tuple[BoardHub, ...]:
    leads = list_leads(status=status)
    working = {
        task.claimed_by_agent_id
        for task in status.tasks
        if not source.whole_board or task.status == "claimed"
    }
    return (
        *(
            BoardHub(
                id=lead_id(status=status, email=email),
                role="lead",
                label=person_name(email=email),
                state=find_lead_state(
                    status=status, email=email, now=source.now
                ),
                team=position,
                lead="",
                doing=find_lead_goal(status=status, email=email),
                is_own=is_own(email=email, source=source),
                link=find_own_link(
                    agents=list_lead_sessions(status=status, email=email),
                    source=source,
                ),
            )
            for email in leads
        ),
        *(
            BoardHub(
                id=agent_hub_id(agent_id=worker.agent_id),
                role="worker",
                label=worker_label(worker=worker, number=number),
                state=agent_state(agent=worker, now=source.now),
                team=position,
                lead=find_lead(status=status, email=worker.email),
                doing="",
                is_own=is_own(email=worker.email, source=source),
                link=find_own_link(agents=(worker,), source=source),
            )
            for number, worker in enumerate(list_workers(status=status), 1)
            if worker.agent_id in working
            or is_present(worker=worker, source=source)
        ),
    )


def is_present(worker: AgentRecord, source: BoardSource) -> bool:
    if source.whole_board:
        return is_running(agent=worker, source=source)
    return worker.status == "active"


def is_running(agent: AgentRecord, source: BoardSource) -> bool:
    return agent_state(agent=agent, now=source.now) == "running"


def find_people(source: BoardSource) -> dict[str, str]:
    people: dict[str, str] = {}
    for status in source.statuses:
        for email in list_leads(status=status):
            people.setdefault(email, lead_id(status=status, email=email))
    for agent in source.solo_agents:
        if is_running(agent=agent, source=source):
            people.setdefault(
                agent.email, agent_hub_id(agent_id=agent.agent_id)
            )
    others = [
        *(agent.email for agent in source.solo_agents),
        *(question.asker_email for question in source.questions),
        *(question.recipient_email for question in source.questions),
        *(note.email for note in source.notes),
    ]
    for email in others:
        people.setdefault(email, person_id(email=email))
    return people


def find_people_to_show(
    people: dict[str, str], messages: tuple[BoardMessage, ...]
) -> tuple[str, ...]:
    talking = {
        place
        for message in messages
        for place in (message.sender, message.receiver)
    }
    return tuple(
        email
        for email, place in people.items()
        if person_id(email=email) in {place, *talking}
    )


def find_places(
    source: BoardSource, team_hubs: tuple[BoardHub, ...]
) -> dict[str, str]:
    shown = {hub.id for hub in team_hubs}
    places = {
        agent.agent_id: (
            agent_hub_id(agent_id=agent.agent_id)
            if is_running(agent=agent, source=source)
            else person_id(email=agent.email)
        )
        for agent in source.solo_agents
    }
    for status in source.statuses:
        for member in status.agents:
            agent = member.agent
            hub = agent_hub_id(agent_id=agent.agent_id)
            places[agent.agent_id] = (
                hub
                if hub in shown
                else find_lead(status=status, email=agent.email)
            )
    return places


def build_solo(agent: AgentRecord, source: BoardSource) -> BoardHub:
    return BoardHub(
        id=agent_hub_id(agent_id=agent.agent_id),
        role="person",
        label=f"{person_name(email=agent.email)} · solo",
        state="running",
        team=-1,
        lead="",
        doing=agent.goal,
        is_own=is_own(email=agent.email, source=source),
        link=find_own_link(agents=(agent,), source=source),
    )


def build_person(email: str, source: BoardSource) -> BoardHub:
    agent = next(
        (
            agent
            for agent in source.solo_agents
            if agent.email == email
            and not is_running(agent=agent, source=source)
        ),
        None,
    )
    return BoardHub(
        id=person_id(email=email),
        role="person",
        label=person_name(email=email),
        state=person_state(agent=agent, source=source),
        team=-1,
        lead="",
        doing="" if agent is None else agent.goal,
        is_own=is_own(email=email, source=source),
        link=find_own_link(agents=(agent,) if agent else (), source=source),
    )


def person_state(agent: AgentRecord | None, source: BoardSource) -> HubState:
    if agent is not None:
        return agent_state(agent=agent, now=source.now)
    return "ended" if source.whole_board else "running"


def build_task(
    task: TaskRecord,
    position: int,
    places: dict[str, str],
    source: BoardSource,
) -> BoardTask:
    status = source.statuses[position]
    workers = list_workers(status=status)
    worker = next(
        (
            worker_label(worker=worker, number=number)
            for number, worker in enumerate(workers, 1)
            if worker.agent_id == task.claimed_by_agent_id
        ),
        person_name(email=task.claimed_by_email),
    )
    running = {agent.agent_id for agent in workers if agent.status == "active"}
    has_left = (
        task.status == "claimed" and task.claimed_by_agent_id not in running
    )
    result = "" if source.whole_board else task.result
    detail = "" if source.whole_board else task.detail
    moment = task.finished_at or task.claimed_at
    return BoardTask(
        id=str(task.task_id),
        title=task.title,
        status=task.status,
        team=position,
        hub=places.get(
            task.claimed_by_agent_id,
            find_lead(status=status, email=task.created_by_email),
        ),
        worker=worker,
        moment=moment.isoformat() if moment else "",
        reason=result if task.status == "blocked" else "",
        warning=(
            "This worker’s session ended before it finished."
            if has_left
            else ""
        ),
        result=render_text(text=result) if result else "",
        detail=render_text(text=detail) if detail else "",
    )


def build_messages(
    source: BoardSource, people: dict[str, str], places: dict[str, str]
) -> tuple[BoardMessage, ...]:
    messages = [
        *(
            build_question(
                question=question,
                sender=find_place(
                    agent_id=question.asker_agent_id,
                    email=question.asker_email,
                    people=people,
                    places=places,
                    source=source,
                ),
                receiver=find_place(
                    agent_id=question.recipient_agent_id,
                    email=question.recipient_email,
                    people=people,
                    places=places,
                    source=source,
                ),
            )
            for question in source.questions
        ),
        *(
            build_note(
                note=note,
                sender=find_place(
                    agent_id=note.agent_id,
                    email=note.email,
                    people=people,
                    places=places,
                    source=source,
                ),
            )
            for note in source.notes
        ),
    ]
    latest = sorted(
        messages,
        key=lambda message: datetime.fromisoformat(message.moment),
        reverse=True,
    )
    return tuple(latest[:BOARD_MESSAGE_LIMIT])


def find_place(
    agent_id: str,
    email: str,
    people: dict[str, str],
    places: dict[str, str],
    source: BoardSource,
) -> str:
    if agent_id in places:
        return places[agent_id]
    if agent_id and source.whole_board:
        return person_id(email=email)
    return people[email]


def build_question(
    question: QuestionRecord, sender: str, receiver: str
) -> BoardMessage:
    recipient = person_name(email=question.recipient_email)
    gist = question_gist(question=question, recipient=recipient)
    is_waiting = question.status == "escalated"
    answer = question.answer or question.stand_in_guess
    replies = "\n\n".join(
        f"**{person_name(email=message.author_email)}:** {message.text}"
        for message in question.messages
        if message.text != question.answer
    )
    return BoardMessage(
        id=str(question.question_id),
        sender=sender,
        receiver=receiver,
        text=question.text,
        outcome=question_outcome(question=question),
        answered=question.status == "answered",
        moment=(question.answered_at or question.created_at).isoformat(),
        asked=render_text(text=question.text),
        waiting_for=recipient if is_waiting else "",
        gist=gist,
        background=(
            rest_of_summary(summary=question.summary, gist=gist)
            if is_waiting
            else ""
        ),
        answer=(
            render_text(text=answer) if plain_text(text=answer) != gist else ""
        ),
        replies=render_text(text=replies) if replies else "",
    )


def build_note(note: NoteRecord, sender: str) -> BoardMessage:
    return BoardMessage(
        id=str(note.note_id),
        sender=sender,
        receiver="",
        text=note.text,
        outcome="",
        answered=False,
        moment=note.created_at.isoformat(),
        asked=render_text(text=note.text),
        waiting_for="",
        gist="",
        background="",
        answer="",
        replies="",
    )


def question_outcome(question: QuestionRecord) -> str:
    recipient = person_name(email=question.recipient_email)
    if question.status == "escalated":
        return f"Waiting for {recipient}"
    if question.status == "pending":
        return f"{recipient}’s stand-in is answering"
    if question.answered_by == "human":
        return f"{recipient} answered"
    return f"{recipient}’s stand-in answered"


def list_leads(status: TeamStatus) -> tuple[str, ...]:
    emails = [
        member.agent.email
        for member in status.agents
        if member.agent.role == "lead"
    ]
    return tuple(dict.fromkeys([status.team.owner_email, *emails]))


def list_lead_sessions(
    status: TeamStatus, email: str
) -> tuple[AgentRecord, ...]:
    sessions = [
        member.agent
        for member in status.agents
        if member.agent.role == "lead" and member.agent.email == email
    ]
    return tuple(
        sorted(
            sessions,
            key=lambda agent: (agent.status == "active", agent.updated_at),
            reverse=True,
        )
    )


def find_lead_state(status: TeamStatus, email: str, now: datetime) -> HubState:
    sessions = list_lead_sessions(status=status, email=email)
    return agent_state(agent=sessions[0], now=now) if sessions else "ended"


def find_lead_goal(status: TeamStatus, email: str) -> str:
    sessions = list_lead_sessions(status=status, email=email)
    return next(
        (
            agent.goal
            for agent in sessions
            if agent.goal and agent.status == "active"
        ),
        "",
    )


def find_team_link(team: TeamRecord, source: BoardSource) -> str:
    if not source.whole_board:
        return ""
    return next(
        (
            team_link(team_id=team.team_id, email=member.email)
            for member in team.people
            if is_own(email=member.email, source=source)
        ),
        "",
    )


def is_own(email: str, source: BoardSource) -> bool:
    return viewer_code(email=email) == source.viewer


def find_own_link(agents: tuple[AgentRecord, ...], source: BoardSource) -> str:
    if not agents or not is_own(email=agents[0].email, source=source):
        return ""
    return session_link(agent=agents[0])


def list_workers(status: TeamStatus) -> tuple[AgentRecord, ...]:
    return tuple(
        member.agent
        for member in status.agents
        if member.agent.role == "worker"
    )


def find_lead(status: TeamStatus, email: str) -> str:
    leads = list_leads(status=status)
    return lead_id(status=status, email=email if email in leads else leads[0])


def lead_id(status: TeamStatus, email: str) -> str:
    return hash_id(text=f"lead/{status.team.team_id}/{email}")


def person_id(email: str) -> str:
    return hash_id(text=f"person/{email}")


def agent_hub_id(agent_id: str) -> str:
    return hash_id(text=f"agent/{agent_id}")


def hash_id(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def worker_label(worker: AgentRecord, number: int) -> str:
    return f"{person_name(email=worker.email)} · worker {number}"


def agent_state(agent: AgentRecord, now: datetime) -> HubState:
    if agent.status == "idle":
        return "ended"
    quiet_after = timedelta(seconds=ACTIVE_WINDOW_SECONDS)
    return "quiet" if now - agent.updated_at > quiet_after else "running"


def person_name(email: str) -> str:
    words = email.partition("@")[0].replace("_", ".").split(".")
    return " ".join(word.capitalize() for word in words if word)


def task_position(task: TaskRecord) -> tuple[datetime, str]:
    return task.created_at, str(task.task_id)
