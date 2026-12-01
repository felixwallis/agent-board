# ruff: noqa: E501
from app.answering.dispatch import Dispatcher
from app.board.threads import start_question_thread
from app.core.config import ALLOWED_DOMAIN
from app.core.requests import NoteRequest, ProjectRequest, QuestionRequest
from app.core.types import BoardException, ProjectRecord
from app.db.notes import save_note
from app.db.projects import save_join, save_project, save_project_thread
from app.db.questions import save_question
from app.notify.notifiers import (
    Notifier,
    SlackThread,
    render_project_started,
    render_reply,
)
from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

KICKOFF_QUESTION = """{owner} started the project "{name}" with you.
Goal: {goal}

From your work and code, what context, constraints and ideas should the project know about, and which parts would you naturally own? This is a kickoff, so give your best take instead of handing it to the teammate."""


def start_project(
    session: Session,
    owner_email: str,
    request: ProjectRequest,
    notifier: Notifier,
    dispatcher: Dispatcher,
    background: BackgroundTasks,
) -> ProjectRecord:
    people = choose_people(owner_email=owner_email, people=request.people)
    project = save_project(
        session=session,
        owner_email=owner_email,
        name=request.name,
        goal=request.goal,
        repo=request.repo,
        people=people,
    )
    thread = notifier.start_thread(text=render_project_started(project=project))
    if thread.thread_ts:
        save_project_thread(
            session=session,
            project_id=project.project_id,
            channel=thread.channel,
            thread_ts=thread.thread_ts,
        )
    for email in people:
        question = save_question(
            session=session,
            asker_email=owner_email,
            recipient_email=email,
            request=QuestionRequest(
                repo=request.repo,
                text=KICKOFF_QUESTION.format(
                    owner=owner_email, name=request.name, goal=request.goal
                ),
                project_id=project.project_id,
                session_id=request.session_id,
            ),
        )
        start_question_thread(
            session=session, question=question, notifier=notifier
        )
        dispatcher.answer(
            question_id=question.question_id, background=background
        )
    return project


def choose_people(owner_email: str, people: list[str]) -> tuple[str, ...]:
    chosen = tuple(
        dict.fromkeys(
            email.strip().lower()
            for email in people
            if email.strip().lower() != owner_email
        )
    )
    if not chosen:
        raise BoardException(
            message="A project needs at least one teammate besides you",
            status_code=400,
        )
    outside = [
        email for email in chosen if not email.endswith(f"@{ALLOWED_DOMAIN}")
    ]
    if outside:
        raise BoardException(
            message=f"Project members need @{ALLOWED_DOMAIN} emails: "
            f"{', '.join(outside)}",
            status_code=400,
        )
    return chosen


def respond_to_project(
    session: Session,
    project: ProjectRecord,
    email: str,
    text: str,
    notifier: Notifier,
    from_slack: bool,
) -> str:
    save_join(session=session, project_id=project.project_id, email=email)
    save_note(
        session=session,
        email=email,
        note=NoteRequest(
            repo=project.repo, text=text[:4000], project_id=project.project_id
        ),
    )
    if not from_slack:
        notifier.reply_in_thread(
            thread=SlackThread(
                channel=project.slack_channel,
                thread_ts=project.slack_thread_ts,
            ),
            text=render_reply(email=email, text=text),
        )
    return (
        f'Shared with the "{project.name}" project. The others see it on '
        "their next prompt."
    )
