"""Deployment configuration: where the application runs, nothing else.

Anything a user may want to change lives in the database and is edited in the web interface
(docs/adr/0009). The few values below are fixed by the container.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER_PORT = 8020


class Settings(BaseSettings):
    """Typed view over the environment set by the image and compose.yaml."""

    model_config = SettingsConfigDict(env_prefix="SLICEBOOK_", extra="ignore")

    env: Literal["production", "development", "test"] = "development"
    # Database, generated keys, thumbnails and cache. Always a local disk (docs/adr/0003).
    data_dir: Path = Path("../data")
    # 3D files and attachments. May be an NFS or SMB mount.
    library_dir: Path = Path("../library")
    # The built frontends. Absent in development, where Vite serves them.
    static_dir: Path = Path(__file__).resolve().parents[2] / "static"
    # Where new versions are looked for, if an administrator wants it. Another one is for tests.
    releases_url: str = "https://api.github.com/repos/WorldOfGZ/slicebook"

    @property
    def database_path(self) -> Path:
        return self.data_dir / "slicebook.db"

    @property
    def backups_dir(self) -> Path:
        """Copies of the database made before an update (core/backups.py)."""
        return self.data_dir / "backups"

    @property
    def key_path(self) -> Path:
        """Generated at the first start, and as precious as the database (core/crypto.py)."""
        return self.data_dir / "secret.key"

    @property
    def setup_code_path(self) -> Path:
        """Exists until the first account does (services/setup.py)."""
        return self.data_dir / "setup-code"

    @property
    def uploads_dir(self) -> Path:
        """Files being sent. Emptied every day."""
        return self.data_dir / "uploads"

    @property
    def previews_dir(self) -> Path:
        """Small copies of the photos. Made again when they are missing."""
        return self.data_dir / "previews"

    @property
    def pictures_dir(self) -> Path:
        """Pictures of the versions (storage/pictures.py)."""
        return self.data_dir / "pictures"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path.as_posix()}"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings."""
    return Settings()
