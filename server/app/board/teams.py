# ruff: noqa: E501
from uuid import UUID

from app.answering.dispatch import Dispatcher
from app.board.threads import start_question_thread
from app.core.config import ALLOWED_DOMAIN
from app.core.requests import (
    AgentPlaceRequest,
    JoinTeamRequest,
    QuestionRequest,
    TeamRequest,
)
from app.core.types import AgentRecord, BoardException, NoteDraft, TeamRecord
from app.db.agents import fetch_agent, save_agent_team
from app.db.notes import save_note
from app.db.questions import save_question
from app.db.teams import (
    fetch_person_team,
    save_join,
    save_team,
    save_team_thread,
)
from app.notify.notifiers import (
    Notifier,
    SlackThread,
    render_reply,
    render_team_started,
)
from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

KICKOFF_QUESTION = """{owner} started the team "{name}" with you.
Goal: {goal}

From your work and code, what context, constraints and ideas should the team know about, and which parts would you naturally own? This is a kickoff, so give your best take instead of handing it to the teammate."""


def start_team(
    session: Session,
    owner_email: str,
    request: TeamRequest,
    notifier: Notifier,
    dispatcher: Dispatcher,
    background: BackgroundTasks,
) -> tuple[TeamRecord, AgentRecord]:
    people = choose_people(owner_email=owner_email, people=request.people)
    refuse_agent_on_team(session=session, agent_id=request.agent_id)
    team = save_team(
        session=session,
        owner_email=owner_email,
        name=request.name,
        goal=request.goal,
        repo=request.repo,
        people=people,
    )
    lead = save_agent_team(
        session=session,
        email=owner_email,
        place=AgentPlaceRequest(
            agent_id=request.agent_id,
            repo=request.repo,
            branch=request.branch,
        ),
        team_id=team.team_id,
        role="lead",
        parent_agent_id="",
    )
    thread = notifier.start_thread(text=render_team_started(team=team))
    if thread.thread_ts:
        save_team_thread(
            session=session,
            team_id=team.team_id,
            channel=thread.channel,
            thread_ts=thread.thread_ts,
        )
    for email in people:
        question = save_question(
            session=session,
            asker_email=owner_email,
            recipient_email=email,
            request=QuestionRequest(
                agent_id=request.agent_id,
                repo=request.repo,
                text=KICKOFF_QUESTION.format(
                    owner=owner_email, name=request.name, goal=request.goal
                ),
                team_id=team.team_id,
            ),
        )
        start_question_thread(
            session=session, question=question, notifier=notifier
        )
        dispatcher.answer(
            question_id=question.question_id, background=background
        )
    return team, lead


def refuse_agent_on_team(session: Session, agent_id: str) -> None:
    agent = fetch_agent(session=session, agent_id=agent_id)
    if agent is None or agent.team_id is None:
        return
    raise BoardException(
        message=f"This agent is already on team {agent.team_id}. Start a new "
        "session to lead another team.",
        status_code=409,
    )


def choose_people(owner_email: str, people: list[str]) -> tuple[str, ...]:
    chosen = tuple(
        dict.fromkeys(
            email.strip().lower()
            for email in people
            if email.strip() and email.strip().lower() != owner_email
        )
    )
    outside = [
        email for email in chosen if not email.endswith(f"@{ALLOWED_DOMAIN}")
    ]
    if outside:
        raise BoardException(
            message=f"Team people need @{ALLOWED_DOMAIN} emails: "
            f"{', '.join(outside)}",
            status_code=400,
        )
    return chosen


def join_team(
    session: Session, email: str, team_id: UUID, request: JoinTeamRequest
) -> tuple[TeamRecord, AgentRecord]:
    team = fetch_person_team(session=session, team_id=team_id, email=email)
    agent = save_agent_team(
        session=session,
        email=email,
        place=request,
        team_id=team_id,
        role=request.role,
        parent_agent_id="",
    )
    return team, agent


def respond_to_team(
    session: Session,
    team: TeamRecord,
    email: str,
    agent_id: str,
    text: str,
    notifier: Notifier,
    from_slack: bool,
) -> str:
    save_join(session=session, team_id=team.team_id, email=email)
    save_note(
        session=session,
        draft=NoteDraft(
            agent_id=agent_id,
            email=email,
            repo=team.repo,
            branch="",
            kind="note",
            text=text[:4000],
            team_id=team.team_id,
        ),
    )
    if not from_slack:
        notifier.reply_in_thread(
            thread=SlackThread(
                channel=team.slack_channel,
                thread_ts=team.slack_thread_ts,
            ),
            text=render_reply(email=email, text=text),
        )
    return (
        f'Shared with the "{team.name}" team. The others see it on their '
        "next prompt."
    )
