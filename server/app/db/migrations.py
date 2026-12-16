from sqlalchemy import Connection, Engine, inspect, text

SCHEMA_VERSION = 3
MIGRATION_LOCK = 4_242_001

AGENTS_AND_TEAMS = (
    "alter table sessions rename to agents",
    "alter table agents rename column session_id to agent_id",
    "alter index sessions_pkey rename to agents_pkey",
    "alter index ix_sessions_email rename to ix_agents_email",
    "alter index ix_sessions_repo rename to ix_agents_repo",
    "alter table projects rename to teams",
    "alter table teams rename column project_id to team_id",
    "alter index projects_pkey rename to teams_pkey",
    "alter index ix_projects_owner_email rename to ix_teams_owner_email",
    "alter index ix_projects_slack_thread_ts "
    "rename to ix_teams_slack_thread_ts",
    "alter table project_members rename to team_people",
    "alter table team_people rename column project_id to team_id",
    "alter index project_members_pkey rename to team_people_pkey",
    "alter index ix_project_members_email rename to ix_team_people_email",
    "alter index ix_project_members_project_id "
    "rename to ix_team_people_team_id",
    "alter index project_members_project_id_email_key "
    "rename to team_people_team_id_email_key",
    "alter table team_people rename constraint "
    "project_members_project_id_fkey to team_people_team_id_fkey",
    "alter table notes rename column project_id to team_id",
    "alter index ix_notes_project_id rename to ix_notes_team_id",
    "alter table notes rename constraint notes_project_id_fkey "
    "to notes_team_id_fkey",
    "alter table questions rename column project_id to team_id",
    "alter table questions rename column asker_session_id to asker_agent_id",
    "alter index ix_questions_project_id rename to ix_questions_team_id",
    "alter table questions rename constraint questions_project_id_fkey "
    "to questions_team_id_fkey",
    "alter table connections rename column first_session_id to first_agent_id",
    "alter table connections rename column second_session_id "
    "to second_agent_id",
    "alter table org_context rename column session_id to agent_id",
    "alter index ix_org_context_session_id rename to ix_org_context_agent_id",
    "alter index org_context_session_id_note_id_key "
    "rename to org_context_agent_id_note_id_key",
    "alter table org_context drop column email",
    "alter table agents add column team_id uuid references teams (team_id)",
    "create index ix_agents_team_id on agents (team_id)",
    "alter table agents add column role varchar not null default 'solo'",
    "alter table agents add column parent_agent_id varchar not null default ''",
    "alter table agents add column notes_seen_at timestamp with time zone",
    "alter table agents add column stop_nudges integer not null default 0",
    "alter table notes add column agent_id varchar not null default ''",
    "create index ix_notes_agent_id on notes (agent_id)",
    "alter table teams add column digest_posted_at timestamp with time zone",
)

SESSION_PLACES = (
    "alter table questions add column if not exists "
    "recipient_agent_id varchar not null default ''",
    "alter table agents add column if not exists "
    "web_session_id varchar not null default ''",
)


def apply_migrations(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text("select pg_advisory_xact_lock(:lock)"),
            {"lock": MIGRATION_LOCK},
        )
        connection.execute(
            text(
                "create table if not exists schema_version "
                "(version integer not null)"
            )
        )
        version = connection.scalar(
            text("select max(version) from schema_version")
        )
        if version is not None and version >= SCHEMA_VERSION:
            return
        if has_table(connection=connection, name="sessions"):
            for statement in AGENTS_AND_TEAMS:
                connection.execute(text(statement))
        if has_table(connection=connection, name="questions"):
            for statement in SESSION_PLACES:
                connection.execute(text(statement))
        connection.execute(
            text("insert into schema_version (version) values (:version)"),
            {"version": SCHEMA_VERSION},
        )


def has_table(connection: Connection, name: str) -> bool:
    return inspect(connection).has_table(name)
