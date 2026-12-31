"""Commands for the owner of the container, when the interface cannot help.

docker exec slicebook python -m slicebook setup-code
docker exec slicebook python -m slicebook new-password [username] [--two-step-off]
docker exec slicebook python -m slicebook two-step-off [username]
docker exec slicebook python -m slicebook backup
docker exec slicebook python -m slicebook check-library
"""

import argparse
import os
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from slicebook.core.config import get_settings
from slicebook.core.database import open_database, upgrade_database
from slicebook.core.errors import AppError
from slicebook.core.logging import log_apart
from slicebook.models import Role, User
from slicebook.services import accounts, backups, checkup, instance, links
from slicebook.services.setup import setup_code


def _leave_root() -> None:
    """``docker exec`` runs as root: files it created would lock the application out.

    The same identity as docker/entrypoint.sh gives: on a NAS, the folder may belong to another.
    """
    if sys.platform != "win32" and os.getuid() == 0:
        owner = get_settings().data_dir.stat()
        os.setgroups([])
        os.setgid(int(os.environ.get("PGID", owner.st_gid)))
        os.setuid(int(os.environ.get("PUID", owner.st_uid)))


def _show_setup_code() -> str:
    with open_database() as db:
        if accounts.any_account(db):
            return "This instance already has an account: there is no setup code any more."
    return setup_code()


def _account(db: Session, username: str | None) -> User:
    """The account with this name, or the only administrator: a name can be forgotten too."""
    if username:
        user = db.scalar(select(User).where(User.username == username.strip().lower()))
        if user:
            return user
    admins = db.scalars(select(User).where(User.role == Role.ADMIN).order_by(User.username)).all()
    if not username and len(admins) == 1:
        return admins[0]
    problem = f"No account is called {username}." if username else "Add a name to the command."
    names = ", ".join(user.username for user in admins) or "none yet"
    raise SystemExit(f"{problem} Administrators: {names}.")


def _new_password(username: str | None, two_step_off: bool) -> str:
    with open_database() as db:
        user = _account(db, username)
        if two_step_off and user.totp_secret:
            accounts.give_up_two_step(db, user, None)
        _link, path = links.reset(db, None, user)
        address = instance.read(db).public_address
    where = "" if address else ", after the address of your instance"
    told = f"New password for {user.username}. Open this page within a day{where}:"
    return f"{told}\n{address or ''}{path}"


def _two_step_off(username: str | None) -> str:
    with open_database() as db:
        user = _account(db, username)
        if not user.totp_secret:
            return f"Two-step sign-in is already off for {user.username}."
        accounts.give_up_two_step(db, user, None)
    return f"Two-step sign-in is off for {user.username}: the password is enough. Turn it on again."


def _backup() -> str:
    try:
        copy = backups.make()
    except AppError as exc:
        raise SystemExit(exc.message) from exc
    # What a script needs, and nothing around it.
    return str(backups.folder() / copy.name)


def _check_library() -> str:
    try:
        result = checkup.run(checkup.Check())
    except AppError as exc:
        raise SystemExit(exc.message) from exc
    if result is None or not result.findings:
        return f"Files read: {result.files if result else 0}. All of them are as they were."
    with open_database() as db:
        found = checkup.damages(db, result.findings)
    lines = [f"{one.trouble}: {'/'.join(one.place.parts)}" for one in found]
    # Not zero, so that a script knows.
    raise SystemExit("\n".join([*lines, f"Files read: {result.files}. Problems: {len(found)}."]))


def main(arguments: list[str] | None = None) -> None:
    """Run a command and print its result."""
    parser = argparse.ArgumentParser(prog="python -m slicebook")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup-code", help="show the code that creates the first account")
    new_password = commands.add_parser("new-password", help="make a link to choose a new password")
    new_password.add_argument("username", nargs="?", help="without it, the only administrator")
    new_password.add_argument(
        "--two-step-off", action="store_true", help="also turn two-step sign-in off"
    )
    lost_phone = commands.add_parser("two-step-off", help="turn two-step sign-in off")
    lost_phone.add_argument("username", nargs="?", help="without it, the only administrator")
    commands.add_parser("backup", help="copy the database and its key, and show where")
    commands.add_parser("check-library", help="read every file again, and list the damaged ones")
    options = parser.parse_args(arguments)
    _leave_root()
    upgrade_database()
    if options.command == "setup-code":
        text = _show_setup_code()
    elif options.command == "two-step-off":
        text = _two_step_off(options.username)
    elif options.command == "backup":
        text = _backup()
    elif options.command == "check-library":
        text = _check_library()
    else:
        text = _new_password(options.username, options.two_step_off)
    sys.stdout.write(text + "\n")


if __name__ == "__main__":  # pragma: no cover
    # Not in main(): the tests call it next to an application that has its own logs.
    log_apart()
    main()
