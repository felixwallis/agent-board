from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal
from uuid import UUID

type NoteKind = Literal["note", "goal", "finding", "decision", "blocker"]
type SessionStatus = Literal["active", "idle"]
type QuestionStatus = Literal["pending", "answered", "escalated"]
type Answerer = Literal["stand_in", "human"]
type ConnectionKind = Literal["related", "conflict"]
type BranchState = Literal["found", "unknown", "unpushed", "unavailable"]


class BoardException(Exception):
    def __init__(self, message: str, status_code: int = 500):
        self.message = message
        self.status_code = status_code
        super().__init__(self.message)


@dataclass(frozen=True)
class Teammate:
    email: str


@dataclass(frozen=True)
class SessionRecord:
    session_id: str
    email: str
    repo: str
    branch: str
    goal: str
    summary: str
    uncommitted: str
    status: SessionStatus
    updated_at: datetime
    client: str
    model: str


@dataclass(frozen=True)
class NoteRecord:
    note_id: UUID
    email: str
    repo: str
    kind: NoteKind
    text: str
    created_at: datetime


@dataclass(frozen=True)
class ThreadMessage:
    author_email: str
    text: str


@dataclass(frozen=True)
class QuestionRecord:
    question_id: UUID
    asker_email: str
    recipient_email: str
    repo: str
    text: str
    blocking: bool
    status: QuestionStatus
    answer: str
    answered_by: Answerer | None
    sources: tuple[str, ...]
    stand_in_guess: str
    summary: str
    slack_channel: str
    slack_thread_ts: str
    messages: tuple[ThreadMessage, ...]
    project_id: UUID | None


@dataclass(frozen=True)
class TeammateHistory:
    sessions: tuple[SessionRecord, ...]
    notes: tuple[NoteRecord, ...]


@dataclass(frozen=True)
class Checkout:
    repo: str
    branch: str
    directory: Path
    branch_state: BranchState
    git_log: str


@dataclass(frozen=True)
class StandInAnswer:
    answer: str
    summary: str
    needs_human: bool
    reason: str
    sources: tuple[str, ...]


@dataclass(frozen=True)
class SearchHit:
    email: str
    repo: str
    kind: str
    text: str
    created_at: datetime


@dataclass(frozen=True)
class FoundConnection:
    other_session_id: str
    kind: ConnectionKind
    reason: str
    suggestion: str


@dataclass(frozen=True)
class ConnectionRecord:
    kind: ConnectionKind
    first_session_id: str
    first_email: str
    first_repo: str
    first_goal: str
    second_session_id: str
    second_email: str
    second_repo: str
    second_goal: str
    reason: str
    suggestion: str

    @property
    def same_person(self) -> bool:
        return self.first_email == self.second_email

    def viewer_sides(self, email: str, session_id: str) -> tuple[bool, bool]:
        if self.same_person:
            return (
                self.first_session_id == session_id,
                self.second_session_id == session_id,
            )
        return self.first_email == email, self.second_email == email


@dataclass(frozen=True)
class CandidateWork:
    session: SessionRecord
    notes: tuple[NoteRecord, ...]
    already_related: bool


@dataclass(frozen=True)
class ScanInput:
    source: SessionRecord
    source_notes: tuple[NoteRecord, ...]
    candidates: tuple[CandidateWork, ...]
    org_notes: tuple[NoteRecord, ...]


@dataclass(frozen=True)
class FoundContext:
    note_id: UUID
    why: str


@dataclass(frozen=True)
class ScanResult:
    connections: tuple[FoundConnection, ...]
    context: tuple[FoundContext, ...]


@dataclass(frozen=True)
class OrgContextRecord:
    author_email: str
    repo: str
    kind: NoteKind
    text: str
    why: str


@dataclass(frozen=True)
class ProjectMemberRecord:
    email: str
    joined: bool


@dataclass(frozen=True)
class ProjectRecord:
    project_id: UUID
    name: str
    goal: str
    repo: str
    owner_email: str
    members: tuple[ProjectMemberRecord, ...]
    slack_channel: str
    slack_thread_ts: str


@dataclass(frozen=True)
class ProjectView:
    project: ProjectRecord
    notes: tuple[NoteRecord, ...]
    invited: bool


@dataclass(frozen=True)
class ProjectNudge:
    project: ProjectRecord
    email: str
    activity: int


@dataclass(frozen=True)
class PluginInstallRecord:
    email: str
    version: str
    seen_at: datetime
