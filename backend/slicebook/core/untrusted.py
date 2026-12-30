"""JSON that comes from somewhere else: a printer, another server, a folder made elsewhere."""

import json
import re
from typing import Any, Final

# Half of a character, as JSON writes it. Two of them make one, such as an emoji.
_HALF: Final = re.compile(rb"\\u[dD][89a-fA-F]")


def loads(content: bytes) -> Any:
    """Read a JSON whose texts can be written again. Raises ``ValueError``, and nothing else.

    Python takes half a character on its own, which no file nor database can hold: the text would
    only fail later, each time that something is made of it.
    """
    try:
        found = json.loads(content.decode("utf-8-sig"))
        if _HALF.search(content):
            json.dumps(found, ensure_ascii=False).encode()
    except RecursionError as exc:
        raise ValueError("too many levels") from exc
    return found
