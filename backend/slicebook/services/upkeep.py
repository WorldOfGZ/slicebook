"""What the application does by itself, at startup and then every day."""

from sqlalchemy.orm import Session

from slicebook.core import backups
from slicebook.core.config import get_settings
from slicebook.core.logging import log_file
from slicebook.services import (
    audit,
    changes,
    instance,
    links,
    printers,
    sessions,
    shares,
    spools,
    trash,
    uploads,
)


def run(db: Session) -> None:
    """Delete what has outlived its use, and finish what was interrupted."""
    audit.purge(db, instance.read(db).audit_days)
    sessions.purge(db)
    links.purge(db)
    uploads.purge(db)
    db.commit()
    trash.purge(db)
    printers.purge(db)
    db.commit()
    shares.purge()
    backups.purge(get_settings().backups_dir)
    if file := log_file():
        file.purge()
    spools.settle(db)
    changes.catch_up(db)
