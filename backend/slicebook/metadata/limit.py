"""Little memory, little time and little room for the processes that open files from anywhere."""

import sys

_MEMORY = 1024 * 1024 * 1024
_SECONDS = 60
# What one of them may answer, in bytes. The details of a file go with every page that shows it.
ANSWER = 1024 * 1024
# The largest file that it may leave behind: a picture, or its answer.
_WRITTEN = 32 * 1024 * 1024


def apply(seconds: int = _SECONDS, written: int = _WRITTEN) -> None:
    """Where the system allows it: not on Windows, used for development only."""
    if sys.platform != "win32":
        import resource  # noqa: PLC0415 - does not exist everywhere

        resource.setrlimit(resource.RLIMIT_AS, (_MEMORY, _MEMORY))
        resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
        resource.setrlimit(resource.RLIMIT_FSIZE, (written, written))


def answer(said: str) -> None:
    """Print what was found, unless it is more than anyone will read."""
    if len(content := said.encode()) > ANSWER:
        sys.exit("too much to say")
    sys.stdout.buffer.write(content)
