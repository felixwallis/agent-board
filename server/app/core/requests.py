from uuid import UUID

from app.core.config import TRANSCRIPT_TAIL_MAX_CHARACTERS
from app.core.types import NoteKind
from pydantic import BaseModel, Field


class SessionPlaceRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=200)
    repo: str = Field(min_length=1, max_length=300)
    branch: str = Field(default="", max_length=300)
    client: str = Field(default="", max_length=50)
    model: str = Field(default="", max_length=100)


class SessionTurnRequest(SessionPlaceRequest):
    head_commit: str = Field(default="", max_length=100)
    uncommitted: str = Field(default="", max_length=5000)
    transcript_tail: str = Field(
        default="", max_length=TRANSCRIPT_TAIL_MAX_CHARACTERS
    )


class NoteRequest(BaseModel):
    repo: str = Field(min_length=1, max_length=300)
    branch: str = Field(default="", max_length=300)
    kind: NoteKind = "note"
    text: str = Field(min_length=1, max_length=4000)
    project_id: UUID | None = None


class QuestionRequest(BaseModel):
    repo: str = Field(min_length=1, max_length=300)
    text: str = Field(min_length=1, max_length=4000)
    recipient_email: str = Field(default="", max_length=300)
    blocking: bool = False
    project_id: UUID | None = None
    session_id: str = Field(default="", max_length=200)


class ProjectRequest(BaseModel):
    repo: str = Field(min_length=1, max_length=300)
    name: str = Field(min_length=1, max_length=200)
    goal: str = Field(min_length=1, max_length=4000)
    people: list[str] = Field(min_length=1, max_length=10)
    session_id: str = Field(default="", max_length=200)


class ReplyRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class TextResponse(BaseModel):
    text: str


class KeyResponse(BaseModel):
    key: str
    expires_at: int


class ProjectResponse(BaseModel):
    project_id: UUID
    text: str


class QuestionResponse(BaseModel):
    question_id: UUID
    recipient_email: str


class SessionIdRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=200)
