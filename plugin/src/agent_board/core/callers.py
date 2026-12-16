from collections.abc import Mapping
from pathlib import Path

from agent_board.core.exceptions import BoardClientException
from agent_board.core.settings import AGENT_ID, SESSION_FOLDERS_DIRECTORY

ROOT_CONVERSATION_KEY = "antigravity.google/root_conversation_id"
CONVERSATION_KEY = "antigravity.google/conversation_id"


def read_agent_id(meta: Mapping[str, object]) -> str:
    return read_conversation_id(meta=meta) or AGENT_ID


def read_directory(meta: Mapping[str, object]) -> Path:
    conversation_id = read_conversation_id(meta=meta)
    if not conversation_id:
        return Path.cwd()
    return read_session_folder(session_id=conversation_id)


def read_conversation_id(meta: Mapping[str, object]) -> str:
    for key in (ROOT_CONVERSATION_KEY, CONVERSATION_KEY):
        value = meta.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def save_session_folder(session_id: str, directory: Path) -> None:
    SESSION_FOLDERS_DIRECTORY.mkdir(parents=True, exist_ok=True)
    folder_file(session_id=session_id).write_text(str(directory))


def read_session_folder(session_id: str) -> Path:
    saved = folder_file(session_id=session_id)
    if not saved.exists():
        raise BoardClientException(
            message="The board does not know this conversation's folder yet. "
            "Ask the user to send another message, then try again."
        )
    return Path(saved.read_text())


def folder_file(session_id: str) -> Path:
    return SESSION_FOLDERS_DIRECTORY / Path(session_id).name
