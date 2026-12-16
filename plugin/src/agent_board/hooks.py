import sys

from agent_board.core.api import (
    BoardClientException,
    JsonValue,
    get_from_board,
    post_to_board,
    read_text,
)
from agent_board.core.callers import save_session_folder
from agent_board.core.clients import (
    HookInput,
    HookOutput,
    read_hook_input,
    render_hook_output,
)
from agent_board.core.privacy import (
    is_shared,
    mark_private,
    mark_shared,
    sharing_is_off,
)
from agent_board.core.repository import RepositoryState, read_repository_state
from agent_board.core.settings import (
    ANTIGRAVITY,
    CLAUDE_CODE,
    PARENT_AGENT_ID,
    TEAM_ID,
    TEAM_ROLE,
    TRANSCRIPT_TAIL_MAX_CHARACTERS,
    WEB_SESSION_ID,
)
from agent_board.core.transcript import read_transcript_tail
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

SHARE_COMMANDS = ("/agent-board:share", "/share")
PRIVATE_COMMANDS = ("/agent-board:private", "/private")


def main() -> None:
    event = sys.argv[1] if len(sys.argv) > 1 else ""
    client = sys.argv[2] if len(sys.argv) > 2 else CLAUDE_CODE
    try:
        hook_input = read_hook_input(text=sys.stdin.read(), client=client)
        output = run_hook(event=event, hook_input=hook_input)
    except BoardClientException as error:
        print(f"Agent board: {error.message}", file=sys.stderr)
        sys.exit(1)
    rendered = render_hook_output(client=client, output=output)
    if rendered:
        print(rendered)


def run_hook(event: str, hook_input: HookInput) -> HookOutput | None:
    if hook_input.client == ANTIGRAVITY and hook_input.first_call:
        save_session_folder(
            session_id=hook_input.session_id, directory=hook_input.cwd
        )
    match event:
        case "session-start":
            return on_session_start(hook_input=hook_input)
        case "user-prompt-submit":
            return on_user_prompt_submit(hook_input=hook_input)
        case "stop":
            return on_stop(hook_input=hook_input)
        case "session-end":
            return on_session_end(hook_input=hook_input)
        case _:
            raise BoardClientException(message=f"Unknown hook {event}")


def on_session_start(hook_input: HookInput) -> HookOutput:
    update = find_plugin_update()
    text, notice = build_session_start(hook_input=hook_input)
    output = HookOutput(event_name="SessionStart", text=text, notice=notice)
    if update is None:
        return output
    return add_update_nudge(
        output=output, update=update, client=hook_input.client
    )


def build_session_start(hook_input: HookInput) -> tuple[str, str]:
    if sharing_is_off(directory=hook_input.cwd):
        return SHARING_OFF_NOTICE, ""
    state = read_repository_state(directory=hook_input.cwd)
    if is_shared(session_id=hook_input.session_id, directory=hook_input.cwd):
        body = post_to_board(
            path="/api/agents/start",
            body={
                **agent_place(hook_input=hook_input, state=state),
                **team_place(),
            },
        )
        return f"{GUIDANCE}\n\n{read_text(body=body)}", ""
    body = get_from_board(
        path="/api/briefing",
        params={"repo": state.repo, "agent_id": hook_input.session_id},
    )
    return (
        f"{GUIDANCE}\n\n{SHARING_NUDGE}\n\n{read_text(body=body)}",
        PRIVATE_SESSION_MESSAGE,
    )


def add_update_nudge(
    output: HookOutput, update: PluginUpdate, client: str
) -> HookOutput:
    command = UPDATE_COMMANDS[client]
    nudge = UPDATE_NUDGE.format(
        latest=update.latest, installed=update.installed, command=command
    )
    message = UPDATE_MESSAGE.format(
        latest=update.latest, installed=update.installed, command=command
    )
    return HookOutput(
        event_name=output.event_name,
        text=f"{nudge}\n\n{output.text}",
        notice="\n".join(line for line in (message, output.notice) if line),
    )


def on_user_prompt_submit(hook_input: HookInput) -> HookOutput | None:
    if not hook_input.first_call:
        return None
    words = hook_input.prompt.split()
    command = words[0] if words else ""
    if command in PRIVATE_COMMANDS:
        mark_private(session_id=hook_input.session_id)
        post_to_board(
            path="/api/agents/forget",
            body={"agent_id": hook_input.session_id},
        )
        return HookOutput(event_name="UserPromptSubmit", text=PRIVATE_NOTICE)
    if command in SHARE_COMMANDS:
        mark_shared(session_id=hook_input.session_id)
        post_to_board(
            path="/api/agents/start",
            body=agent_place(
                hook_input=hook_input,
                state=read_repository_state(directory=hook_input.cwd),
            ),
        )
        return HookOutput(event_name="UserPromptSubmit", text=SHARED_NOTICE)
    text = read_text(
        body=get_from_board(
            path="/api/inbox", params={"agent_id": hook_input.session_id}
        )
    )
    if not text:
        return None
    return HookOutput(event_name="UserPromptSubmit", text=text)


def on_stop(hook_input: HookInput) -> HookOutput | None:
    if not is_shared(
        session_id=hook_input.session_id, directory=hook_input.cwd
    ):
        return None
    state = read_repository_state(directory=hook_input.cwd)
    body = post_to_board(
        path="/api/agents/turn",
        body={
            **agent_place(hook_input=hook_input, state=state),
            "head_commit": state.head_commit,
            "uncommitted": state.uncommitted,
            "transcript_tail": read_transcript_tail(
                path=hook_input.transcript_path,
                max_characters=TRANSCRIPT_TAIL_MAX_CHARACTERS,
                client=hook_input.client,
            ),
        },
    )
    next_step = read_text(body=body)
    if not next_step or hook_input.client == ANTIGRAVITY:
        return None
    return HookOutput(event_name="Stop", text=next_step, block=True)


def on_session_end(hook_input: HookInput) -> None:
    if not is_shared(
        session_id=hook_input.session_id, directory=hook_input.cwd
    ):
        return
    state = read_repository_state(directory=hook_input.cwd)
    post_to_board(
        path="/api/agents/end",
        body=agent_place(hook_input=hook_input, state=state),
    )


def agent_place(
    hook_input: HookInput, state: RepositoryState
) -> dict[str, JsonValue]:
    return {
        "agent_id": hook_input.session_id,
        "repo": state.repo,
        "branch": state.branch,
        "client": hook_input.client,
        "model": hook_input.model,
        "web_session_id": WEB_SESSION_ID,
    }


def team_place() -> dict[str, JsonValue]:
    if not TEAM_ID:
        return {}
    return {
        "team_id": TEAM_ID,
        "role": TEAM_ROLE,
        "parent_agent_id": PARENT_AGENT_ID,
    }
