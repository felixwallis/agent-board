from datetime import datetime, timedelta

from app.core.config import ALLOWED_DOMAIN, QUESTIONS_PER_HOUR_LIMIT
from app.core.requests import QuestionRequest
from app.core.types import BoardException, QuestionRecord
from app.db.agents import fetch_latest_person_in_repo
from app.db.questions import count_questions_since, save_question
from app.db.teams import fetch_person_team
from sqlalchemy.orm import Session


def ask_question(
    session: Session, asker_email: str, request: QuestionRequest
) -> QuestionRecord:
    recent = count_questions_since(
        session=session,
        asker_email=asker_email,
        since=datetime.now().astimezone() - timedelta(hours=1),
    )
    if request.team_id is not None:
        fetch_person_team(
            session=session, team_id=request.team_id, email=asker_email
        )
    if recent >= QUESTIONS_PER_HOUR_LIMIT:
        raise BoardException(
            message=f"Your agents asked {recent} questions in the last hour. "
            f"The limit is {QUESTIONS_PER_HOUR_LIMIT}.",
            status_code=429,
        )
    return save_question(
        session=session,
        asker_email=asker_email,
        recipient_email=choose_recipient(
            session=session, asker_email=asker_email, request=request
        ),
        request=request,
    )


def choose_recipient(
    session: Session, asker_email: str, request: QuestionRequest
) -> str:
    if not request.recipient_email:
        return fetch_latest_person_in_repo(
            session=session, repo=request.repo, exclude_email=asker_email
        )
    recipient_email = request.recipient_email.strip().lower()
    if recipient_email == asker_email:
        raise BoardException(
            message="You cannot ask yourself a question", status_code=400
        )
    if not recipient_email.endswith(f"@{ALLOWED_DOMAIN}"):
        raise BoardException(
            message=f"The recipient must have an @{ALLOWED_DOMAIN} email",
            status_code=400,
        )
    return recipient_email
