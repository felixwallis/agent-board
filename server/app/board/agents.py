from app.core.requests import AgentStartRequest
from app.core.types import AgentRecord, BoardException
from app.db.agents import save_agent_start, save_agent_team
from app.db.teams import fetch_person_team
from sqlalchemy.orm import Session


def start_agent(
    session: Session, email: str, request: AgentStartRequest
) -> AgentRecord:
    if request.team_id is None:
        return save_agent_start(session=session, email=email, place=request)
    if request.role == "solo":
        raise BoardException(
            message="An agent on a team is its lead or a worker",
            status_code=400,
        )
    fetch_person_team(session=session, team_id=request.team_id, email=email)
    return save_agent_team(
        session=session,
        email=email,
        place=request,
        team_id=request.team_id,
        role=request.role,
        parent_agent_id=request.parent_agent_id,
    )
