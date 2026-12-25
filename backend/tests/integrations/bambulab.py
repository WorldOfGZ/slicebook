"""A pretend printer, which answers like an A1 mini does: what it reports, and its files."""

import json
import socket
import ssl
import struct
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path
from socketserver import BaseRequestHandler, ThreadingTCPServer
from threading import Lock, Thread
from typing import Any

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from slicebook.integrations.bambulab import link

SERIAL, CODE = "0309AB000000001", "12345678"
_READY = {
    "command": "push_status",
    "gcode_state": "IDLE",
    "gcode_file": "",
    "subtask_name": "",
    "task_id": "0",
    "mc_percent": 0,
    "mc_remaining_time": 0,
    "layer_num": 0,
    "total_layer_num": 0,
    "s_obj": [],
    "ams": {"ams": [], "tray_now": "254"},
    "vt_tray": {"id": "254", "tray_type": "PLA", "tray_color": "FF9016FF"},
}


class FakeBambu:
    """What it is doing, and the files it holds."""

    def __init__(self) -> None:
        self.report: dict[str, Any] = dict(_READY)
        self.code = CODE
        # What it answers to someone who comes, and to who asks what it reports: 0 is a yes.
        self.welcome = self.subscribed = 0
        # In place of its first answer. It then hangs up.
        self.greeting: bytes | None = None
        # It never says its state, it has no file to give, or it hangs up before it gives one.
        self.silent = self.busy = self.rude = False
        self.files: dict[str, bytes] = {}
        # The lines of its folder of notes.
        self.listing: list[str] = []
        # The access codes that it was given.
        self.codes: list[str] = []
        # What was sent to it: the subject and the message.
        self.asked: list[tuple[str, dict[str, Any]]] = []
        # The commands about files.
        self.wanted: list[str] = []
        self.guests: list[ssl.SSLSocket] = []
        self.lock = Lock()

    def say(self, **changed: Any) -> None:
        """Something changes: only that is told."""
        self.report |= changed
        self.tell({"print": {"command": "push_status", "msg": 1, **changed}})

    def tell(self, message: object) -> None:
        """Say anything."""
        with self.lock:
            for guest in self.guests:
                guest.sendall(published(json.dumps(message).encode()))

    def hang_up(self) -> None:
        """The network falls."""
        with self.lock:
            for guest in self.guests:
                guest.shutdown(socket.SHUT_RDWR)
            self.guests.clear()

    def gone(self) -> bool:
        """Whether everyone left, after a moment."""
        for _ in range(100):
            if not self.guests:
                return True
            time.sleep(0.02)
        return False

    def start(self, name: str = "Cube", number: str = "1617", **more: Any) -> None:
        """Someone starts a print from Bambu Studio, or from the screen when it has no number."""
        about = {"subtask_name": name, "gcode_file": f"{name.removesuffix('.3mf')}.3mf"}
        self.say(gcode_state="PREPARE", task_id=number, **about, mc_percent=0, layer_num=0)
        going = {"mc_remaining_time": 10, "total_layer_num": 40, "s_obj": [], **more}
        self.say(gcode_state="RUNNING", **going)

    def hold(self, name: str, content: bytes, plate: int = 1, folder: str = "cache") -> None:
        """Keep the file of a print, and the note that says where it is."""
        self.files[f"/{folder}/{name}.3mf"] = content
        self.note(name, {"file path": f"/sdcard/{folder}/{name}.3mf"}, plate)

    def note(self, name: str, said: object, plate: int = 1, when: str = "") -> None:
        """Write a note about a print."""
        note = json.dumps(said).encode()
        self.files[f"/cache/{plate}_{name}.bbl"] = note
        when = when or datetime.now(UTC).strftime("%b %d %H:%M")
        self.listing.append(f"-rw-rw-rw-   1 root  root {len(note):9} {when} {plate}_{name}.bbl")


def published(content: bytes) -> bytes:
    """A message, under the subject of its reports."""
    subject = f"device/{SERIAL}/report".encode()
    return link.packet(0x30, struct.pack("!H", len(subject)) + subject + content)


def _named(name: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])


@cache
def certificates(serial: str = SERIAL) -> tuple[bytes, bytes]:
    """An authority, and what a printer that it knows shows: its certificate and its key."""
    owner, key = (ec.generate_private_key(ec.SECP256R1()) for _ in range(2))
    now = datetime.now(UTC)
    signed = [
        x509.CertificateBuilder()
        .subject_name(_named(name))
        .issuer_name(_named("Pretend authority"))
        .public_key(of.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=of is owner, path_length=None), critical=True)
        .sign(owner, hashes.SHA256())
        .public_bytes(serialization.Encoding.PEM)
        for name, of in (("Pretend authority", owner), (serial, key))
    ]
    private = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    return signed[0], signed[1] + private


def _exactly(line: ssl.SSLSocket, size: int) -> bytes:
    found = b""
    while len(found) < size:
        piece = line.recv(size - len(found))
        if not piece:
            raise EOFError
        found += piece
    return found


def _packet(line: ssl.SSLSocket) -> tuple[int, bytes]:
    kind, size, shift = _exactly(line, 1)[0], 0, 0
    while True:
        digit = _exactly(line, 1)[0]
        size |= (digit & 0x7F) << shift
        shift += 7
        if not digit & 0x80:
            return kind, _exactly(line, size)


def _texts(body: bytes, count: int) -> list[str]:
    found = []
    for _ in range(count):
        size = struct.unpack("!H", body[:2])[0]
        found.append(body[2 : 2 + size].decode())
        body = body[2 + size :]
    return found


def _report(fake: FakeBambu, line: ssl.SSLSocket) -> None:
    """What happens on the port of its reports."""
    while True:
        kind, body = _packet(line)
        with fake.lock:
            if fake.greeting is not None:
                line.sendall(fake.greeting)
                return
            if kind == 0x10:
                _name, user, code = _texts(body[10:], 3)
                fake.codes.append(code)
                known = (user, code) == ("bblp", fake.code)
                line.sendall(link.packet(0x20, bytes([0, fake.welcome if known else 5])))
            elif kind == 0x82:
                line.sendall(link.packet(0x90, body[:2] + bytes([fake.subscribed])))
                fake.guests.append(line)
            elif kind == 0x30:
                (subject,) = _texts(body, 1)
                fake.asked.append((subject, json.loads(body[2 + len(subject) :])))
                if not fake.silent:
                    # Other things are told as well.
                    line.sendall(published(b'{"info": {"command": "get_version"}}'))
                    line.sendall(published(json.dumps({"print": fake.report}).encode()))
            elif kind == 0xC0:
                line.sendall(link.packet(0xD0))
            else:
                return


def _serve(fake: FakeBambu, line: ssl.SSLSocket, context: ssl.SSLContext) -> None:
    """What happens on the port of its files."""
    said = line.makefile("r", encoding="utf-8")
    data = socket.create_server(("127.0.0.1", 0))

    def answer(text: str) -> None:
        line.sendall(f"{text}\r\n".encode())

    def give(content: bytes) -> None:
        answer("150 Here it is")
        plain = data.accept()[0]
        if fake.rude:
            plain.close()
            raise EOFError
        with context.wrap_socket(plain, server_side=True) as secured:
            # As the printer wants it.
            assert secured.session_reused
            secured.sendall(content)
            secured.unwrap()
        answer("226 Done")

    with said, data:
        answer("220 Welcome")
        for text in said:
            command, _, about = text.strip().partition(" ")
            fake.wanted.append(text.strip())
            if command == "PASS":
                answer("230 Come in" if about == fake.code else "530 Go away")
            elif command == "PASV":
                high, low = divmod(data.getsockname()[1], 256)
                answer(f"227 Entering (127,0,0,1,{high},{low})")
            elif command == "LIST":
                give("".join(f"{one}\r\n" for one in fake.listing).encode())
            elif command == "RETR":
                if fake.busy or about not in fake.files:
                    answer("550 No such file")
                else:
                    give(fake.files[about])
            else:
                answer("331 And the code?" if command == "USER" else "200 Well")


@contextmanager
def fake_bambu(
    patch: pytest.MonkeyPatch, folder: Path, serial: str = SERIAL
) -> Iterator[FakeBambu]:
    """Run one on this machine, with a certificate that the application trusts."""
    fake = FakeBambu()
    authority, own = certificates(serial)
    (folder / "authority.pem").write_bytes(authority)
    (folder / "own.pem").write_bytes(own)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.maximum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(folder / "own.pem")
    patch.setattr(link, "AUTHORITIES", folder / "authority.pem")

    def server(handle: Callable[[ssl.SSLSocket], None]) -> ThreadingTCPServer:
        class Handler(BaseRequestHandler):
            def handle(self) -> None:
                try:
                    with context.wrap_socket(self.request, server_side=True) as line:
                        handle(line)
                except OSError, EOFError:
                    # They left.
                    pass
                finally:
                    with fake.lock:
                        fake.guests = [one for one in fake.guests if one.fileno() >= 0]

        return ThreadingTCPServer(("127.0.0.1", 0), Handler)

    servers = [
        server(lambda line: _report(fake, line)),
        server(lambda line: _serve(fake, line, context)),
    ]
    for name, one in zip(("REPORTS_PORT", "FILES_PORT"), servers, strict=True):
        patch.setattr(link, name, one.server_address[1])
    threads = [Thread(target=one.serve_forever, args=(0.05,)) for one in servers]
    for thread in threads:
        thread.start()
    try:
        yield fake
    finally:
        for one in servers:
            one.shutdown()
        fake.hang_up()
        for one, thread in zip(servers, threads, strict=True):
            one.server_close()
            thread.join()
