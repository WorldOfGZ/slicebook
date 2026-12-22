"""Little memory and little time for the processes that open files from anywhere."""

import sys

_MEMORY = 1024 * 1024 * 1024
_SECONDS = 60


def apply(seconds: int = _SECONDS) -> None:
    """Where the system allows it: not on Windows, used for development only."""
    if sys.platform != "win32":
        import resource  # noqa: PLC0415 - does not exist everywhere

        resource.setrlimit(resource.RLIMIT_AS, (_MEMORY, _MEMORY))
        resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds))
