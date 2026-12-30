"""An end to every exchange, however slowly the other side still answers.

The timeout of a socket starts again with each byte. One byte every few seconds would hold a
thread, and the printers or the pages that wait for it, for days.
"""

import socket
from contextlib import suppress
from threading import Lock, Timer
from types import TracebackType
from typing import Self


class Patience:
    """Hangs up on the lines that it watches when time is over. Whoever reads them sees an end."""

    def __init__(self, seconds: float) -> None:
        self._lock = Lock()
        self._over = False
        self._lines: list[socket.socket] = []
        self._timer = Timer(seconds, self._hang_up)
        self._timer.daemon = True
        self._timer.start()

    def watch(self, line: socket.socket) -> None:
        """Hang up on this one too."""
        with self._lock:
            self._lines.append(line)
            late = self._over
        if late:
            _cut(line)

    def _hang_up(self) -> None:
        with self._lock:
            self._over = True
            lines = list(self._lines)
        for line in lines:
            _cut(line)

    def end(self) -> None:
        """It was done in time."""
        self._timer.cancel()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self.end()


def _cut(line: socket.socket) -> None:
    # Not the one of an encrypted line, which would forget its keys while another thread reads.
    # One that is closed already has nothing to cut.
    with suppress(OSError):
        socket.socket.shutdown(line, socket.SHUT_RDWR)
