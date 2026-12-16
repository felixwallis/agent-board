import logging
from datetime import datetime, timedelta

from app.core.config import (
    REMINDER_DELAY_MINUTES,
    TEAM_NUDGE_ACTIVITY,
    TEAM_NUDGE_AFTER_HOURS,
)
from app.db.questions import fetch_due_reminders
from app.db.teams import fetch_due_team_nudges
from app.notify.notifiers import (
    Notifier,
    SlackThread,
    render_reminder,
    render_team_nudge,
)
from app.utils.links import details_link
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def send_due_reminders(session: Session, notifier: Notifier) -> int:
    due = fetch_due_reminders(
        session=session,
        waiting_before=datetime.now().astimezone()
        - timedelta(minutes=REMINDER_DELAY_MINUTES),
    )
    for question in due:
        notifier.reply_in_thread(
            thread=SlackThread(
                channel=question.slack_channel,
                thread_ts=question.slack_thread_ts,
            ),
            text=render_reminder(
                question=question,
                link=details_link(question_id=question.question_id),
            ),
            mention_email=question.recipient_email,
        )
    logger.info(f"Sent {len(due)} reminders")
    return len(due)


def send_team_nudges(session: Session, notifier: Notifier) -> int:
    due = fetch_due_team_nudges(
        session=session,
        created_before=datetime.now().astimezone()
        - timedelta(hours=TEAM_NUDGE_AFTER_HOURS),
        activity_threshold=TEAM_NUDGE_ACTIVITY,
    )
    for nudge in due:
        notifier.reply_in_thread(
            thread=SlackThread(
                channel=nudge.team.slack_channel,
                thread_ts=nudge.team.slack_thread_ts,
            ),
            text=render_team_nudge(nudge=nudge),
            mention_email=nudge.email,
        )
    logger.info(f"Sent {len(due)} team nudges")
    return len(due)
