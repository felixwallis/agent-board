from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal
from uuid import UUID

type NoteKind = Literal["note", "goal", "finding", "decision", "blocker"]
type AgentStatus = Literal["active", "idle"]
type AgentRole = Literal["solo", "lead", "worker"]
type TaskStatus = Literal["open", "claimed", "done", "blocked"]
type HubState = Literal["running", "quiet", "ended"]
type HubRole = Literal["lead", "worker", "person"]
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
class Person:
    email: str


@dataclass(frozen=True)
class AgentRecord:
    agent_id: str
    email: str
    repo: str
    branch: str
    goal: str
    summary: str
    uncommitted: str
    status: AgentStatus
    updated_at: datetime
    client: str
    model: str
    web_session_id: str
    team_id: UUID | None
    role: AgentRole
    parent_agent_id: str
    stop_nudges: int


@dataclass(frozen=True)
class Viewer:
    agent_id: str
    email: str
    team_id: UUID | None
    role: AgentRole

    @property
    def is_worker(self) -> bool:
        return self.role == "worker"


@dataclass(frozen=True)
class NoteRecord:
    note_id: UUID
    agent_id: str
    email: str
    repo: str
    kind: NoteKind
    text: str
    created_at: datetime


@dataclass(frozen=True)
class NoteDraft:
    agent_id: str
    email: str
    repo: str
    branch: str
    kind: NoteKind
    text: str
    team_id: UUID | None


@dataclass(frozen=True)
class ThreadMessage:
    author_email: str
    text: str


@dataclass(frozen=True)
class QuestionRecord:
    question_id: UUID
    asker_email: str
    asker_agent_id: str
    recipient_email: str
    recipient_agent_id: str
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
    team_id: UUID | None
    created_at: datetime
    answered_at: datetime | None


@dataclass(frozen=True)
class WorkerHistory:
    agent: AgentRecord
    task_titles: tuple[str, ...]


@dataclass(frozen=True)
class PersonHistory:
    agents: tuple[AgentRecord, ...]
    workers: tuple[WorkerHistory, ...]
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
    agent_id: str


@dataclass(frozen=True)
class SearchHit:
    email: str
    repo: str
    kind: str
    text: str
    created_at: datetime


@dataclass(frozen=True)
class FoundConnection:
    other_agent_id: str
    kind: ConnectionKind
    reason: str
    suggestion: str


@dataclass(frozen=True)
class ConnectionRecord:
    kind: ConnectionKind
    first_agent_id: str
    first_email: str
    first_repo: str
    first_goal: str
    second_agent_id: str
    second_email: str
    second_repo: str
    second_goal: str
    reason: str
    suggestion: str

    @property
    def same_person(self) -> bool:
        return self.first_email == self.second_email


@dataclass(frozen=True)
class CandidateWork:
    agent: AgentRecord
    notes: tuple[NoteRecord, ...]
    already_related: bool


@dataclass(frozen=True)
class ScanInput:
    source: AgentRecord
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
class TeamPersonRecord:
    email: str
    joined: bool


@dataclass(frozen=True)
class TeamRecord:
    team_id: UUID
    name: str
    goal: str
    repo: str
    owner_email: str
    people: tuple[TeamPersonRecord, ...]
    slack_channel: str
    slack_thread_ts: str


@dataclass(frozen=True)
class TeamView:
    team: TeamRecord
    notes: tuple[NoteRecord, ...]
    invited: bool


@dataclass(frozen=True)
class TeamNudge:
    team: TeamRecord
    email: str
    activity: int


@dataclass(frozen=True)
class TaskRecord:
    task_id: UUID
    team_id: UUID
    title: str
    detail: str
    status: TaskStatus
    created_by_email: str
    claimed_by_agent_id: str
    claimed_by_email: str
    result: str
    created_at: datetime
    claimed_at: datetime | None
    finished_at: datetime | None


@dataclass(frozen=True)
class TaskCounts:
    open: int
    claimed: int
    done: int
    blocked: int

    @property
    def finished(self) -> bool:
        return self.open == 0 and self.claimed == 0


@dataclass(frozen=True)
class FinishedTask:
    task: TaskRecord
    counts: TaskCounts


@dataclass(frozen=True)
class TeamAgentRecord:
    agent: AgentRecord
    task_title: str


@dataclass(frozen=True)
class TeamStatus:
    team: TeamRecord
    agents: tuple[TeamAgentRecord, ...]
    counts: TaskCounts
    tasks: tuple[TaskRecord, ...]


@dataclass(frozen=True)
class BoardSource:
    title: str
    statuses: tuple[TeamStatus, ...]
    solo_agents: tuple[AgentRecord, ...]
    questions: tuple[QuestionRecord, ...]
    notes: tuple[NoteRecord, ...]
    whole_board: bool
    viewer: str
    now: datetime


@dataclass(frozen=True)
class BoardTeam:
    id: str
    name: str
    goal: str
    counts: TaskCounts
    link: str


@dataclass(frozen=True)
class BoardHub:
    id: str
    role: HubRole
    label: str
    state: HubState
    team: int
    lead: str
    doing: str
    is_own: bool
    link: str


@dataclass(frozen=True)
class BoardTask:
    id: str
    title: str
    status: TaskStatus
    team: int
    hub: str
    worker: str
    moment: str
    reason: str
    warning: str
    result: str
    detail: str


@dataclass(frozen=True)
class BoardMessage:
    id: str
    sender: str
    receiver: str
    text: str
    outcome: str
    answered: bool
    moment: str
    asked: str
    waiting_for: str
    gist: str
    background: str
    answer: str
    replies: str


@dataclass(frozen=True)
class BoardPage:
    title: str
    whole_board: bool
    teams: tuple[BoardTeam, ...]
    hubs: tuple[BoardHub, ...]
    tasks: tuple[BoardTask, ...]
    messages: tuple[BoardMessage, ...]


@dataclass(frozen=True)
class PluginInstallRecord:
    email: str
    version: str
    seen_at: datetime
