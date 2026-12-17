import time
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from app.core.config import (
    ACTIVE_WINDOW_SECONDS,
    BOARD_HELD_TASK_HOURS,
    BOARD_LOOKBACK_DAYS,
    BOARD_MESSAGE_LIMIT,
    BOARD_TASK_LIMIT,
    BOARD_TEAM_LIMIT,
    TEAM_PAGE_TASK_LIMIT,
)
from app.core.dependencies import get_session
from app.core.types import BoardException, BoardPage, BoardSource
from app.db.agents import fetch_solo_agents
from app.db.notes import fetch_board_notes
from app.db.questions import fetch_board_questions
from app.db.teams import fetch_active_team_ids, fetch_team_status
from app.utils.board_page import build_board_page
from app.utils.links import board_link_is_valid, team_link_is_valid
from fastapi import Depends
from sqlalchemy.orm import Session


def get_team_page(
    team_id: UUID,
    key: str,
    session: Annotated[Session, Depends(get_session)],
    viewer: str = "",
) -> BoardPage:
    if not team_link_is_valid(team_id=team_id, viewer=viewer, key=key):
        raise BoardException(message="Not found", status_code=404)
    always = datetime.fromtimestamp(0, tz=UTC)
    status = fetch_team_status(
        session=session,
        team_id=team_id,
        active_since=always,
        task_limit=TEAM_PAGE_TASK_LIMIT,
    )
    return build_board_page(
        source=BoardSource(
            title=status.team.name,
            statuses=(status,),
            solo_agents=(),
            questions=fetch_board_questions(
                session=session,
                since=always,
                team_id=team_id,
                agent_ids=tuple(
                    member.agent.agent_id for member in status.agents
                ),
                limit=BOARD_MESSAGE_LIMIT,
            ),
            notes=fetch_board_notes(
                session=session,
                since=always,
                team_id=team_id,
                limit=BOARD_MESSAGE_LIMIT,
            ),
            whole_board=False,
            viewer=viewer,
            now=datetime.now().astimezone(),
        )
    )


def get_board_page(
    until: int,
    key: str,
    session: Annotated[Session, Depends(get_session)],
    viewer: str = "",
) -> BoardPage:
    if not board_link_is_valid(until=until, viewer=viewer, key=key):
        raise BoardException(message="Not found", status_code=404)
    if until < time.time():
        raise BoardException(
            message="This link has expired. Run /agent-board:board for a "
            "new one.",
            status_code=410,
        )
    now = datetime.now().astimezone()
    since = now - timedelta(days=BOARD_LOOKBACK_DAYS)
    return build_board_page(
        source=BoardSource(
            title="Agent board",
            statuses=tuple(
                fetch_team_status(
                    session=session,
                    team_id=team_id,
                    active_since=datetime.fromtimestamp(0, tz=UTC),
                    task_limit=BOARD_TASK_LIMIT,
                )
                for team_id in fetch_active_team_ids(
                    session=session,
                    active_since=now - timedelta(seconds=ACTIVE_WINDOW_SECONDS),
                    held_since=now - timedelta(hours=BOARD_HELD_TASK_HOURS),
                    limit=BOARD_TEAM_LIMIT,
                )
            ),
            solo_agents=fetch_solo_agents(session=session, since=since),
            questions=fetch_board_questions(
                session=session,
                since=since,
                team_id=None,
                agent_ids=(),
                limit=BOARD_MESSAGE_LIMIT,
            ),
            notes=fetch_board_notes(
                session=session,
                since=since,
                team_id=None,
                limit=BOARD_MESSAGE_LIMIT,
            ),
            whole_board=True,
            viewer=viewer,
            now=now,
        )
    )
