import logging
from dataclasses import dataclass
from typing import Protocol

import httpx
from app.core.config import REMINDER_DELAY_MINUTES
from app.core.types import (
    AgentRecord,
    BoardException,
    FoundConnection,
    QuestionRecord,
    TaskCounts,
    TaskRecord,
    TeamNudge,
    TeamRecord,
)
from app.notify.slack_client import SlackClient
from app.utils.team_formatting import render_counts

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SlackThread:
    channel: str
    thread_ts: str


class Notifier(Protocol):
    def start_thread(
        self, text: str, mention_emails: tuple[str, ...] = ()
    ) -> SlackThread: ...

    def reply_in_thread(
        self, thread: SlackThread, text: str, mention_email: str = ""
    ) -> None: ...

    def user_email(self, user_id: str) -> str: ...


class LogNotifier:
    def start_thread(
        self, text: str, mention_emails: tuple[str, ...] = ()
    ) -> SlackThread:
        logger.info(f"{' '.join(mention_emails)} {text}".strip())
        return SlackThread(channel="", thread_ts="")

    def reply_in_thread(
        self, thread: SlackThread, text: str, mention_email: str = ""
    ) -> None:
        logger.info(f"{mention_email} {text}".strip())

    def user_email(self, user_id: str) -> str:
        return ""


class SlackNotifier:
    def __init__(self, client: SlackClient, channel: str):
        self._client = client
        self._channel = channel

    def start_thread(
        self, text: str, mention_emails: tuple[str, ...] = ()
    ) -> SlackThread:
        mentions = "".join(
            self._mention(email=email) for email in mention_emails
        )
        try:
            thread_ts = self._client.post_message(
                channel=self._channel, text=f"{mentions}{text}"
            )
        except (BoardException, httpx.HTTPError):
            logger.exception("The Slack post failed")
            return SlackThread(channel="", thread_ts="")
        return SlackThread(channel=self._channel, thread_ts=thread_ts)

    def reply_in_thread(
        self, thread: SlackThread, text: str, mention_email: str = ""
    ) -> None:
        message = f"{self._mention(email=mention_email)}{text}"
        if not thread.thread_ts:
            self.start_thread(text=message)
            return
        try:
            self._client.post_message(
                channel=thread.channel, text=message, thread_ts=thread.thread_ts
            )
        except (BoardException, httpx.HTTPError):
            logger.exception("The Slack thread reply failed")

    def user_email(self, user_id: str) -> str:
        return self._client.user_email(user_id=user_id)

    def _mention(self, email: str) -> str:
        if not email:
            return ""
        try:
            return f"<@{self._client.lookup_user_id(email=email)}> "
        except (BoardException, httpx.HTTPError):
            logger.exception(f"Slack has no user for {email}")
            return f"{email}: "


def render_question_asked(question: QuestionRecord) -> str:
    return (
        f":speech_balloon: *{question.asker_email}* asked "
        f"*{question.recipient_email}*'s agent about `{question.repo}`:\n"
        f"{quote(text=shorten(text=question.text))}"
    )


def render_question_answered(question: QuestionRecord, link: str) -> str:
    if question.answered_by == "human":
        return (
            f":white_check_mark: *{question.recipient_email}* answered: "
            f"{shorten(text=question.answer)}"
        )
    return (
        f":robot_face: *{question.recipient_email}*'s stand-in answered: "
        f"{question.summary} <{link}|Details>"
    )


def render_escalation(question: QuestionRecord, link: str) -> str:
    return (
        f":raised_hand: Handed to *{question.recipient_email}*: "
        f"{question.summary} <{link}|Details>\n"
        "They see it in Claude Code. Slack mentions them only if it is still "
        f"waiting in {REMINDER_DELAY_MINUTES} minutes."
    )


def render_confirmation(question: QuestionRecord) -> str:
    return (
        "Answered straight away because the question is blocking. "
        f"*{question.recipient_email}* can correct it here or in Claude Code."
    )


def render_reply(email: str, text: str) -> str:
    return f":speech_balloon: *{email}*: {shorten(text=text)}"


def render_reminder(question: QuestionRecord, link: str) -> str:
    return (
        f"still waiting for you: {question.summary} <{link}|Details> · reply "
        "in this thread."
    )


def render_note(email: str, repo: str, text: str) -> str:
    return f":memo: *{email}*'s agent in `{repo}`: {shorten(text=text)}"


def render_new_connection(
    source: AgentRecord, other: AgentRecord, connection: FoundConnection
) -> str:
    if connection.kind == "conflict":
        return (
            f":warning: *{source.email}*'s and *{other.email}*'s work may "
            f"conflict: {shorten(text=connection.reason)} "
            f"_{connection.suggestion}_"
        )
    return (
        f":link: *{source.email}*'s work connects with *{other.email}*'s: "
        f"{shorten(text=connection.reason)} _{connection.suggestion}_"
    )


def render_team_started(team: TeamRecord) -> str:
    people = ", ".join(
        f"*{member.email}*"
        for member in team.people
        if member.email != team.owner_email
    )
    if not people:
        return (
            f":rocket: *{team.owner_email}* started the team *{team.name}*: "
            f"{shorten(text=team.goal)}\n"
            "Blocked tasks, progress and the final digest appear in this "
            "thread."
        )
    return (
        f":rocket: *{team.owner_email}* started the team *{team.name}* with "
        f"{people}'s agents: {shorten(text=team.goal)}\n"
        "The agents work on it in this thread. People are mentioned only "
        "once it is moving."
    )


def render_team_nudge(nudge: TeamNudge) -> str:
    return (
        f"*{nudge.team.owner_email}* started *{nudge.team.name}* with "
        f"your agent, and it has {nudge.activity} updates so far. Happy for "
        "it to continue? Reply in this thread, or in Claude Code."
    )


def render_task_blocked(task: TaskRecord) -> str:
    return (
        f":no_entry: A worker of *{task.claimed_by_email}* is blocked on "
        f"*{shorten(text=task.title, limit=120)}*: "
        f"{shorten(text=task.result)}"
    )


def render_team_progress(team: TeamRecord, counts: TaskCounts) -> str:
    progress = render_counts(counts=counts)
    return f":hourglass_flowing_sand: *{team.name}*: {progress}"


def render_team_digest(team: TeamRecord, counts: TaskCounts) -> str:
    blocked = (
        " The blocked tasks above need a decision." if counts.blocked else ""
    )
    return (
        f":checkered_flag: *{team.name}* finished its queue: "
        f"{counts.done} done, {counts.blocked} blocked.{blocked}"
    )


def shorten(text: str, limit: int = 280) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= limit else f"{flat[: limit - 1]}…"


def quote(text: str) -> str:
    return "\n".join(f"> {line}" for line in text.splitlines())
