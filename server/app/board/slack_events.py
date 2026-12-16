import logging
from dataclasses import dataclass

from app.board.replies import handle_reply
from app.board.teams import respond_to_team
from app.core.types import QuestionRecord
from app.db.questions import fetch_question_by_thread
from app.db.teams import fetch_team_by_thread
from app.notify.notifiers import Notifier
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ThreadReply:
    channel: str
    thread_ts: str
    user: str
    text: str


def parse_thread_reply(payload: dict[str, object]) -> ThreadReply | None:
    event = payload.get("event")
    if payload.get("type") != "event_callback" or not isinstance(event, dict):
        return None
    if event.get("type") != "message" or event.get("channel_type") not in (
        "channel",
        "group",
    ):
        return None
    if "bot_id" in event or "subtype" in event:
        return None
    channel = event.get("channel")
    thread_ts = event.get("thread_ts")
    user = event.get("user")
    text = event.get("text")
    if not (
        isinstance(channel, str)
        and isinstance(thread_ts, str)
        and isinstance(user, str)
        and isinstance(text, str)
        and text.strip()
    ):
        return None
    return ThreadReply(
        channel=channel, thread_ts=thread_ts, user=user, text=text.strip()
    )


def find_thread_question(
    session: Session, reply: ThreadReply
) -> QuestionRecord | None:
    question = fetch_question_by_thread(
        session=session, slack_thread_ts=reply.thread_ts
    )
    if question is None or question.slack_channel != reply.channel:
        logger.info(f"Slack thread {reply.thread_ts} is not a board question")
        return None
    return question


def reply_is_allowed(question: QuestionRecord, email: str) -> bool:
    if email in (question.recipient_email, question.asker_email):
        return True
    logger.info(f"Ignored a thread reply from {email or 'an unknown user'}")
    return False


def route_thread_reply(
    session: Session, reply: ThreadReply, notifier: Notifier
) -> str:
    question = find_thread_question(session=session, reply=reply)
    if question is not None:
        email = notifier.user_email(user_id=reply.user)
        if not reply_is_allowed(question=question, email=email):
            return "ignored"
        handle_reply(
            session=session,
            question_id=question.question_id,
            email=email,
            text=reply.text,
            notifier=notifier,
            from_slack=True,
        )
        return "ok"
    team = fetch_team_by_thread(
        session=session, slack_thread_ts=reply.thread_ts
    )
    if team is None or team.slack_channel != reply.channel:
        return "ignored"
    email = notifier.user_email(user_id=reply.user)
    if email not in {member.email for member in team.people}:
        logger.info(f"Ignored a team reply from {email or 'an unknown user'}")
        return "ignored"
    respond_to_team(
        session=session,
        team=team,
        email=email,
        agent_id="",
        text=reply.text,
        notifier=notifier,
        from_slack=True,
    )
    return "ok"
