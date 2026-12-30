"""The two ways to read a printer of Bambu Lab on its network: what it reports, and its files.

They are not in HTTP, so ``Outgoing`` does not know them. The same rules hold: only the address that
an administrator gave, limits of time and size, and nothing that moves the printer. This file can
send it one message, always the same, which asks for its whole state (docs/adr/0042).
"""

import ftplib
import json
import re
import secrets
import socket
import ssl
import struct
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Final

from slicebook.core import untrusted
from slicebook.integrations.contract import IntegrationError, Problem
from slicebook.integrations.patience import Patience

REPORTS_PORT, FILES_PORT = 8883, 990
# Those that sign the certificates of the printers, as Bambu Studio has them.
AUTHORITIES = Path(__file__).with_name("authorities.pem")
_USER = "bblp"
_EVERYTHING: Final = json.dumps({"pushing": {"sequence_id": "0", "command": "pushall"}})
_SERIAL = re.compile(r"[0-9A-Za-z]{8,32}")

# In seconds.
_CONNECT, _ANSWER = 4, 8
# For everything that is said at once, and for all that is read of the files of a print.
_EXCHANGE, _VISIT = 20, 60
# The printer hangs up when it hears nothing for longer than that. It is looked at far more often.
_SILENCE = 300
# In bytes.
_LARGEST_REPORT = _LONGEST_LISTING = 1024 * 1024
# Of the reports of one look. A minute of the largest printers is far below.
_LARGEST_LOOK, _MOST_REPORTS = 16 * 1024 * 1024, 10_000
# Of an answer about files, and of each of its lines. A printer says "226 Transfer complete".
_LONGEST_ANSWER, _LONGEST_LINE = 8000, 1000

_CONNECT_AS, _CONNECTED = 0x10, 0x20
_PUBLISH, _PUBLISHED = 0x30, 0x30
_SUBSCRIBE, _SUBSCRIBED = 0x82, 0x90
_PING, _PONG = 0xC0, 0xD0
_GOODBYE = 0xE0
_WRONG_LOGIN = {4, 5}

type Report = dict[str, Any]


@contextmanager
def _understood() -> Iterator[None]:
    """Failures, in words that people can do something about."""
    try:
        yield
    except ssl.SSLCertVerificationError as exc:
        # Not a printer of Bambu Lab: it does not get the access code.
        raise IntegrationError(Problem.UNEXPECTED) from exc
    except ftplib.error_perm as exc:
        refused = str(exc).startswith("530")
        raise IntegrationError(Problem.REFUSED if refused else Problem.UNEXPECTED) from exc
    except (ftplib.Error, struct.error, ValueError) as exc:
        raise IntegrationError(Problem.UNEXPECTED) from exc
    except (OSError, EOFError) as exc:
        raise IntegrationError(Problem.UNREACHABLE) from exc


def _trusting() -> ssl.SSLContext:
    """Its certificate holds a serial number, where others hold an address."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    # Python has it by default, unless it was built otherwise. The printers know it.
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = False
    context.load_verify_locations(AUTHORITIES)
    return context


def _connect(context: ssl.SSLContext, host: str, port: int) -> ssl.SSLSocket:
    plain = socket.create_connection((host, port), timeout=_CONNECT)
    try:
        secured = context.wrap_socket(plain)
    except BaseException:
        plain.close()
        raise
    secured.settimeout(_ANSWER)
    return secured


def _serial_of(secured: ssl.SSLSocket) -> str:
    subject: Any = (secured.getpeercert() or {}).get("subject", ())
    names = [value for ((key, value),) in subject if key == "commonName"]
    if len(names) != 1 or not _SERIAL.fullmatch(names[0]):
        raise IntegrationError(Problem.UNEXPECTED)
    return names[0]


def _text(value: str) -> bytes:
    raw = value.encode()
    return struct.pack("!H", len(raw)) + raw


def packet(kind: int, body: bytes = b"") -> bytes:
    """A message of MQTT 3.1.1."""
    size, length = len(body), b""
    while True:
        size, digit = size >> 7, size & 0x7F
        length += bytes([digit | (0x80 if size else 0)])
        if not size:
            return bytes([kind]) + length + body


class Reports:
    """What a printer reports, for as long as the connection is open.

    By itself, it only says what changes. The whole state is asked once, when it opens.
    """

    def __init__(self, host: str, code: str, known: Callable[[str], bool]) -> None:
        self.opened = time.monotonic()
        with _understood():
            self._line = _connect(_trusting(), host, REPORTS_PORT)
        try:
            with _understood(), self._limited():
                self.serial = _serial_of(self._line)
                if not known(self.serial):
                    # Bambu Lab made it, but it is not the one that the code was typed for.
                    raise IntegrationError(Problem.ANOTHER)
                self._introduce(code)
        except BaseException:
            self.close()
            raise

    def _limited(self) -> Patience:
        limit = Patience(_EXCHANGE)
        limit.watch(self._line)
        return limit

    def _introduce(self, code: str) -> None:
        # With a name and a password, and nothing kept for later. Two programs of the same name
        # would push each other out.
        name = f"slicebook-{secrets.token_hex(4)}"
        hello = _text("MQTT") + bytes([4, 0b1100_0010]) + struct.pack("!H", _SILENCE)
        self._line.sendall(packet(_CONNECT_AS, hello + _text(name) + _text(_USER) + _text(code)))
        answer = self._until(_CONNECTED)
        if answer[1]:
            wrong = answer[1] in _WRONG_LOGIN
            raise IntegrationError(Problem.REFUSED if wrong else Problem.NOT_READY)
        topic = f"device/{self.serial}"
        self._line.sendall(packet(_SUBSCRIBE, b"\0\1" + _text(f"{topic}/report") + b"\0"))
        if self._until(_SUBSCRIBED)[2:] != b"\0":
            raise IntegrationError(Problem.REFUSED)
        self._line.sendall(packet(_PUBLISH, _text(f"{topic}/request") + _EVERYTHING.encode()))

    def close(self) -> None:
        """Hang up."""
        try:
            self._line.sendall(packet(_GOODBYE))
        except OSError:
            # It did it first.
            pass
        finally:
            self._line.close()

    def whole(self) -> list[Report]:
        """The first answer: everything, with what changed until then."""
        with _understood(), self._limited():
            found = []
            until = time.monotonic() + _ANSWER
            while time.monotonic() < until:
                kind, body = self._receive()
                found += self._said(kind, body)
                if found and "gcode_state" in found[-1] and "subtask_name" in found[-1]:
                    return found
        raise IntegrationError(Problem.NOT_READY)

    def lately(self) -> list[Report]:
        """What changed since the last time. It waited in the connection, in its order."""
        with _understood(), self._limited():
            self._line.sendall(packet(_PING))
            found, size = [], 0
            while size <= _LARGEST_LOOK and len(found) <= _MOST_REPORTS:
                kind, body = self._receive()
                if kind & 0xF0 == _PONG:
                    return found
                size += len(body)
                found += self._said(kind, body)
        # It only talks to fill the memory.
        raise IntegrationError(Problem.UNEXPECTED)

    def _said(self, kind: int, body: bytes) -> list[Report]:
        if kind & 0xF0 != _PUBLISHED:
            return []
        said = untrusted.loads(body[2 + struct.unpack("!H", body[:2])[0] :])
        report = said.get("print") if isinstance(said, dict) else None
        if not isinstance(report, dict) or report.get("command") != "push_status":
            return []
        return [report]

    def _until(self, wanted: int) -> bytes:
        kind, body = self._receive()
        if kind & 0xF0 != wanted or len(body) < 2:  # noqa: PLR2004 - both answers have two
            raise IntegrationError(Problem.UNEXPECTED)
        return body

    def _receive(self) -> tuple[int, bytes]:
        kind = self._exactly(1)[0]
        size = shift = 0
        while True:
            digit = self._exactly(1)[0]
            size |= (digit & 0x7F) << shift
            shift += 7
            if not digit & 0x80:
                break
            if shift > 21:  # noqa: PLR2004 - four digits at most
                raise IntegrationError(Problem.UNEXPECTED)
        if size > _LARGEST_REPORT:
            raise IntegrationError(Problem.UNEXPECTED)
        return kind, self._exactly(size)

    def _exactly(self, size: int) -> bytes:
        found = bytearray()
        while len(found) < size:
            piece = self._line.recv(size - len(found))
            if not piece:
                raise EOFError
            found += piece
        return bytes(found)


class _Implicit(ftplib.FTP_TLS):
    """Encrypted from the first byte, with the same session for the files: the printer wants it."""

    # The library goes back and forth in an answer: a line as long as it allows takes a while.
    maxline = _LONGEST_LINE

    def open(self, host: str, limit: Patience) -> str:
        self._limit, self._told = limit, 0
        self.sock = _connect(self.context, host, FILES_PORT)
        limit.watch(self.sock)
        self.host, self.af, self.timeout = host, self.sock.family, _ANSWER
        self.file = self.sock.makefile("r", encoding=self.encoding, errors="replace")
        self.welcome = self.getresp()
        self._serial = _serial_of(self.sock)
        return self._serial

    def getline(self) -> str:
        line = super().getline()
        self._told += len(line)
        if self._told > _LONGEST_ANSWER:
            raise ValueError("an answer that does not end")
        return line

    def getmultiline(self) -> str:
        self._told = 0
        return super().getmultiline()

    def ntransfercmd(
        self, cmd: str, rest: int | str | None = None
    ) -> tuple[ssl.SSLSocket, int | None]:
        plain, size = ftplib.FTP.ntransfercmd(self, cmd, rest)  # noqa: S321 - encrypted below
        try:
            session = self.sock.session if isinstance(self.sock, ssl.SSLSocket) else None
            line = self.context.wrap_socket(plain, session=session)
        except BaseException:
            plain.close()
            raise
        self._limit.watch(line)
        try:
            if _serial_of(line) != self._serial:
                # Someone else, who has the certificate of another printer, gives the file.
                raise IntegrationError(Problem.UNEXPECTED)
        except BaseException:
            line.close()
            raise
        return line, size


class Files:
    """The files that a printer holds. Only read."""

    def __init__(self, host: str, code: str, serial: str) -> None:
        self._server = _Implicit(context=_trusting(), encoding="utf-8")
        self._limit = Patience(_VISIT)
        try:
            with _understood():
                if self._server.open(host, self._limit) != serial:
                    raise IntegrationError(Problem.UNEXPECTED)
                self._server.login(_USER, code, secure=False)
                self._server.prot_p()
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        """Hang up, also in the middle of a file."""
        self._limit.end()
        self._server.close()

    def listing(self, folder: str) -> list[str]:
        """The lines that describe what is in a folder."""
        found = self._read(f"LIST {folder}", None, _LONGEST_LISTING, _ANSWER)
        return found.decode(errors="replace").splitlines()

    def beginning(
        self,
        path: str,
        enough: Callable[[bytes], bool] | None = None,
        *,
        longest: int,
        seconds: float,
    ) -> bytes:
        """The start of a file, until there is enough. Nothing can be read after one that is cut."""
        return self._read(f"RETR {path}", enough, longest, seconds)

    def _read(
        self, command: str, enough: Callable[[bytes], bool] | None, longest: int, seconds: float
    ) -> bytes:
        found = bytearray()
        until = time.monotonic() + seconds
        # Asked again each time that there is twice as much.
        ask = 64 * 1024
        with _understood():
            self._server.voidcmd("TYPE I")
            with self._server.ntransfercmd(command)[0] as line:
                while piece := line.recv(64 * 1024):
                    found += piece
                    if len(found) >= longest or time.monotonic() > until:
                        return bytes(found)
                    if enough and len(found) >= ask:
                        if enough(bytes(found)):
                            return bytes(found)
                        ask *= 2
                # Politely: a session that is cut is not taken again for the next file.
                line.unwrap()
            self._server.voidresp()
        return bytes(found)
