from datetime import datetime
from uuid import UUID, uuid4

from app.core.types import (
    Answerer,
    ConnectionKind,
    NoteKind,
    QuestionStatus,
    SessionStatus,
)
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Sessions(Base):
    __tablename__ = "sessions"

    session_id: Mapped[str] = mapped_column(String, primary_key=True)
    email: Mapped[str] = mapped_column(String, index=True)
    repo: Mapped[str] = mapped_column(String, index=True)
    branch: Mapped[str] = mapped_column(String, default="")
    goal: Mapped[str] = mapped_column(Text, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    pending_transcript: Mapped[str] = mapped_column(Text, default="")
    head_commit: Mapped[str] = mapped_column(String, default="")
    uncommitted: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[SessionStatus] = mapped_column(String, default="active")
    client: Mapped[str] = mapped_column(String, default="", server_default="")
    model: Mapped[str] = mapped_column(String, default="", server_default="")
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
    email: Mapped[str] = mapped_column(String, index=True)
    repo: Mapped[str] = mapped_column(String, index=True)
    branch: Mapped[str] = mapped_column(String, default="")
    kind: Mapped[NoteKind] = mapped_column(String)
    text: Mapped[str] = mapped_column(Text)
    project_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("projects.project_id"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Questions(Base):
    __tablename__ = "questions"

    question_id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    asker_email: Mapped[str] = mapped_column(String, index=True)
    asker_session_id: Mapped[str] = mapped_column(
        String, default="", server_default=""
    )
    recipient_email: Mapped[str] = mapped_column(String, index=True)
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
    project_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("projects.project_id"), nullable=True, index=True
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

    connection_id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    first_session_id: Mapped[str] = mapped_column(String)
    first_email: Mapped[str] = mapped_column(String, index=True)
    first_repo: Mapped[str] = mapped_column(String)
    first_goal: Mapped[str] = mapped_column(Text)
    second_session_id: Mapped[str] = mapped_column(String)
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
    __table_args__ = (UniqueConstraint("session_id", "note_id"),)

    item_id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    session_id: Mapped[str] = mapped_column(String, index=True)
    email: Mapped[str] = mapped_column(String, index=True)
    note_id: Mapped[UUID] = mapped_column(ForeignKey("notes.note_id"))
    why: Mapped[str] = mapped_column(Text)
    seen: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Projects(Base):
    __tablename__ = "projects"

    project_id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String)
    goal: Mapped[str] = mapped_column(Text)
    repo: Mapped[str] = mapped_column(String)
    owner_email: Mapped[str] = mapped_column(String, index=True)
    slack_channel: Mapped[str] = mapped_column(String, default="")
    slack_thread_ts: Mapped[str] = mapped_column(String, default="", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    members: Mapped[list["ProjectMembers"]] = relationship(
        back_populates="project",
        order_by="ProjectMembers.created_at",
        lazy="selectin",
    )


class ProjectMembers(Base):
    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "email"),)

    member_id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.project_id"), index=True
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
    project: Mapped[Projects] = relationship(back_populates="members")


class PluginInstalls(Base):
    __tablename__ = "plugin_installs"

    email: Mapped[str] = mapped_column(String, primary_key=True)
    version: Mapped[str] = mapped_column(String, default="")
    seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
