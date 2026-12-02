# ruff: noqa: E501
import json

import anthropic
from app.core.config import (
    CONNECTIONS_MAX_FOUND,
    CONNECTIONS_MAX_TOKENS,
    CONNECTIONS_MODEL,
    ORG_CONTEXT_MAX,
)
from app.core.types import (
    BoardException,
    CandidateWork,
    ScanInput,
    ScanResult,
)
from app.utils.parsing import ORG_SCAN_OUTPUT_SCHEMA, parse_org_scan
from app.utils.retry import retry


class OrgScanModel:
    _BETAS = ["server-side-fallback-2026-07-01"]

    SYSTEM_INSTRUCTION = """You keep a team that uses Claude Code in touch with itself. You get one person's current work, a numbered list of teammates' recent work (possibly in other repositories), and a numbered list of the team's recent notes. You find two things.

1. Connections between this work and a teammate's work. Each has a `kind`:
- `conflict`: they are going in contradictory directions. For example they made incompatible decisions, they are building the same thing twice, or one change undoes or breaks something the other relies on. Report every real conflict: people must always hear about these.
- `related`: one produces something the other consumes (an API, a data format, a config value, a model, a pipeline output), their decisions constrain each other, they solve the same or a closely related problem, or one has already learned something the other needs.
Some candidates are marked "same person": another session the same person is running now, possibly with a different model. Report one only when both sessions work on the same task or their changes would clash, so the person does not do the work twice. Write its `reason` and `suggestion` for that person, for example which session should do what.
Same repository, same language or same broad product area is not enough. People rarely touch the same files, so look for shared meaning, not shared files. Be strict with `related`. Return at most {max_found} connections. A teammate marked "already flagged as related" must only be reported again as a `conflict`.
For each connection give `candidate` (its number), `reason` (one sentence that names both pieces of work and how they connect, written for both people) and `suggestion` (one short sentence on what to do next). Prefer what the agents can settle between them, such as a specific question for the teammate's agent, which answers straight away. Name a decision for the people only when only they can make it.

2. Context: up to {max_context} of the team's notes that this work should know about, because they would change how the person does the task or save them time. Not general background. For each give `note` (its number) and `why` (one sentence on why it matters for this work).

Return empty lists when nothing qualifies. Never include secrets, credentials or personal data."""

    PROMPT = """The current work, by {email} in {repo}:
Goal: {goal}
Summary: {summary}
Their recent notes:
{source_notes}

Teammates' recent work:
{candidates}

The team's recent notes:
{org_notes}"""

    @classmethod
    def render(cls, scan: ScanInput) -> tuple[str, str]:
        candidates = "\n\n".join(
            f"[{number}] {work.session.email} in {work.session.repo}"
            f"{' (same person)' if work.session.email == scan.source.email else ''}"
            f"{' (already flagged as related)' if work.already_related else ''}\n"
            f"Goal: {work.session.goal or '(not summarised yet)'}\n"
            f"Summary: {work.session.summary or '(none)'}\n"
            f"Recent notes: {render_candidate_notes(work=work)}"
            for number, work in enumerate(scan.candidates, start=1)
        )
        org_notes = "\n".join(
            f"[{number}] {note.email} in {note.repo}: {note.text}"
            for number, note in enumerate(scan.org_notes, start=1)
        )
        source_notes = "\n".join(f"- {note.text}" for note in scan.source_notes)
        return cls.SYSTEM_INSTRUCTION.format(
            max_found=CONNECTIONS_MAX_FOUND, max_context=ORG_CONTEXT_MAX
        ), cls.PROMPT.format(
            email=scan.source.email,
            repo=scan.source.repo,
            goal=scan.source.goal or "(not summarised yet; see their notes)",
            summary=scan.source.summary or "(none)",
            source_notes=source_notes or "(none)",
            candidates=candidates or "(none)",
            org_notes=org_notes or "(none)",
        )

    @classmethod
    @retry
    def generate(
        cls, scan: ScanInput, client: anthropic.Anthropic
    ) -> ScanResult:
        system, prompt = cls.render(scan=scan)
        response = client.beta.messages.create(
            model=CONNECTIONS_MODEL,
            max_tokens=CONNECTIONS_MAX_TOKENS,
            betas=cls._BETAS,
            fallbacks="default",
            output_config={
                "effort": "medium",
                "format": {
                    "type": "json_schema",
                    "schema": ORG_SCAN_OUTPUT_SCHEMA,
                },
            },
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        if response.stop_reason == "refusal":
            raise BoardException(message="The org scan request was refused")
        text = "".join(
            block.text for block in response.content if block.type == "text"
        )
        try:
            output = json.loads(text)
        except json.JSONDecodeError as error:
            raise BoardException(
                message="The org scan output is not JSON"
            ) from error
        return parse_org_scan(
            output=output,
            session_ids={
                number: work.session.session_id
                for number, work in enumerate(scan.candidates, start=1)
            },
            note_ids={
                number: note.note_id
                for number, note in enumerate(scan.org_notes, start=1)
            },
            limits=(CONNECTIONS_MAX_FOUND, ORG_CONTEXT_MAX),
        )


def render_candidate_notes(work: CandidateWork) -> str:
    if not work.notes:
        return "(none)"
    return " | ".join(note.text for note in work.notes)
