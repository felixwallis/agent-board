import json
import re
from pathlib import Path

from agent_board.core.settings import ANTIGRAVITY

USER_REQUEST_PATTERN = re.compile(
    r"<USER_REQUEST>(.*?)</USER_REQUEST>", re.DOTALL
)


def read_transcript_tail(path: Path, max_characters: int, client: str) -> str:
    if not path.is_file():
        return ""
    turns = [
        turn
        for line in path.read_text().splitlines()
        if (turn := render_line(line=line, client=client))
    ]
    tail: list[str] = []
    length = 0
    for turn in reversed(turns):
        if length + len(turn) > max_characters:
            break
        tail.append(turn)
        length += len(turn)
    return "\n\n".join(reversed(tail))


def render_line(line: str, client: str) -> str:
    try:
        entry = json.loads(line)
    except json.JSONDecodeError:
        return ""
    if not isinstance(entry, dict):
        return ""
    if client == ANTIGRAVITY:
        return render_antigravity_entry(entry=entry)
    return render_claude_entry(entry=entry)


def render_antigravity_entry(entry: dict[str, object]) -> str:
    content = entry.get("content")
    if not isinstance(content, str):
        return ""
    if entry.get("type") == "USER_INPUT":
        match = USER_REQUEST_PATTERN.search(content)
        return f"USER: {match.group(1).strip()}" if match else ""
    if entry.get("type") == "PLANNER_RESPONSE" and content.strip():
        return f"ASSISTANT: {content.strip()}"
    return ""


def render_claude_entry(entry: dict[str, object]) -> str:
    role = entry.get("type")
    if not isinstance(role, str) or role not in ("user", "assistant"):
        return ""
    message = entry.get("message")
    if not isinstance(message, dict):
        return ""
    text = render_content(content=message.get("content"))
    return f"{role.upper()}: {text}" if text else ""


def render_content(content: object) -> str:
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, list):
        return ""
    texts = [
        block["text"].strip()
        for block in content
        if isinstance(block, dict)
        and block.get("type") == "text"
        and isinstance(block.get("text"), str)
    ]
    return "\n".join(text for text in texts if text)
