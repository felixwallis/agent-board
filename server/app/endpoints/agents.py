from typing import Annotated

from app.answering.dispatch import Dispatcher
from app.board.agents import start_agent
from app.board.briefing import build_briefing
from app.board.loop import decide_next_step, release_held_task
from app.core.auth import verify_person
from app.core.config import SUMMARY_INTERVAL_SECONDS
from app.core.dependencies import get_dispatcher, get_session
from app.core.requests import (
    AgentIdRequest,
    AgentPlaceRequest,
    AgentStartRequest,
    AgentTurnRequest,
    TextResponse,
)
from app.core.types import Person
from app.db.agents import (
    delete_agent,
    fetch_viewer,
    save_agent_end,
    save_agent_turn,
)
from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

router = APIRouter(prefix="/agents")


@router.post("/start")
def start(
    body: AgentStartRequest,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
) -> TextResponse:
    agent = start_agent(session=session, email=person.email, request=body)
    return TextResponse(
        text=build_briefing(
            session=session,
            viewer=fetch_viewer(
                session=session, agent_id=agent.agent_id, email=person.email
            ),
            repo=body.repo,
        )
    )


@router.post("/turn")
def record_turn(
    body: AgentTurnRequest,
    background: BackgroundTasks,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
    dispatcher: Annotated[Dispatcher, Depends(get_dispatcher)],
) -> TextResponse:
    summary_due = save_agent_turn(
        session=session,
        email=person.email,
        turn=body,
        summary_interval_seconds=SUMMARY_INTERVAL_SECONDS,
    )
    if summary_due:
        dispatcher.summarize(agent_id=body.agent_id, background=background)
    return TextResponse(
        text=decide_next_step(session=session, agent_id=body.agent_id)
    )


@router.post("/end")
def end(
    body: AgentPlaceRequest,
    background: BackgroundTasks,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
    dispatcher: Annotated[Dispatcher, Depends(get_dispatcher)],
) -> TextResponse:
    summary_due = save_agent_end(
        session=session, email=person.email, place=body
    )
    release_held_task(
        session=session,
        agent_id=body.agent_id,
        reason="the worker's session ended before it finished",
    )
    if summary_due:
        dispatcher.summarize(agent_id=body.agent_id, background=background)
    return TextResponse(text="")


@router.post("/forget")
def forget(
    body: AgentIdRequest,
    person: Annotated[Person, Depends(verify_person)],
    session: Annotated[Session, Depends(get_session)],
) -> TextResponse:
    delete_agent(session=session, email=person.email, agent_id=body.agent_id)
    return TextResponse(text="This agent is off the team board.")
