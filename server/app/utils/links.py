import hashlib
import hmac
import re
from uuid import UUID

from app.core.config import LINK_SECRET, SERVICE_URL
from app.core.types import AgentRecord

LOCAL_SESSION_ID = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}"
)


def sign_text(text: str, secret: str) -> str:
    return hmac.new(secret.encode(), text.encode(), hashlib.sha256).hexdigest()[
        :32
    ]


def signature_is_valid(text: str, key: str, secret: str) -> bool:
    return hmac.compare_digest(
        sign_text(text=text, secret=secret).encode(), key.encode()
    )


def question_link_is_valid(question_id: UUID, key: str) -> bool:
    return signature_is_valid(
        text=str(question_id), key=key, secret=LINK_SECRET
    )


def details_link(question_id: UUID) -> str:
    signature = sign_text(text=str(question_id), secret=LINK_SECRET)
    return f"{SERVICE_URL}/q/{question_id}?key={signature}"


def team_link_is_valid(team_id: UUID, key: str) -> bool:
    return signature_is_valid(
        text=f"team/{team_id}", key=key, secret=LINK_SECRET
    )


def team_link(team_id: UUID) -> str:
    signature = sign_text(text=f"team/{team_id}", secret=LINK_SECRET)
    return f"{SERVICE_URL}/t/{team_id}?key={signature}"


def board_link_is_valid(until: int, key: str) -> bool:
    return signature_is_valid(
        text=f"board/{until}", key=key, secret=LINK_SECRET
    )


def board_link(until: int) -> str:
    signature = sign_text(text=f"board/{until}", secret=LINK_SECRET)
    return f"{SERVICE_URL}/board?until={until}&key={signature}"


def session_link(agent: AgentRecord) -> str:
    if agent.web_session_id:
        return f"https://claude.ai/code/{agent.web_session_id}"
    if agent.client != "claude-code":
        return ""
    if not LOCAL_SESSION_ID.fullmatch(agent.agent_id):
        return ""
    return f"claude://resume?session={agent.agent_id}"
