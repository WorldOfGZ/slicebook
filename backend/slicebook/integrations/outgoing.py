"""The only way out: requests to the addresses that an administrator gave to an integration.

The one exception is GitHub, for the new versions of Slicebook, if an administrator wants it
(services/updates.py). The application asks nothing to anyone otherwise (docs/adr/0011).
"""

import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from http import HTTPStatus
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

    def __init__(
        self,
        base: str,
        login: tuple[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._base = base
        self._login = login
        self._headers = {
            "User-Agent": "Slicebook",
            "Accept": "application/json",
            **(headers or {}),
        }

    def get(self, path: str, query: dict[str, str] | None = None) -> Any:
        """Read something."""
        return self._ask("GET", path, params=query)

    def text(self, path: str, query: dict[str, str] | None = None) -> str:
        """Read a text."""
        return self._read("GET", path, params=query).decode(errors="replace")

    def put(self, path: str, body: dict[str, Any]) -> Any:
        """Change something."""
        return self._ask("PUT", path, json=body)

    def digest(self, path: str, size: int) -> str:
        """The SHA-256 of a file of a known size, without keeping it."""
        found = hashlib.sha256()
        left = size
        with self._answer("GET", path) as answer:
            for piece in answer.iter_bytes():
                left -= len(piece)
                if left < 0:
                    break
                found.update(piece)
        if left:
            raise IntegrationError(Problem.UNEXPECTED)
        return found.hexdigest()

    def _ask(self, method: str, path: str, **more: Any) -> Any:
        try:
            return json.loads(self._read(method, path, **more))
        except ValueError as exc:
            raise IntegrationError(Problem.UNEXPECTED, done=None) from exc

    def _read(self, method: str, path: str, **more: Any) -> bytes:
        content = b""
        with self._answer(method, path, **more) as answer:
            for piece in answer.iter_bytes():
                content += piece
                if len(content) > _LARGEST:
                    raise IntegrationError(Problem.UNEXPECTED, done=None)
        return content

    @contextmanager
    def _answer(self, method: str, path: str, **more: Any) -> Iterator[httpx2.Response]:
        # Neither a proxy of the environment, nor another address that the answer would give.
        client = httpx2.Client(
            timeout=_TIMEOUT, auth=self._login, trust_env=False, follow_redirects=False
        )
        try:
            with (
                client,
                client.stream(
                    method, f"{self._base}{path}", headers=self._headers, **more
                ) as answer,
            ):
                _check(answer.status_code)
                yield answer
        except (httpx2.ConnectError, httpx2.ConnectTimeout, httpx2.InvalidURL) as exc:
            raise IntegrationError(Problem.UNREACHABLE) from exc
        except httpx2.HTTPError as exc:
            # Cut on the way: what was asked may be done.
            raise IntegrationError(Problem.UNREACHABLE, done=None) from exc


def _check(status: int) -> None:
    if status in {HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN}:
        raise IntegrationError(Problem.REFUSED)
    if status == HTTPStatus.SERVICE_UNAVAILABLE:
        raise IntegrationError(Problem.NOT_READY, done=None)
    if status >= HTTPStatus.INTERNAL_SERVER_ERROR:
        raise IntegrationError(Problem.UNEXPECTED, done=None)
    if status >= HTTPStatus.MULTIPLE_CHOICES:
        raise IntegrationError(Problem.UNEXPECTED)
