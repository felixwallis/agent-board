import json
from dataclasses import dataclass
from pathlib import Path

from agent_board.core.exceptions import BoardClientException
from agent_board.core.settings import ANTIGRAVITY, CLAUDE_CODE


@dataclass(frozen=True)
class HookInput:
    client: str
    session_id: str
    cwd: Path
    transcript_path: Path
    prompt: str
    model: str
    first_call: bool


@dataclass(frozen=True)
class HookOutput:
    event_name: str
    text: str
    notice: str = ""
    block: bool = False


def read_hook_input(text: str, client: str) -> HookInput:
    payload = json.loads(text)
    if client == ANTIGRAVITY:
        return read_antigravity_input(payload=payload)
    return read_claude_input(payload=payload)


def read_claude_input(payload: dict[str, object]) -> HookInput:
    return HookInput(
        client=CLAUDE_CODE,
        session_id=read_required(payload=payload, key="session_id"),
        cwd=Path(read_required(payload=payload, key="cwd")),
        transcript_path=Path(
            read_string(payload=payload, key="transcript_path")
        ),
        prompt=read_string(payload=payload, key="prompt"),
        model=read_string(payload=payload, key="model"),
        first_call=True,
    )


def read_antigravity_input(payload: dict[str, object]) -> HookInput:
    return HookInput(
        client=ANTIGRAVITY,
        session_id=read_required(payload=payload, key="conversationId"),
        cwd=Path(read_required(payload=payload, key="cwd")),
        transcript_path=Path(
            read_string(payload=payload, key="transcriptPath")
        ),
        prompt=read_string(payload=payload, key="lastUserInput"),
        model=read_string(payload=payload, key="modelName"),
        first_call=payload.get("invocationNum", 0) == 0,
    )


def read_required(payload: dict[str, object], key: str) -> str:
    value = read_string(payload=payload, key=key)
    if not value:
        raise BoardClientException(message=f"The hook input has no {key}")
    return value


def read_string(payload: dict[str, object], key: str) -> str:
    value = payload.get(key, "")
    return value if isinstance(value, str) else ""


def render_hook_output(client: str, output: HookOutput | None) -> str:
    if client == ANTIGRAVITY:
        return json.dumps(render_antigravity_output(output=output))
    if output is None:
        return ""
    return json.dumps(render_claude_output(output=output))


def render_claude_output(output: HookOutput) -> dict[str, object]:
    if output.block:
        return {"decision": "block", "reason": output.text}
    rendered: dict[str, object] = {
        "hookSpecificOutput": {
            "hookEventName": output.event_name,
            "additionalContext": output.text,
        }
    }
    if output.notice:
        rendered["systemMessage"] = output.notice
    return rendered


def render_antigravity_output(output: HookOutput | None) -> dict[str, object]:
    if output is None:
        return {}
    steps: list[dict[str, object]] = [
        {"systemMessage": {"systemMessage": output.text}}
    ]
    if output.notice:
        steps.append(
            {
                "systemMessage": {
                    "systemMessage": "",
                    "metadata": {"user_markdown": output.notice},
                }
            }
        )
    return {"injectSteps": steps}
