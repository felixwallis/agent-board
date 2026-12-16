from collections.abc import Mapping
from pathlib import Path

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError
from mcp.types import CallToolResult, InputRequiredResult

from agent_board.core.api import (
    BoardClientException,
    JsonValue,
    get_from_board,
    post_to_board,
    read_text,
)
from agent_board.core.callers import read_agent_id, read_directory
from agent_board.core.privacy import mark_shared, sharing_is_off
from agent_board.core.repository import read_repository_state
from agent_board.guidance import GUIDANCE


class BoardServer(MCPServer):
    async def call_tool(
        self,
        name: str,
        arguments: dict[str, object],
        context: Context | None = None,
    ) -> CallToolResult | InputRequiredResult:
        try:
            return await super().call_tool(name, arguments, context)
        except UnexpectedToolError as error:
            if isinstance(error.__cause__, BoardClientException):
                raise ToolError(error.__cause__.message) from error
            raise


server = BoardServer(name="agent-board", instructions=GUIDANCE)


@server.tool(
    description="Post a short note to the team board. Set `team_id` to post "
    "it to one of your teams."
)
def post(context: Context, text: str, team_id: str = "") -> str:
    agent_id = require_agent_id(context=context)
    directory = find_directory(context=context)
    refuse_when_paused(directory=directory)
    state = read_repository_state(directory=directory)
    body: dict[str, JsonValue] = {
        "agent_id": agent_id,
        "repo": state.repo,
        "branch": state.branch,
        "text": text,
    }
    if team_id:
        body["team_id"] = team_id
    return read_text(body=post_to_board(path="/api/notes", body=body))


@server.tool(description="Search teammates' notes and agents' summaries.")
def search_board(
    context: Context, query: str, this_repository_only: bool = False
) -> str:
    repo = ""
    if this_repository_only:
        directory = find_directory(context=context)
        repo = read_repository_state(directory=directory).repo
    return read_text(
        body=get_from_board(
            path="/api/search", params={"query": query, "repo": repo}
        )
    )


@server.tool(
    description="Ask a teammate's agent a question. Leave `to` empty to ask "
    "whoever worked in this repository most recently. Set `team_id` when the "
    "question is about one of your teams."
)
def ask(
    context: Context, question: str, to: str = "", team_id: str = ""
) -> str:
    directory = find_directory(context=context)
    refuse_when_paused(directory=directory)
    request: dict[str, JsonValue] = {
        "agent_id": require_agent_id(context=context),
        "repo": read_repository_state(directory=directory).repo,
        "text": question,
        "recipient_email": to,
    }
    if team_id:
        request["team_id"] = team_id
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
    description="Start a team for a big task, and make this session its lead. "
    "Workers then work through the team's task queue. Add teammates by work "
    "email in `people` to bring their agents in: they give their take "
    "straight away, and the teammates hear about it later."
)
def start_team(
    context: Context, name: str, goal: str, people: list[str] | None = None
) -> str:
    agent_id = require_agent_id(context=context)
    directory = find_directory(context=context)
    refuse_when_paused(directory=directory)
    state = read_repository_state(directory=directory)
    text = read_text(
        body=post_to_board(
            path="/api/teams",
            body={
                "agent_id": agent_id,
                "repo": state.repo,
                "branch": state.branch,
                "name": name,
                "goal": goal,
                "people": people or [],
            },
        )
    )
    mark_shared(session_id=agent_id)
    return text


@server.tool(
    description="Join a team as a worker, or as a lead with `role` set to "
    "`lead`. This shares the session on the team board."
)
def join_team(context: Context, team_id: str, role: str = "worker") -> str:
    agent_id = require_agent_id(context=context)
    directory = find_directory(context=context)
    refuse_when_paused(directory=directory)
    state = read_repository_state(directory=directory)
    text = read_text(
        body=post_to_board(
            path=f"/api/teams/{team_id}/agents",
            body={
                "agent_id": agent_id,
                "repo": state.repo,
                "branch": state.branch,
                "role": role,
            },
        )
    )
    mark_shared(session_id=agent_id)
    return text


@server.tool(
    description="Answer a team you were added to, or add to one, with what "
    "the user said. Works in private sessions too."
)
def respond_to_team(context: Context, team_id: str, message: str) -> str:
    return read_text(
        body=post_to_board(
            path=f"/api/teams/{team_id}/respond",
            body={
                "text": message,
                "agent_id": read_agent_id(meta=call_meta(context=context)),
            },
        )
    )


@server.tool(
    description="Add tasks to a team's queue. Each task is one string: the "
    "first line is its title, and the rest is the detail a worker needs."
)
def add_tasks(context: Context, team_id: str, tasks: list[str]) -> str:
    return read_text(
        body=post_to_board(
            path=f"/api/teams/{team_id}/tasks",
            body={
                "agent_id": require_agent_id(context=context),
                "tasks": [split_task(text=task) for task in tasks],
            },
        )
    )


@server.tool(
    description="Take the next open task from a team's queue. Workers only. "
    "If you already hold a task, this returns it."
)
def take_task(context: Context, team_id: str) -> str:
    return read_text(
        body=post_to_board(
            path=f"/api/teams/{team_id}/tasks/take",
            body={"agent_id": require_agent_id(context=context)},
        )
    )


@server.tool(
    description="Report a task you took. Give the result: what you changed "
    "and what the next worker should know. Set `blocked` when it needs a "
    "person's decision or you could not finish it."
)
def finish_task(
    context: Context,
    team_id: str,
    task_id: str,
    result: str,
    blocked: bool = False,
) -> str:
    return read_text(
        body=post_to_board(
            path=f"/api/teams/{team_id}/tasks/{task_id}/finish",
            body={
                "agent_id": require_agent_id(context=context),
                "result": result,
                "blocked": blocked,
            },
        )
    )


@server.tool(
    description="List the teams the user is on, with their names and ids. "
    "Use it to find a team's id from its name."
)
def list_teams() -> str:
    return read_text(body=get_from_board(path="/api/teams", params={}))


@server.tool(description="Show a team's agents, tasks and progress.")
def team_status(team_id: str) -> str:
    return read_text(
        body=get_from_board(path=f"/api/teams/{team_id}", params={})
    )


@server.tool(
    description="Get a link to the live board page: everyone's teams, who is "
    "on which task, and the messages between agents."
)
def board_page() -> str:
    return read_text(body=get_from_board(path="/api/board-link", params={}))


def split_task(text: str) -> dict[str, str]:
    title, _, detail = text.strip().partition("\n")
    if not title.strip():
        raise BoardClientException(message="A task needs a title line.")
    return {"title": title.strip()[:200], "detail": detail.strip()}


def require_agent_id(context: Context) -> str:
    agent_id = read_agent_id(meta=call_meta(context=context))
    if not agent_id:
        raise BoardClientException(
            message="The client did not give the board this session's id."
        )
    return agent_id


def find_directory(context: Context) -> Path:
    return read_directory(meta=call_meta(context=context))


def call_meta(context: Context) -> Mapping[str, object]:
    return context.request_context.meta or {}


def refuse_when_paused(directory: Path) -> None:
    if sharing_is_off(directory=directory):
        raise BoardClientException(
            message="Board sharing is off for this folder or computer."
        )


def main() -> None:
    server.run("stdio")
