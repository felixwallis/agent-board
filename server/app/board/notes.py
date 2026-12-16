from app.core.requests import NoteRequest
from app.core.types import BoardException, NoteDraft
from app.db.agents import fetch_agent
from app.db.notes import save_note
from app.db.teams import fetch_person_team
from app.notify.notifiers import Notifier, SlackThread, render_note
from sqlalchemy.orm import Session


def post_note_to_board(
    session: Session, email: str, note: NoteRequest, notifier: Notifier
) -> bool:
    author = fetch_agent(session=session, agent_id=note.agent_id)
    if author is not None and author.email != email:
        raise BoardException(
            message="This agent belongs to someone else", status_code=403
        )
    team = (
        None
        if note.team_id is None
        else fetch_person_team(
            session=session, team_id=note.team_id, email=email
        )
    )
    save_note(
        session=session,
        draft=NoteDraft(
            agent_id=note.agent_id,
            email=email,
            repo=note.repo,
            branch=note.branch,
            kind=note.kind,
            text=note.text,
            team_id=note.team_id,
        ),
    )
    if author is not None and author.team_id is not None:
        return author.role == "lead"
    text = render_note(email=email, repo=note.repo, text=note.text)
    if team is None:
        notifier.start_thread(text=text)
    else:
        notifier.reply_in_thread(
            thread=SlackThread(
                channel=team.slack_channel, thread_ts=team.slack_thread_ts
            ),
            text=text,
        )
    return author is not None
