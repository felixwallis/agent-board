from datetime import datetime
from uuid import UUID, uuid4

from app.core.types import (
    AgentRole,
    AgentStatus,
    Answerer,
    ConnectionKind,
    NoteKind,
    QuestionStatus,
    TaskStatus,
)
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Agents(Base):
    __tablename__ = "agents"

    agent_id: Mapped[str] = mapped_column(String, primary_key=True)
    email: Mapped[str] = mapped_column(String, index=True)
    repo: Mapped[str] = mapped_column(String, index=True)
    branch: Mapped[str] = mapped_column(String, default="")
    goal: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    pending_transcript: Mapped[str] = mapped_column(Text, default="")
    head_commit: Mapped[str] = mapped_column(String, default="")
    uncommitted: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[AgentStatus] = mapped_column(String, default="active")
    client: Mapped[str] = mapped_column(String, default="", server_default="")
    model: Mapped[str] = mapped_column(String, default="", server_default="")
    web_session_id: Mapped[str] = mapped_column(
        String, default="", server_default=""
    )
    team_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("teams.team_id"), nullable=True, index=True
    )
    role: Mapped[AgentRole] = mapped_column(
        String, default="solo", server_default="solo"
    )
    parent_agent_id: Mapped[str] = mapped_column(
        String, default="", server_default=""
    )
    notes_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    stop_nudges: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    summarized_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Notes(Base):
    __tablename__ = "notes"

    note_id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    agent_id: Mapped[str] = mapped_column(
        String, default="", server_default="", index=True
    )
    email: Mapped[str] = mapped_column(String, index=True)
    repo: Mapped[str] = mapped_column(String, index=True)
    branch: Mapped[str] = mapped_column(String, default="")
    kind: Mapped[NoteKind] = mapped_column(String)
    text: Mapped[str] = mapped_column(Text)
    team_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("teams.team_id"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Questions(Base):
    __tablename__ = "questions"

    question_id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    asker_email: Mapped[str] = mapped_column(String, index=True)
    asker_agent_id: Mapped[str] = mapped_column(
        String, default="", server_default=""
    )
    recipient_email: Mapped[str] = mapped_column(String, index=True)
    recipient_agent_id: Mapped[str] = mapped_column(
        String, default="", server_default=""
    )
    repo: Mapped[str] = mapped_column(String)
    text: Mapped[str] = mapped_column(Text)
    blocking: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[QuestionStatus] = mapped_column(String, default="pending")
    answer: Mapped[str] = mapped_column(Text, default="")
    answered_by: Mapped[Answerer | None] = mapped_column(String, nullable=True)
    sources: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    stand_in_guess: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="", server_default="")
    waiting_since: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    mentioned: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    slack_channel: Mapped[str] = mapped_column(String, default="")
    slack_thread_ts: Mapped[str] = mapped_column(String, default="", index=True)
    team_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("teams.team_id"), nullable=True, index=True
    )
    asker_seen: Mapped[bool] = mapped_column(Boolean, default=False)
    recipient_seen: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    answered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    messages: Mapped[list["QuestionMessages"]] = relationship(
        order_by="QuestionMessages.created_at", lazy="selectin"
    )


class QuestionMessages(Base):
    __tablename__ = "question_messages"

    message_id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    question_id: Mapped[UUID] = mapped_column(
        ForeignKey("questions.question_id"), index=True
    )
    author_email: Mapped[str] = mapped_column(String)
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Connections(Base):
    __tablename__ = "connections"
    __table_args__ = (
        Index(
            "connections_pair_kind",
            "first_agent_id",
            "second_agent_id",
            "kind",
            unique=True,
        ),
    )

    connection_id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    first_agent_id: Mapped[str] = mapped_column(String)
    first_email: Mapped[str] = mapped_column(String, index=True)
    first_repo: Mapped[str] = mapped_column(String)
    first_goal: Mapped[str] = mapped_column(Text)
    second_agent_id: Mapped[str] = mapped_column(String)
    second_email: Mapped[str] = mapped_column(String, index=True)
    second_repo: Mapped[str] = mapped_column(String)
    second_goal: Mapped[str] = mapped_column(Text)
    kind: Mapped[ConnectionKind] = mapped_column(
        String, default="related", server_default="related"
    )
    reason: Mapped[str] = mapped_column(Text)
    suggestion: Mapped[str] = mapped_column(Text)
    first_seen: Mapped[bool] = mapped_column(Boolean, default=False)
    second_seen: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class OrgContext(Base):
    __tablename__ = "org_context"
    __table_args__ = (UniqueConstraint("agent_id", "note_id"),)

    item_id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    agent_id: Mapped[str] = mapped_column(String, index=True)
    note_id: Mapped[UUID] = mapped_column(ForeignKey("notes.note_id"))
    why: Mapped[str] = mapped_column(Text)
    seen: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Teams(Base):
    __tablename__ = "teams"

    team_id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String)
    goal: Mapped[str] = mapped_column(Text)
    repo: Mapped[str] = mapped_column(String)
    owner_email: Mapped[str] = mapped_column(String, index=True)
    slack_channel: Mapped[str] = mapped_column(String, default="")
    slack_thread_ts: Mapped[str] = mapped_column(String, default="", index=True)
    digest_posted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    people: Mapped[list["TeamPeople"]] = relationship(
        back_populates="team",
        order_by="TeamPeople.created_at",
        lazy="selectin",
    )


class TeamPeople(Base):
    __tablename__ = "team_people"
    __table_args__ = (UniqueConstraint("team_id", "email"),)

    member_id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    team_id: Mapped[UUID] = mapped_column(
        ForeignKey("teams.team_id"), index=True
    )
    email: Mapped[str] = mapped_column(String, index=True)
    joined: Mapped[bool] = mapped_column(Boolean, default=False)
    mentioned: Mapped[bool] = mapped_column(Boolean, default=False)
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    team: Mapped[Teams] = relationship(back_populates="people")


class Tasks(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        Index(
            "ix_tasks_team_status_created", "team_id", "status", "created_at"
        ),
    )

    task_id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.team_id"))
    title: Mapped[str] = mapped_column(String)
    detail: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[TaskStatus] = mapped_column(String, default="open")
    created_by_agent_id: Mapped[str] = mapped_column(String)
    created_by_email: Mapped[str] = mapped_column(String)
    claimed_by_agent_id: Mapped[str] = mapped_column(String, default="")
    claimed_by_email: Mapped[str] = mapped_column(String, default="")
    result: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    claimed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class PluginInstalls(Base):
    __tablename__ = "plugin_installs"

    email: Mapped[str] = mapped_column(String, primary_key=True)
    version: Mapped[str] = mapped_column(String, default="")
    seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
