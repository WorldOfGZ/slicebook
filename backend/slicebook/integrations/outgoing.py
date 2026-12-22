"""The only way out: requests to the addresses that an administrator gave to an integration.

The application asks nothing to anyone otherwise (docs/adr/0011).
"""

from typing import Annotated, Any, Final

import httpx2
from pydantic import StringConstraints

from slicebook.integrations.contract import IntegrationError, Problem

# Tells an address from another text, for the form of the settings.
IS_ADDRESS: Final = "address"
Address = Annotated[
    str,
    IS_ADDRESS,
    StringConstraints(
        strip_whitespace=True,
        max_length=300,
        pattern=r"^https?://[^\s/?#@]+(/[^\s?#]*[^\s?#/])?/?$",
    ),
]
_TIMEOUT = httpx2.Timeout(8, connect=4)
_LARGEST = 10 * 1024 * 1024


class Outgoing:
    """Talks JSON to one server."""

    def __init__(self, base: str, login: tuple[str, str] | None = None) -> None:
        self._base = base
        self._login = login

    def get(self, path: str, query: dict[str, str] | None = None) -> Any:
        """Read something."""
        return self._ask("GET", path, params=query)

    def put(self, path: str, body: dict[str, Any]) -> Any:
        """Change something."""
        return self._ask("PUT", path, json=body)

    def _ask(self, method: str, path: str, **more: Any) -> Any:
        # Neither a proxy of the environment, nor another address that the answer would give.
        client = httpx2.Client(
            timeout=_TIMEOUT, auth=self._login, trust_env=False, follow_redirects=False
        )
        headers = {"User-Agent": "Slicebook", "Accept": "application/json"}
        try:
            with (
                client,
                client.stream(method, f"{self._base}{path}", headers=headers, **more) as answer,
            ):
                content = b""
                for piece in answer.iter_bytes():
                    content += piece
                    if len(content) > _LARGEST:
                        raise IntegrationError(Problem.UNEXPECTED, done=None)
        except (httpx2.ConnectError, httpx2.ConnectTimeout, httpx2.InvalidURL) as exc:
            raise IntegrationError(Problem.UNREACHABLE) from exc
        except httpx2.HTTPError as exc:
            # Cut on the way: what was asked may be done.
            raise IntegrationError(Problem.UNREACHABLE, done=None) from exc
        if answer.status_code in {401, 403}:
            raise IntegrationError(Problem.REFUSED)
        if answer.is_server_error:
            raise IntegrationError(Problem.UNEXPECTED, done=None)
        if not answer.is_success:
            raise IntegrationError(Problem.UNEXPECTED)
        try:
            return httpx2.Response(200, content=content).json()
        except ValueError as exc:
            raise IntegrationError(Problem.UNEXPECTED, done=None) from exc
