"""The integrations that exist. Nothing is ever loaded from elsewhere (docs/adr/0005)."""

import importlib
import json
import tomllib
from functools import lru_cache
from pathlib import Path

from slicebook.integrations.contract import Integration, Manifest

_ROOT = Path(__file__).resolve().parent


@lru_cache
def manifests() -> dict[str, Manifest]:
    """Every integration, by identifier, without importing any."""
    found = [
        Manifest.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
        for path in sorted(_ROOT.glob("*/manifest.toml"))
    ]
    return {manifest.id: manifest for manifest in found}


@lru_cache
def texts(integration: str) -> dict[str, dict[str, str]]:
    """Its texts, by language."""
    folder = _ROOT / manifests()[integration].id / "locales"
    return {
        path.stem: json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(folder.glob("*.json"))
    }


def load(integration: str) -> type[Integration]:
    """Import the code of an integration of the catalogue."""
    module = importlib.import_module(f"{__package__}.{manifests()[integration].id}.integration")
    return module.INTEGRATION
