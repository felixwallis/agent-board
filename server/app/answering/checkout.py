import base64
import os
import subprocess
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from app.core.types import BoardException, Checkout, PersonHistory

GITHUB_PREFIX = "github.com/"


def choose_branch(history: PersonHistory, repo: str) -> str:
    for agent in history.agents:
        if agent.repo == repo and agent.branch:
            return agent.branch
    return ""


@contextmanager
def checkout_repository(
    repo: str, branch: str, github_token: str, clone_depth: int, log_lines: int
) -> Generator[Checkout]:
    with tempfile.TemporaryDirectory(prefix="agent-board-") as directory:
        workdir = Path(directory) / "repo"
        if not repo.startswith(GITHUB_PREFIX):
            workdir.mkdir()
            yield Checkout(
                repo=repo,
                branch=branch,
                directory=workdir,
                branch_state="unavailable",
                git_log="",
            )
            return
        auth = github_auth_option(token=github_token)
        url = f"https://{repo}.git"
        branch_found = bool(branch) and remote_has_branch(
            url=url, branch=branch, auth=auth
        )
        clone(
            url=url,
            branch=branch if branch_found else "",
            workdir=workdir,
            auth=auth,
            depth=clone_depth,
        )
        yield Checkout(
            repo=repo,
            branch=branch if branch_found else "(default branch)",
            directory=workdir,
            branch_state="found"
            if branch_found
            else "unpushed"
            if branch
            else "unknown",
            git_log=run_git(
                arguments=["log", "--oneline", f"-{log_lines}"],
                cwd=workdir,
                action="log",
            ),
        )


def github_auth_option(token: str) -> str:
    credentials = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    return f"http.extraHeader=Authorization: Basic {credentials}"


def remote_has_branch(url: str, branch: str, auth: str) -> bool:
    output = run_git(
        arguments=["-c", auth, "ls-remote", "--heads", url, branch],
        cwd=Path.cwd(),
        action=f"ls-remote {url}",
    )
    return bool(output.strip())


def clone(url: str, branch: str, workdir: Path, auth: str, depth: int) -> None:
    branch_arguments = ["--branch", branch] if branch else []
    run_git(
        arguments=[
            "-c",
            auth,
            "clone",
            "--quiet",
            "--single-branch",
            "--depth",
            str(depth),
            *branch_arguments,
            url,
            str(workdir),
        ],
        cwd=workdir.parent,
        action=f"clone {url}",
    )


def run_git(arguments: list[str], cwd: Path, action: str) -> str:
    try:
        completed = subprocess.run(
            ["git", *arguments],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=True,
            timeout=300,
            env={"GIT_TERMINAL_PROMPT": "0", "PATH": os.environ["PATH"]},
        )
    except subprocess.CalledProcessError as error:
        raise BoardException(
            message=f"git {action} failed: {error.stderr.strip()}"
        ) from error
    except subprocess.TimeoutExpired as error:
        raise BoardException(message=f"git {action} timed out") from error
    return completed.stdout
