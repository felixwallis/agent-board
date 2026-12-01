import json
import sys
from dataclasses import dataclass
from pathlib import Path

from agent_board.core.api import (
    BoardClientException,
    JsonValue,
    get_from_board,
    post_to_board,
    read_text,
)
from agent_board.core.privacy import (
    is_shared,
    mark_private,
    mark_shared,
    sharing_is_off,
)
from agent_board.core.repository import RepositoryState, read_repository_state
from agent_board.core.settings import TRANSCRIPT_TAIL_MAX_CHARACTERS
from agent_board.core.transcript import read_transcript_tail
from agent_board.core.updates import PluginUpdate, find_plugin_update
from agent_board.guidance import (
    GUIDANCE,
    PRIVATE_NOTICE,
    PRIVATE_SESSION_MESSAGE,
    SHARED_NOTICE,
    SHARING_NUDGE,
    SHARING_OFF_NOTICE,
    UPDATE_MESSAGE,
    UPDATE_NUDGE,
)


@dataclass(frozen=True)
class HookInput:
    session_id: str
    cwd: Path
    transcript_path: Path
    prompt: str


def main() -> None:
    event = sys.argv[1] if len(sys.argv) > 1 else ""
    hook_input = read_hook_input(text=sys.stdin.read())
    try:
        match event:
            case "session-start":
                on_session_start(hook_input=hook_input)
            case "user-prompt-submit":
                on_user_prompt_submit(hook_input=hook_input)
            case "stop":
                on_stop(hook_input=hook_input)
            case "session-end":
                on_session_end(hook_input=hook_input)
            case _:
                raise BoardClientException(message=f"Unknown hook {event}")
    except BoardClientException as error:
        print(f"Agent board: {error.message}", file=sys.stderr)
        sys.exit(1)


def read_hook_input(text: str) -> HookInput:
    payload = json.loads(text)
    session_id = payload.get("session_id")
    cwd = payload.get("cwd")
    transcript_path = payload.get("transcript_path", "")
    prompt = payload.get("prompt", "")
    if not isinstance(session_id, str) or not isinstance(cwd, str):
        raise BoardClientException(message="The hook input has no session")
    return HookInput(
        session_id=session_id,
        cwd=Path(cwd),
        transcript_path=Path(transcript_path),
        prompt=prompt if isinstance(prompt, str) else "",
    )


def on_session_start(hook_input: HookInput) -> None:
    update = find_plugin_update()
    if sharing_is_off(directory=hook_input.cwd):
        emit_session_start(text=SHARING_OFF_NOTICE, notice="", update=update)
        return
    state = read_repository_state(directory=hook_input.cwd)
    if is_shared(session_id=hook_input.session_id, directory=hook_input.cwd):
        body = post_to_board(
            path="/api/sessions/start",
            body=session_place(hook_input=hook_input, state=state),
        )
        emit_session_start(
            text=f"{GUIDANCE}\n\n{read_text(body=body)}",
            notice="",
            update=update,
        )
        return
    body = get_from_board(
        path="/api/briefing",
        params={"repo": state.repo, "session_id": hook_input.session_id},
    )
    emit_session_start(
        text=f"{GUIDANCE}\n\n{SHARING_NUDGE}\n\n{read_text(body=body)}",
        notice=PRIVATE_SESSION_MESSAGE,
        update=update,
    )


def emit_session_start(
    text: str, notice: str, update: PluginUpdate | None
) -> None:
    if update is None:
        emit_context(event_name="SessionStart", text=text, notice=notice)
        return
    nudge = UPDATE_NUDGE.format(
        latest=update.latest, installed=update.installed
    )
    message = UPDATE_MESSAGE.format(
        latest=update.latest, installed=update.installed
    )
    emit_context(
        event_name="SessionStart",
        text=f"{nudge}\n\n{text}",
        notice="\n".join(line for line in (message, notice) if line),
    )


def on_user_prompt_submit(hook_input: HookInput) -> None:
    words = hook_input.prompt.split()
    command = words[0] if words else ""
    if command in ("/agent-board:private", "/private"):
        mark_private(session_id=hook_input.session_id)
        post_to_board(
            path="/api/sessions/forget",
            body={"session_id": hook_input.session_id},
        )
        emit_context(event_name="UserPromptSubmit", text=PRIVATE_NOTICE)
        return
    if command in ("/agent-board:share", "/share"):
        mark_shared(session_id=hook_input.session_id)
        post_to_board(
            path="/api/sessions/start",
            body=session_place(
                hook_input=hook_input,
                state=read_repository_state(directory=hook_input.cwd),
            ),
        )
        emit_context(event_name="UserPromptSubmit", text=SHARED_NOTICE)
        return
    text = read_text(
        body=get_from_board(
            path="/api/inbox", params={"session_id": hook_input.session_id}
        )
    )
    if text:
        emit_context(event_name="UserPromptSubmit", text=text)


def on_stop(hook_input: HookInput) -> None:
    if not is_shared(
        session_id=hook_input.session_id, directory=hook_input.cwd
    ):
        return
    state = read_repository_state(directory=hook_input.cwd)
    post_to_board(
        path="/api/sessions/turn",
        body={
            **session_place(hook_input=hook_input, state=state),
            "head_commit": state.head_commit,
            "uncommitted": state.uncommitted,
            "transcript_tail": read_transcript_tail(
                path=hook_input.transcript_path,
                max_characters=TRANSCRIPT_TAIL_MAX_CHARACTERS,
            ),
        },
    )


def on_session_end(hook_input: HookInput) -> None:
    if not is_shared(
        session_id=hook_input.session_id, directory=hook_input.cwd
    ):
        return
    state = read_repository_state(directory=hook_input.cwd)
    post_to_board(
        path="/api/sessions/end",
        body=session_place(hook_input=hook_input, state=state),
    )


def session_place(
    hook_input: HookInput, state: RepositoryState
) -> dict[str, JsonValue]:
    return {
        "session_id": hook_input.session_id,
        "repo": state.repo,
        "branch": state.branch,
    }


def emit_context(event_name: str, text: str, notice: str = "") -> None:
    output: dict[str, object] = {
        "hookSpecificOutput": {
            "hookEventName": event_name,
            "additionalContext": text,
        }
    }
    if notice:
        output["systemMessage"] = notice
    print(json.dumps(output))
