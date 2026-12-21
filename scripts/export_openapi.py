"""Write the API description to docs/openapi.json.

The frontend's types are generated from this file (`npm run api:types`), and a test fails when
it is out of date. Run it after any change to a route or schema.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from slicebook.main import create_app  # noqa: E402 - needs the path above


def main() -> None:
    target = ROOT / "docs" / "openapi.json"
    schema = create_app().openapi()
    target.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
