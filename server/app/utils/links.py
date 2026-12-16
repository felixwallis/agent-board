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


def viewer_code(email: str) -> str:
    return sign_text(text=f"viewer/{email}", secret=LINK_SECRET)


def page_text(page: str, viewer: str) -> str:
    return f"{page}/{viewer}" if viewer else page


def team_link_is_valid(team_id: UUID, viewer: str, key: str) -> bool:
    return signature_is_valid(
        text=page_text(page=f"team/{team_id}", viewer=viewer),
        key=key,
        secret=LINK_SECRET,
    )


def team_link(team_id: UUID, email: str) -> str:
    viewer = viewer_code(email=email)
    signature = sign_text(
        text=page_text(page=f"team/{team_id}", viewer=viewer),
        secret=LINK_SECRET,
    )
    return f"{SERVICE_URL}/t/{team_id}?viewer={viewer}&key={signature}"


def board_link_is_valid(until: int, viewer: str, key: str) -> bool:
    return signature_is_valid(
        text=page_text(page=f"board/{until}", viewer=viewer),
        key=key,
        secret=LINK_SECRET,
    )


def board_link(until: int, email: str) -> str:
    viewer = viewer_code(email=email)
    signature = sign_text(
        text=page_text(page=f"board/{until}", viewer=viewer),
        secret=LINK_SECRET,
    )
    return f"{SERVICE_URL}/board?until={until}&viewer={viewer}&key={signature}"


def session_link(agent: AgentRecord) -> str:
    if agent.web_session_id:
        return f"https://claude.ai/code/{agent.web_session_id}"
    if agent.client != "claude-code":
        return ""
    if not LOCAL_SESSION_ID.fullmatch(agent.agent_id):
        return ""
    return f"claude://resume?session={agent.agent_id}"
