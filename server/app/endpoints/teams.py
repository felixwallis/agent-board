from typing import Annotated
from uuid import UUID

from app.answering.dispatch import Dispatcher
from app.board.briefing import load_team_status
from app.board.tasks import add_tasks, finish_task, take_task
from app.board.teams import join_team, respond_to_team, start_team
from app.core.auth import verify_person
from app.core.config import PERSON_TEAM_LIMIT
from app.core.dependencies import get_dispatcher, get_notifier, get_session
from app.core.requests import (
    AgentIdRequest,
    FinishTaskRequest,
    JoinTeamRequest,
    TaskResponse,
    TasksRequest,
    TeamReplyRequest,
    TeamRequest,
    TeamResponse,
    TextResponse,
)
from app.core.types import Person
from app.db.teams import fetch_person_team, fetch_person_teams
from app.notify.notifiers import Notifier
from app.utils.team_formatting import (
    render_task_finished,
    render_task_taken,
    render_tasks_added,
    render_team_joined,
    render_team_list,
    render_team_start,
    render_team_status,
)
from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

router = APIRouter(prefix="/teams")


@router.post("")
def start(
    body: TeamRequest,
    background: BackgroundTasks,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
    notifier: Annotated[Notifier, Depends(get_notifier)],
    dispatcher: Annotated[Dispatcher, Depends(get_dispatcher)],
) -> TeamResponse:
    team, lead = start_team(
        session=session,
        owner_email=person.email,
        request=body,
        notifier=notifier,
        dispatcher=dispatcher,
        background=background,
    )
    return TeamResponse(
        team_id=team.team_id, text=render_team_start(team=team, lead=lead)
    )


@router.get("")
def teams(
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
) -> TextResponse:
    return TextResponse(
        text=render_team_list(
            teams=fetch_person_teams(
                session=session, email=person.email, limit=PERSON_TEAM_LIMIT
            )
        )
    )


@router.get("/{team_id}")
def status(
    team_id: UUID,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
) -> TextResponse:
    fetch_person_team(session=session, team_id=team_id, email=person.email)
    return TextResponse(
        text=render_team_status(
            viewer_email=person.email,
            status=load_team_status(session=session, team_id=team_id),
        )
    )


@router.post("/{team_id}/respond")
def respond(
    team_id: UUID,
    body: TeamReplyRequest,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
    notifier: Annotated[Notifier, Depends(get_notifier)],
) -> TextResponse:
    team = fetch_person_team(
        session=session, team_id=team_id, email=person.email
    )
    return TextResponse(
        text=respond_to_team(
            session=session,
            team=team,
            email=person.email,
            agent_id=body.agent_id,
            text=body.text,
            notifier=notifier,
            from_slack=False,
        )
    )


@router.post("/{team_id}/agents")
def join(
    team_id: UUID,
    body: JoinTeamRequest,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
) -> TextResponse:
    team, agent = join_team(
        session=session, email=person.email, team_id=team_id, request=body
    )
    return TextResponse(text=render_team_joined(team=team, agent=agent))


@router.post("/{team_id}/tasks")
def add(
    team_id: UUID,
    body: TasksRequest,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
) -> TextResponse:
    team, tasks = add_tasks(
        session=session, email=person.email, team_id=team_id, request=body
    )
    return TextResponse(text=render_tasks_added(team=team, tasks=tasks))


@router.post("/{team_id}/tasks/take")
def take(
    team_id: UUID,
    body: AgentIdRequest,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
) -> TaskResponse:
    task = take_task(
        session=session,
        email=person.email,
        team_id=team_id,
        agent_id=body.agent_id,
    )
    return TaskResponse(
        task_id=None if task is None else task.task_id,
        text=render_task_taken(task=task),
    )


@router.post("/{team_id}/tasks/{task_id}/finish")
def finish(
    team_id: UUID,
    task_id: UUID,
    body: FinishTaskRequest,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
    notifier: Annotated[Notifier, Depends(get_notifier)],
) -> TextResponse:
    task = finish_task(
        session=session,
        email=person.email,
        team_id=team_id,
        task_id=task_id,
        request=body,
        notifier=notifier,
    )
    return TextResponse(text=render_task_finished(task=task))
