"""How much another server or a printer can say (docs/adr/0050).

What answers at an address may be broken, or may not be what an administrator believes. A longer
text or a larger number than these is refused with the whole answer.
"""

from typing import Annotated, Final

from pydantic import Field, StringConstraints

_MANY: Final = 1e9

Word = Annotated[str, StringConstraints(max_length=300)]
# The name of a file with its folders, or one word for each filament of a plate.
Line = Annotated[str, StringConstraints(max_length=4000)]
# Below zero as well: a printer that only pulled its filament back says so.
Amount = Annotated[float, Field(ge=-_MANY, le=_MANY, allow_inf_nan=False)]
# What a database can hold.
Count = Annotated[int, Field(ge=0, le=2**53)]
