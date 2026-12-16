from pathlib import Path

from agent_board.core.settings import (
    PAUSE_FILE,
    PRIVATE_FOLDER_MARKER,
    PRIVATE_SESSIONS_DIRECTORY,
    SHARE_EVERY_SESSION,
    SHARED_FOLDER_MARKER,
    SHARED_SESSIONS_DIRECTORY,
    TEAM_ID,
)


def is_shared(session_id: str, directory: Path) -> bool:
    if sharing_is_off(directory=directory):
        return False
    if TEAM_ID:
        return True
    if marker(
        folder=PRIVATE_SESSIONS_DIRECTORY, session_id=session_id
    ).exists():
        return False
    if SHARE_EVERY_SESSION:
        return True
    return marker(
        folder=SHARED_SESSIONS_DIRECTORY, session_id=session_id
    ).exists() or folder_has(directory=directory, name=SHARED_FOLDER_MARKER)


def sharing_is_off(directory: Path) -> bool:
    return PAUSE_FILE.exists() or folder_has(
        directory=directory, name=PRIVATE_FOLDER_MARKER
    )


def mark_shared(session_id: str) -> None:
    set_marker(
        session_id=session_id,
        add=SHARED_SESSIONS_DIRECTORY,
        remove=PRIVATE_SESSIONS_DIRECTORY,
    )


def mark_private(session_id: str) -> None:
    set_marker(
        session_id=session_id,
        add=PRIVATE_SESSIONS_DIRECTORY,
        remove=SHARED_SESSIONS_DIRECTORY,
    )


def set_marker(session_id: str, add: Path, remove: Path) -> None:
    marker(folder=remove, session_id=session_id).unlink(missing_ok=True)
    added = marker(folder=add, session_id=session_id)
    added.parent.mkdir(parents=True, exist_ok=True)
    added.touch()


def folder_has(directory: Path, name: str) -> bool:
    return any(
        (folder / name).exists() for folder in (directory, *directory.parents)
    )


def marker(folder: Path, session_id: str) -> Path:
    return folder / Path(session_id).name
