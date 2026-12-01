import json
from dataclasses import dataclass
from pathlib import Path

import httpx
from agent_board.core.settings import (
    LATEST_PLUGIN_MANIFEST_URL,
    UPDATE_CHECK_TIMEOUT_SECONDS,
)

INSTALLED_PLUGIN_MANIFEST = (
    Path(__file__).resolve().parents[3] / ".claude-plugin" / "plugin.json"
)


@dataclass(frozen=True)
class PluginUpdate:
    installed: str
    latest: str


def installed_version() -> str:
    return read_version(text=INSTALLED_PLUGIN_MANIFEST.read_text())


def find_plugin_update() -> PluginUpdate | None:
    latest = fetch_latest_version()
    installed = installed_version()
    if not latest or version_parts(latest) <= version_parts(installed):
        return None
    return PluginUpdate(installed=installed, latest=latest)


def fetch_latest_version() -> str:
    try:
        response = httpx.get(
            LATEST_PLUGIN_MANIFEST_URL, timeout=UPDATE_CHECK_TIMEOUT_SECONDS
        )
        response.raise_for_status()
    except httpx.HTTPError:
        return ""
    return read_version(text=response.text)


def read_version(text: str) -> str:
    version = json.loads(text).get("version")
    if not isinstance(version, str):
        return ""
    return version


def version_parts(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split(".") if part.isdigit())
