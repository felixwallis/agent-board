from typing import Annotated
from uuid import UUID

from app.board.board_page import get_board_page, get_team_page
from app.core.dependencies import get_session
from app.core.types import BoardException, BoardPage
from app.db.questions import fetch_question
from app.utils.board_page import render_board_page
from app.utils.links import question_link_is_valid
from app.utils.pages import render_question_page
from fastapi import APIRouter, Depends, Response
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

router = APIRouter()

PAGE_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex",
}


@router.get("/q/{question_id}", response_class=HTMLResponse)
def question_page(
    question_id: UUID,
    key: str,
    session: Annotated[Session, Depends(get_session)],
) -> HTMLResponse:
    if not question_link_is_valid(question_id=question_id, key=key):
        raise BoardException(message="Not found", status_code=404)
    return HTMLResponse(
        content=render_question_page(
            question=fetch_question(session=session, question_id=question_id)
        ),
        headers=PAGE_HEADERS,
    )


@router.get("/t/{team_id}", response_class=HTMLResponse)
def team_page(
    page: Annotated[BoardPage, Depends(get_team_page)],
) -> HTMLResponse:
    return HTMLResponse(
        content=render_board_page(page=page), headers=PAGE_HEADERS
    )


@router.get("/t/{team_id}/data")
def team_page_data(
    response: Response,
    page: Annotated[BoardPage, Depends(get_team_page)],
) -> BoardPage:
    response.headers.update(PAGE_HEADERS)
    return page


@router.get("/board", response_class=HTMLResponse)
def board_page(
    page: Annotated[BoardPage, Depends(get_board_page)],
) -> HTMLResponse:
    return HTMLResponse(
        content=render_board_page(page=page), headers=PAGE_HEADERS
    )


@router.get("/board/data")
def board_page_data(
    response: Response,
    page: Annotated[BoardPage, Depends(get_board_page)],
) -> BoardPage:
    response.headers.update(PAGE_HEADERS)
    return page
