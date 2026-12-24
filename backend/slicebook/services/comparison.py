"""What changes between the settings of two versions, read when someone asks and never kept."""

import uuid
from threading import BoundedSemaphore

from slicebook.metadata.compare import EXTENSIONS
from slicebook.metadata.details import Comparison
from slicebook.models import Project
from slicebook.services import files, isolated
from slicebook.storage import names

_SECONDS = 30
# Each one is a process: a home server has other things to do.
_places = BoundedSemaphore(2)


def settings(project: Project, file_id: uuid.UUID, number: int, since: int) -> Comparison:
    """Compare a version with another one of the same file."""
    asked: list[str] = []
    for one in (number, since):
        path, name = files.content(project, file_id, one)
        extension = names.split(name)[1].lower()
        if extension not in EXTENSIONS:
            return Comparison(comparable=False)
        asked += str(path), extension
    with _places:
        try:
            printed = isolated.run(".compare", *asked, seconds=_SECONDS, kind=asked[1])
            return Comparison.model_validate_json(printed)
        except isolated.Failed, ValueError:
            return Comparison(comparable=False)
