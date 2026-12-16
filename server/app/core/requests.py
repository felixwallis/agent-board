from typing import Literal
from uuid import UUID

from app.core.config import (
    TASKS_PER_CALL_LIMIT,
    TRANSCRIPT_TAIL_MAX_CHARACTERS,
)
from app.core.types import AgentRole, NoteKind
from pydantic import BaseModel, Field

WEB_SESSION_ID_PATTERN = r"^(session_[A-Za-z0-9]+)?$"


class AgentIdRequest(BaseModel):
    agent_id: str = Field(min_length=1, max_length=200)


class AgentPlaceRequest(AgentIdRequest):
    repo: str = Field(min_length=1, max_length=300)
    branch: str = Field(default="", max_length=300)
    client: str = Field(default="", max_length=50)
    model: str = Field(default="", max_length=100)
    web_session_id: str = Field(
        default="", max_length=200, pattern=WEB_SESSION_ID_PATTERN
    )


class AgentStartRequest(AgentPlaceRequest):
    team_id: UUID | None = None
    role: AgentRole = "solo"
    parent_agent_id: str = Field(default="", max_length=200)


class AgentTurnRequest(AgentPlaceRequest):
    head_commit: str = Field(default="", max_length=100)
    uncommitted: str = Field(default="", max_length=5000)
    transcript_tail: str = Field(
        default="", max_length=TRANSCRIPT_TAIL_MAX_CHARACTERS
    )


class JoinTeamRequest(AgentPlaceRequest):
    role: Literal["lead", "worker"] = "worker"


class NoteRequest(AgentIdRequest):
    repo: str = Field(min_length=1, max_length=300)
    branch: str = Field(default="", max_length=300)
    kind: NoteKind = "note"
    text: str = Field(min_length=1, max_length=4000)
    team_id: UUID | None = None


class QuestionRequest(AgentIdRequest):
    repo: str = Field(min_length=1, max_length=300)
    text: str = Field(min_length=1, max_length=4000)
    recipient_email: str = Field(default="", max_length=300)
    blocking: bool = False
    team_id: UUID | None = None


class TeamRequest(AgentIdRequest):
    repo: str = Field(min_length=1, max_length=300)
    branch: str = Field(default="", max_length=300)
    name: str = Field(min_length=1, max_length=200)
    goal: str = Field(min_length=1, max_length=4000)
    people: list[str] = Field(default_factory=list, max_length=10)


class TaskDraft(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    detail: str = Field(default="", max_length=4000)


class TasksRequest(AgentIdRequest):
    tasks: list[TaskDraft] = Field(
        min_length=1, max_length=TASKS_PER_CALL_LIMIT
    )


class FinishTaskRequest(AgentIdRequest):
    result: str = Field(min_length=1, max_length=4000)
    blocked: bool = False


class ReplyRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class TeamReplyRequest(ReplyRequest):
    agent_id: str = Field(default="", max_length=200)


class TextResponse(BaseModel):
    text: str


class KeyResponse(BaseModel):
    key: str
    expires_at: int


class TeamResponse(BaseModel):
    team_id: UUID
    text: str


class TaskResponse(BaseModel):
    task_id: UUID | None
    text: str


class QuestionResponse(BaseModel):
    question_id: UUID
    recipient_email: str
