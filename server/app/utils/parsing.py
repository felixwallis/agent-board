from uuid import UUID

from app.core.types import (
    BoardException,
    FoundConnection,
    FoundContext,
    ScanResult,
    StandInAnswer,
)

STAND_IN_OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "summary": {"type": "string"},
        "needs_human": {"type": "boolean"},
        "reason": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "string"}},
        "agent_id": {"type": "string"},
    },
    "required": [
        "answer",
        "summary",
        "needs_human",
        "reason",
        "sources",
        "agent_id",
    ],
    "additionalProperties": False,
}


def parse_stand_in_answer(output: object) -> StandInAnswer:
    if not isinstance(output, dict):
        raise BoardException(message="The stand-in returned no JSON object")
    answer = output.get("answer")
    summary = output.get("summary")
    needs_human = output.get("needs_human")
    reason = output.get("reason")
    sources = output.get("sources")
    agent_id = output.get("agent_id")
    if not isinstance(answer, str) or not answer.strip():
        raise BoardException(message="The stand-in returned no answer")
    if not isinstance(summary, str) or not summary.strip():
        raise BoardException(message="The stand-in returned no summary")
    if not isinstance(needs_human, bool) or not isinstance(reason, str):
        raise BoardException(message="The stand-in output has bad fields")
    if not isinstance(agent_id, str):
        raise BoardException(message="The stand-in named no session")
    if not isinstance(sources, list) or not all(
        isinstance(source, str) for source in sources
    ):
        raise BoardException(message="The stand-in sources are not strings")
    return StandInAnswer(
        answer=answer.strip(),
        summary=summary.strip(),
        needs_human=needs_human,
        reason=reason.strip(),
        sources=tuple(sources),
        agent_id=agent_id.strip(),
    )


def parse_summary(text: str) -> tuple[str, str]:
    goal_line, separator, summary = text.strip().partition("\n")
    if not separator or not goal_line.lower().startswith("goal:"):
        raise BoardException(
            message="The session summary does not start with a goal line"
        )
    return goal_line[len("goal:") :].strip(), summary.strip()


ORG_SCAN_OUTPUT_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "connections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "candidate": {"type": "integer"},
                    "kind": {"type": "string", "enum": ["related", "conflict"]},
                    "reason": {"type": "string"},
                    "suggestion": {"type": "string"},
                },
                "required": ["candidate", "kind", "reason", "suggestion"],
                "additionalProperties": False,
            },
        },
        "context": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "note": {"type": "integer"},
                    "why": {"type": "string"},
                },
                "required": ["note", "why"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["connections", "context"],
    "additionalProperties": False,
}


def parse_org_scan(
    output: object,
    agent_ids: dict[int, str],
    note_ids: dict[int, UUID],
    limits: tuple[int, int],
) -> ScanResult:
    if not isinstance(output, dict):
        raise BoardException(message="The org scan returned no JSON object")
    connections = output.get("connections")
    context = output.get("context")
    if not isinstance(connections, list) or not isinstance(context, list):
        raise BoardException(message="The org scan output has no lists")
    found = {
        connection.other_agent_id: connection
        for connection in (
            parse_connection(item=item, agent_ids=agent_ids)
            for item in connections[: limits[0]]
        )
    }
    notes = {
        item.note_id: item
        for item in (
            parse_context(item=item, note_ids=note_ids)
            for item in context[: limits[1]]
        )
    }
    return ScanResult(
        connections=tuple(found.values()), context=tuple(notes.values())
    )


def parse_connection(
    item: object, agent_ids: dict[int, str]
) -> FoundConnection:
    if not isinstance(item, dict):
        raise BoardException(message="A connection is not an object")
    candidate = item.get("candidate")
    kind = item.get("kind")
    reason = item.get("reason")
    suggestion = item.get("suggestion")
    if not isinstance(candidate, int) or candidate not in agent_ids:
        raise BoardException(message=f"Unknown candidate {candidate}")
    if kind not in ("related", "conflict"):
        raise BoardException(message=f"Unknown connection kind {kind}")
    if not isinstance(reason, str) or not isinstance(suggestion, str):
        raise BoardException(message="A connection has no reason")
    return FoundConnection(
        other_agent_id=agent_ids[candidate],
        kind="conflict" if kind == "conflict" else "related",
        reason=reason.strip(),
        suggestion=suggestion.strip(),
    )


def parse_context(item: object, note_ids: dict[int, UUID]) -> FoundContext:
    if not isinstance(item, dict):
        raise BoardException(message="A context item is not an object")
    note = item.get("note")
    why = item.get("why")
    if not isinstance(note, int) or note not in note_ids:
        raise BoardException(message=f"Unknown note {note}")
    if not isinstance(why, str):
        raise BoardException(message="A context item has no reason")
    return FoundContext(note_id=note_ids[note], why=why.strip())
