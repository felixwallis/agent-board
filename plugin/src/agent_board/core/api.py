import httpx
from agent_board.core.exceptions import BoardClientException
from agent_board.core.identity import fetch_identity_token
from agent_board.core.settings import (
    BOARD_KEY,
    BOARD_URL,
    REQUEST_TIMEOUT_SECONDS,
)
from agent_board.core.updates import installed_version

__all__ = [
    "BoardClientException",
    "JsonValue",
    "create_board_key",
    "get_from_board",
    "post_to_board",
    "read_text",
]

type JsonValue = str | int | bool | list[str] | list[dict[str, str]]


def post_to_board(path: str, body: dict[str, JsonValue]) -> dict[str, object]:
    return request_board(
        method="POST", path=path, body=body, params={}, token=board_token()
    )


def get_from_board(path: str, params: dict[str, str]) -> dict[str, object]:
    return request_board(
        method="GET", path=path, body=None, params=params, token=board_token()
    )


def create_board_key() -> dict[str, object]:
    return request_board(
        method="POST",
        path="/api/keys",
        body=None,
        params={},
        token=fetch_identity_token(),
    )


def request_board(
    method: str,
    path: str,
    body: dict[str, JsonValue] | None,
    params: dict[str, str],
    token: str,
) -> dict[str, object]:
    url = board_url()
    try:
        response = httpx.request(
            method,
            f"{url}{path}",
            json=body,
            params=params,
            headers={
                "Authorization": f"Bearer {token}",
                "X-Agent-Board-Version": installed_version(),
            },
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except httpx.HTTPError as error:
        raise BoardClientException(
            message=f"Could not reach the board at {url}: {error}"
        ) from error
    return read_response(response=response)


def read_text(body: dict[str, object]) -> str:
    text = body.get("text")
    if not isinstance(text, str):
        raise BoardClientException(message="The board returned no text")
    return text


def board_url() -> str:
    if "REPLACE-ME" in BOARD_URL:
        raise BoardClientException(
            message="The agent board URL is not set. Deploy the server, then "
            "run `make set-board-url URL=...` and push the plugin."
        )
    return BOARD_URL


def board_token() -> str:
    return BOARD_KEY or fetch_identity_token()


def read_response(response: httpx.Response) -> dict[str, object]:
    if response.is_success:
        body = response.json()
        if not isinstance(body, dict):
            raise BoardClientException(message="The board returned bad JSON")
        return body
    try:
        message = response.json().get("message") or response.text
    except ValueError:
        message = response.text
    raise BoardClientException(
        message=f"The board refused the request ({response.status_code}): "
        f"{message}"
    )
