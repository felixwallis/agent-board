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
from agent_board.core.settings import (
    CLAUDE_CODE,
    TRANSCRIPT_TAIL_MAX_CHARACTERS,
    TURNS_DIRECTORY,
)
from agent_board.core.transcript import (
    read_transcript_tail,
    read_turns_tail,
    record_turn,
)
from agent_board.core.updates import PluginUpdate, find_plugin_update
from agent_board.guidance import (
    GUIDANCE,
    PRIVATE_NOTICE,
    PRIVATE_SESSION_MESSAGE,
    SHARED_NOTICE,
    SHARING_NUDGE,
    SHARING_OFF_NOTICE,
    UPDATE_COMMANDS,
    UPDATE_MESSAGE,
    UPDATE_NUDGE,
)


@dataclass(frozen=True)
class HookInput:
    client: str
    session_id: str
    cwd: Path
    transcript_path: Path
    prompt: str
    response: str
    model: str


def main() -> None:
    event = sys.argv[1] if len(sys.argv) > 1 else ""
    client = sys.argv[2] if len(sys.argv) > 2 else CLAUDE_CODE
    hook_input = read_hook_input(text=sys.stdin.read(), client=client)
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


def read_hook_input(text: str, client: str) -> HookInput:
    payload = json.loads(text)
    session_id = payload.get("session_id")
    cwd = payload.get("cwd")
    if not isinstance(session_id, str) or not isinstance(cwd, str):
        raise BoardClientException(message="The hook input has no session")
    return HookInput(
        client=client,
        session_id=session_id,
        cwd=Path(cwd),
        transcript_path=Path(
            read_string(payload=payload, key="transcript_path")
        ),
        prompt=read_string(payload=payload, key="prompt"),
        response=read_string(payload=payload, key="prompt_response"),
        model=read_string(payload=payload, key="model"),
    )


def read_string(payload: dict[str, object], key: str) -> str:
    value = payload.get(key, "")
    return value if isinstance(value, str) else ""


def on_session_start(hook_input: HookInput) -> None:
    update = find_plugin_update()
    text, notice = build_session_start(hook_input=hook_input)
    emit_session_start(
        text=text, notice=notice, update=update, client=hook_input.client
    )


def build_session_start(hook_input: HookInput) -> tuple[str, str]:
    if sharing_is_off(directory=hook_input.cwd):
        return SHARING_OFF_NOTICE, ""
    state = read_repository_state(directory=hook_input.cwd)
    if is_shared(session_id=hook_input.session_id, directory=hook_input.cwd):
        body = post_to_board(
            path="/api/sessions/start",
            body=session_place(hook_input=hook_input, state=state),
        )
        return f"{GUIDANCE}\n\n{read_text(body=body)}", ""
    body = get_from_board(
        path="/api/briefing",
        params={"repo": state.repo, "session_id": hook_input.session_id},
    )
    return (
        f"{GUIDANCE}\n\n{SHARING_NUDGE}\n\n{read_text(body=body)}",
        PRIVATE_SESSION_MESSAGE,
    )


def emit_session_start(
    text: str, notice: str, update: PluginUpdate | None, client: str
) -> None:
    if update is None:
        emit_context(event_name="SessionStart", text=text, notice=notice)
        return
    command = UPDATE_COMMANDS[client]
    nudge = UPDATE_NUDGE.format(
        latest=update.latest, installed=update.installed, command=command
    )
    message = UPDATE_MESSAGE.format(
        latest=update.latest, installed=update.installed, command=command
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
            "transcript_tail": build_transcript_tail(hook_input=hook_input),
        },
    )


def build_transcript_tail(hook_input: HookInput) -> str:
    if hook_input.client == CLAUDE_CODE:
        return read_transcript_tail(
            path=hook_input.transcript_path,
            max_characters=TRANSCRIPT_TAIL_MAX_CHARACTERS,
        )
    turns = turns_file(session_id=hook_input.session_id)
    record_turn(
        path=turns, prompt=hook_input.prompt, response=hook_input.response
    )
    return read_turns_tail(
        path=turns, max_characters=TRANSCRIPT_TAIL_MAX_CHARACTERS
    )


def turns_file(session_id: str) -> Path:
    return TURNS_DIRECTORY / f"{session_id}.txt"


def on_session_end(hook_input: HookInput) -> None:
    turns_file(session_id=hook_input.session_id).unlink(missing_ok=True)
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
        "client": hook_input.client,
        "model": hook_input.model,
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
