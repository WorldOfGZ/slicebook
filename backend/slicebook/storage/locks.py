"""One change at a time on a project or an upload. The application is a single process."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock
from weakref import WeakValueDictionary

# For what touches the list of projects.
LIBRARY = uuid.UUID(int=0)
# For what decides who runs the instance.
ACCOUNTS = uuid.UUID(int=2)
# For the articles that projects share. It may be taken with a project held, and never before one.
ARTICLES = uuid.UUID(int=3)
# For the pieces that are written to the disk of the database, each one after a look at its room.
PIECES = uuid.UUID(int=4)

_guard = Lock()
_locks: WeakValueDictionary[uuid.UUID, Lock] = WeakValueDictionary()


@contextmanager
def held(key: uuid.UUID) -> Iterator[None]:
    """Wait for one's turn on ``key``."""
    with _guard:
        lock = _locks.setdefault(key, Lock())
    with lock:
        yield
