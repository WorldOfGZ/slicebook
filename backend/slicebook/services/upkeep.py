"""What the application does by itself, at startup and then every day."""

from sqlalchemy.orm import Session

from slicebook.services import audit, changes, instance, links, sessions, shares, trash, uploads


def run(db: Session) -> None:
    """Delete what has outlived its use, and finish what was interrupted."""
    audit.purge(db, instance.read(db).audit_days)
    sessions.purge(db)
    links.purge(db)
    uploads.purge(db)
    db.commit()
    trash.purge(db)
    shares.purge()
    changes.catch_up(db)
