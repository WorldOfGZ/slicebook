"""The way out: requests to the addresses that an administrator gave to an integration.

There are two others. Printers of Bambu Lab do not speak HTTP (bambulab/link.py). And GitHub is
asked for the new versions of Slicebook, if an administrator wants it (services/updates.py). Nothing
else is ever asked to anyone (docs/adr/0011).

It only knows how to read: no integration can change anything elsewhere (docs/adr/0028).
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
    """Asks questions to one server."""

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
        """Read something that is in JSON."""
        try:
            return json.loads(self._read(path, query))
        except ValueError as exc:
            raise IntegrationError(Problem.UNEXPECTED) from exc

    def text(self, path: str, query: dict[str, str] | None = None) -> str:
        """Read a text."""
        return self._read(path, query).decode(errors="replace")

    def digest(self, path: str, size: int) -> str:
        """The SHA-256 of a file of a known size, without keeping it."""
        found = hashlib.sha256()
        left = size
        with self._answer(path) as answer:
            for piece in answer.iter_bytes():
                left -= len(piece)
                if left < 0:
                    break
                found.update(piece)
        if left:
            raise IntegrationError(Problem.UNEXPECTED)
        return found.hexdigest()

    def _read(self, path: str, query: dict[str, str] | None) -> bytes:
        content = b""
        with self._answer(path, query) as answer:
            for piece in answer.iter_bytes():
                content += piece
                if len(content) > _LARGEST:
                    raise IntegrationError(Problem.UNEXPECTED)
        return content

    @contextmanager
    def _answer(self, path: str, query: dict[str, str] | None = None) -> Iterator[httpx2.Response]:
        # Neither a proxy of the environment, nor another address that the answer would give.
        client = httpx2.Client(
            timeout=_TIMEOUT, auth=self._login, trust_env=False, follow_redirects=False
        )
        try:
            with (
                client,
                client.stream(
                    "GET", f"{self._base}{path}", headers=self._headers, params=query
                ) as answer,
            ):
                _check(answer.status_code)
                yield answer
        except (httpx2.HTTPError, httpx2.InvalidURL) as exc:
            raise IntegrationError(Problem.UNREACHABLE) from exc


def _check(status: int) -> None:
    if status in {HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN}:
        raise IntegrationError(Problem.REFUSED)
    if status == HTTPStatus.SERVICE_UNAVAILABLE:
        raise IntegrationError(Problem.NOT_READY)
    if status >= HTTPStatus.MULTIPLE_CHOICES:
        raise IntegrationError(Problem.UNEXPECTED)
