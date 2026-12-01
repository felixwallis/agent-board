from pathlib import Path

from mcp.server.mcpserver import MCPServer

from agent_board.core.api import (
    BoardClientException,
    JsonValue,
    get_from_board,
    post_to_board,
    read_text,
)
from agent_board.core.privacy import sharing_is_off
from agent_board.core.repository import RepositoryState, read_repository_state
from agent_board.core.settings import SESSION_ID
from agent_board.guidance import GUIDANCE

server = MCPServer(name="agent-board", instructions=GUIDANCE)


@server.tool(
    description="Post a short note to the team board. Set `project_id` to "
    "post it to one of your projects."
)
def post(text: str, project_id: str = "") -> str:
    refuse_when_paused()
    state = current_repository()
    body: dict[str, JsonValue] = {
        "repo": state.repo,
        "branch": state.branch,
        "text": text,
    }
    if project_id:
        body["project_id"] = project_id
    return read_text(body=post_to_board(path="/api/notes", body=body))


@server.tool(description="Search teammates' notes and session summaries.")
def search_board(query: str, this_repository_only: bool = False) -> str:
    repo = current_repository().repo if this_repository_only else ""
    return read_text(
        body=get_from_board(
            path="/api/search", params={"query": query, "repo": repo}
        )
    )


@server.tool(
    description="Ask a teammate's agent a question. Leave `to` empty to ask "
    "whoever worked in this repository most recently. Set `project_id` when "
    "the question is about one of your projects."
)
def ask(question: str, to: str = "", project_id: str = "") -> str:
    refuse_when_paused()
    request: dict[str, JsonValue] = {
        "repo": current_repository().repo,
        "text": question,
        "recipient_email": to,
        "session_id": SESSION_ID,
    }
    if project_id:
        request["project_id"] = project_id
    body = post_to_board(path="/api/questions", body=request)
    return (
        f"Asked {body.get('recipient_email')} (question "
        f"{body.get('question_id')}). The reply arrives on a later prompt."
    )


@server.tool(description="Reply in a board question's conversation.")
def reply(question_id: str, message: str) -> str:
    return read_text(
        body=post_to_board(
            path=f"/api/questions/{question_id}/reply", body={"text": message}
        )
    )


@server.tool(
    description="Start a project with teammates, given their work emails. "
    "Their agents join straight away and give their take. The teammates hear "
    "about it later and say whether they are happy for it to continue."
)
def start_project(name: str, goal: str, people: list[str]) -> str:
    refuse_when_paused()
    return read_text(
        body=post_to_board(
            path="/api/projects",
            body={
                "repo": current_repository().repo,
                "name": name,
                "goal": goal,
                "people": people,
                "session_id": SESSION_ID,
            },
        )
    )


@server.tool(
    description="Answer a project you were added to, or add to one, with the "
    "user's own words. Works in private sessions too."
)
def join_project(project_id: str, message: str) -> str:
    return read_text(
        body=post_to_board(
            path=f"/api/projects/{project_id}/respond", body={"text": message}
        )
    )


def current_repository() -> RepositoryState:
    return read_repository_state(directory=Path.cwd())


def refuse_when_paused() -> None:
    if sharing_is_off(directory=Path.cwd()):
        raise BoardClientException(
            message="Board sharing is off for this folder or computer."
        )


def main() -> None:
    server.run("stdio")
