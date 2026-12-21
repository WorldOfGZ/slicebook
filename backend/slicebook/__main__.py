"""Commands for the owner of the container, when the interface cannot help.

docker exec slicebook python -m slicebook setup-code
docker exec slicebook python -m slicebook new-password <username> [--two-step-off]
"""

import argparse
import os
import sys

from sqlalchemy import select

from slicebook.core.config import get_settings
from slicebook.core.database import open_database, upgrade_database
from slicebook.models import User
from slicebook.services import accounts, links, two_step
from slicebook.services.setup import setup_code


def _leave_root() -> None:
    """``docker exec`` runs as root: files it created would lock the application out."""
    if sys.platform != "win32" and os.getuid() == 0:
        owner = get_settings().data_dir.stat()
        os.setgroups([])
        os.setgid(owner.st_gid)
        os.setuid(owner.st_uid)


def _show_setup_code() -> str:
    with open_database() as db:
        if accounts.any_account(db):
            return "This instance already has an account: there is no setup code any more."
    return setup_code()


def _new_password(username: str, two_step_off: bool) -> str:
    with open_database() as db:
        user = db.scalar(select(User).where(User.username == username.strip().lower()))
        if user is None:
            raise SystemExit(f"No account is called {username}.")
        if two_step_off and user.totp_secret:
            two_step.turn_off(db, user, None)
        _link, path = links.reset(db, None, user)
    return f"Open this page within a day, after the address of your instance:\n{path}"


def main(arguments: list[str] | None = None) -> None:
    """Run a command and print its result."""
    parser = argparse.ArgumentParser(prog="python -m slicebook")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup-code", help="show the code that creates the first account")
    new_password = commands.add_parser("new-password", help="make a link to choose a new password")
    new_password.add_argument("username")
    new_password.add_argument(
        "--two-step-off", action="store_true", help="also turn two-step sign-in off"
    )
    options = parser.parse_args(arguments)
    _leave_root()
    upgrade_database()
    if options.command == "setup-code":
        text = _show_setup_code()
    else:
        text = _new_password(options.username, options.two_step_off)
    sys.stdout.write(text + "\n")


if __name__ == "__main__":  # pragma: no cover
    main()
