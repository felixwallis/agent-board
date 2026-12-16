import os
from pathlib import Path

DEPLOYED_BOARD_URL = "https://agent-board-ka7b6hhlha-nw.a.run.app"
BOARD_URL = os.getenv("AGENT_BOARD_URL", DEPLOYED_BOARD_URL).rstrip("/")
BOARD_KEY = os.getenv("AGENT_BOARD_KEY", "")
SHARE_EVERY_SESSION = os.getenv("AGENT_BOARD_SHARE", "") == "1"
AGENT_ID = os.getenv("CLAUDE_CODE_SESSION_ID") or os.getenv(
    "ANTIGRAVITY_CONVERSATION_ID", ""
)
TEAM_ID = os.getenv("AGENT_BOARD_TEAM", "")
TEAM_ROLE = os.getenv("AGENT_BOARD_ROLE", "worker")
PARENT_AGENT_ID = os.getenv("AGENT_BOARD_PARENT", "")

CLAUDE_CODE = "claude-code"
ANTIGRAVITY = "antigravity"

LATEST_PLUGIN_MANIFEST_URL = (
    "https://raw.githubusercontent.com/felixwallis/agent-board/main/"
    "plugin/.claude-plugin/plugin.json"
)
UPDATE_CHECK_TIMEOUT_SECONDS = 3.0

CONFIG_DIRECTORY = Path.home() / ".config" / "agent-board"
TOKEN_FILE = CONFIG_DIRECTORY / "identity-token.json"
SIGN_IN_FILE = CONFIG_DIRECTORY / "google-sign-in.json"
PAUSE_FILE = CONFIG_DIRECTORY / "paused"
PRIVATE_SESSIONS_DIRECTORY = CONFIG_DIRECTORY / "private-sessions"
PRIVATE_FOLDER_MARKER = ".agent-board-private"
SHARED_SESSIONS_DIRECTORY = CONFIG_DIRECTORY / "shared-sessions"
SHARED_FOLDER_MARKER = ".agent-board-shared"

TOKEN_REFRESH_MARGIN_SECONDS = 300
GCLOUD_TIMEOUT_SECONDS = 30
SIGN_IN_TIMEOUT_SECONDS = 100

GOOGLE_OAUTH_CLIENT_ID = ""
GOOGLE_OAUTH_CLIENT_SECRET = ""
REQUEST_TIMEOUT_SECONDS = 30.0
TRANSCRIPT_TAIL_MAX_CHARACTERS = 40_000
UNCOMMITTED_MAX_CHARACTERS = 4_000
