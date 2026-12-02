from sqlalchemy import Engine, text

MIGRATIONS = (
    "alter table questions add column if not exists summary text "
    "not null default ''",
    "alter table questions add column if not exists waiting_since "
    "timestamp with time zone",
    "alter table questions add column if not exists mentioned boolean "
    "not null default false",
    "alter table connections add column if not exists kind text "
    "not null default 'related'",
    "alter table connections drop constraint if exists "
    "connections_first_session_id_second_session_id_key",
    "create unique index if not exists connections_pair_kind on connections "
    "(first_session_id, second_session_id, kind)",
    "drop table if exists pending_replies",
    "update questions set status = 'escalated' where status = 'clarifying'",
    "alter table notes add column if not exists project_id uuid "
    "references projects (project_id)",
    "create index if not exists ix_notes_project_id on notes (project_id)",
    "alter table questions add column if not exists project_id uuid "
    "references projects (project_id)",
    "create index if not exists ix_questions_project_id on questions "
    "(project_id)",
    "alter table questions add column if not exists asker_session_id text "
    "not null default ''",
    "alter table sessions add column if not exists client text "
    "not null default ''",
    "alter table sessions add column if not exists model text "
    "not null default ''",
)


def apply_migrations(engine: Engine) -> None:
    with engine.begin() as connection:
        for statement in MIGRATIONS:
            connection.execute(text(statement))
