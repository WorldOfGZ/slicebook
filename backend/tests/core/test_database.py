"""Database settings and migrations."""

import json
import uuid
from datetime import UTC, datetime
from itertools import pairwise
from typing import Any

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import JSON, Boolean, Connection, DateTime, MetaData, String, inspect, text

from slicebook.core.config import get_settings
from slicebook.core.database import alembic_config, get_engine, upgrade_database

REVISIONS = [
    one.revision for one in ScriptDirectory.from_config(alembic_config()).walk_revisions()
][::-1]
ONE = uuid.uuid4().hex


def _start_from(revision: str) -> None:
    get_settings().data_dir.mkdir(parents=True)
    command.upgrade(alembic_config(), revision)


def _fill(connection: Connection) -> set[str]:
    """Put a row in every empty table, each one referring to those of the others."""
    schema = MetaData()
    schema.reflect(connection)
    tables = [table for table in schema.sorted_tables if table.name != "alembic_version"]
    for table in tables:
        if connection.scalar(table.select().limit(1)) is not None:
            continue
        row: dict[str, object] = {}
        for column in table.columns:
            if column.name == "id" or column.foreign_keys:
                row[column.name] = ONE
            elif isinstance(column.type, DateTime):
                row[column.name] = datetime.now(UTC).replace(tzinfo=None)
            elif isinstance(column.type, JSON):
                row[column.name] = []
            elif isinstance(column.type, String):
                row[column.name] = "text"
            else:
                row[column.name] = isinstance(column.type, Boolean) or 1
        connection.execute(table.insert().values(row))
    connection.commit()
    return {table.name for table in tables}


def _filled(connection: Connection) -> set[str]:
    schema = MetaData()
    schema.reflect(connection)
    return {
        name
        for name, table in schema.tables.items()
        if name != "alembic_version" and connection.execute(table.select()).first()
    }


def test_migrations_match_the_models() -> None:
    """A model change without its migration makes this fail."""
    upgrade_database()
    command.check(alembic_config())


def test_migrations_can_be_undone_and_replayed() -> None:
    """Every migration has a working downgrade, and running twice changes nothing."""
    upgrade_database()
    command.downgrade(alembic_config(), "base")
    assert inspect(get_engine()).get_table_names() == ["alembic_version"]
    upgrade_database()
    upgrade_database()
    assert "settings" in inspect(get_engine()).get_table_names()


@pytest.mark.parametrize(("before", "after"), list(pairwise(REVISIONS)))
def test_migrations_keep_every_row(before: str, after: str) -> None:
    """Rebuilding a table once deleted the files of every project, through the foreign keys."""
    _start_from(before)
    with get_engine().connect() as connection:
        old = _fill(connection)
    command.upgrade(alembic_config(), after)
    with get_engine().connect() as connection:
        assert _filled(connection) >= old
        _fill(connection)
    command.downgrade(alembic_config(), before)
    with get_engine().connect() as connection:
        assert _filled(connection) == old
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []


def test_spools_say_who_knows_them() -> None:
    """Those of before came from Spoolman, or from an import, which has no number."""
    _start_from("0010")
    old = [{"id": "7", "name": "Orange"}, {"id": "", "name": "Imported"}]
    with get_engine().connect() as connection:
        _fill(connection)
        connection.execute(text("UPDATE prints SET spools = :spools"), {"spools": json.dumps(old)})
        connection.commit()

    def spools() -> list[dict[str, str]]:
        with get_engine().connect() as connection:
            return json.loads(connection.scalar(text("SELECT spools FROM prints")) or "")

    command.upgrade(alembic_config(), "0011")
    assert [used["source"] for used in spools()] == ["spoolman", ""]
    command.downgrade(alembic_config(), "0010")
    assert spools() == old


def test_the_margin_leaves_the_cost() -> None:
    """No price moves: neither those of prints, in the trash or not, nor what the setting gives."""
    _start_from("0015")
    parts = {"filament": 10, "machine": 2}
    sold = {"total": 18, "currency": "EUR", "parts": {**parts, "margin": 6}}
    kept = {"total": 12, "currency": "EUR", "parts": parts}
    settings = {"filament_price": 25, "margin": 50}
    trash = {"files": [], "prints": [{"id": "a", "cost": sold}, {"id": "b", "cost": None}]}

    def write(cost: object) -> None:
        with get_engine().connect() as connection:
            for query, value in (
                ("UPDATE prints SET cost = :value", cost),
                ("UPDATE trash SET content = :value", trash),
                ("UPDATE integrations SET integration = 'cost', settings = :value", settings),
            ):
                connection.execute(text(query), {"value": json.dumps(value)})
            connection.commit()

    def read() -> list[Any]:
        with get_engine().connect() as connection:
            return [
                json.loads(connection.scalar(text(f"SELECT {column} FROM {table}")) or "")  # noqa: S608
                for table, column in (
                    ("prints", "cost"),
                    ("trash", "content"),
                    ("integrations", "settings"),
                )
            ]

    with get_engine().connect() as connection:
        _fill(connection)
    write(sold)
    command.upgrade(alembic_config(), "0016")
    sale = {"price": 18, "before_tax": 18, "margin": 6, "tax": 0}
    now = {**kept, "basis": {}, "sale": sale}
    trashed = {"files": [], "prints": [{"id": "a", "cost": now}, {"id": "b", "cost": None}]}
    assert read() == [now, trashed, {"filament_price": 25, "margin": 33.3333}]
    # 12 is two thirds of 18.
    assert round(12 / (1 - 33.3333 / 100), 2) == 18
    command.downgrade(alembic_config(), "0015")
    assert read() == [sold, trash, settings]
    # A cost without a margin stays the same.
    write(kept)
    command.upgrade(alembic_config(), "0016")
    assert read()[0] == {**kept, "basis": {}, "sale": None}
    command.downgrade(alembic_config(), "0015")
    assert read()[0] == kept


def test_printers_that_nothing_links_have_no_place_in_the_past() -> None:
    """The others come back as they were, and lose the prices that nobody could read."""
    _start_from("0016")
    with get_engine().connect() as connection:
        _fill(connection)
    command.upgrade(alembic_config(), "0017")

    def printers() -> list[tuple[Any, ...]]:
        with get_engine().connect() as connection:
            query = text("SELECT name, integration, slicer_name, costs FROM printers")
            return [tuple(row) for row in connection.execute(query)]

    assert printers() == [("text", "text", None, "{}")]
    with get_engine().connect() as connection:
        columns = [one["name"] for one in inspect(connection).get_columns("printers")]
        copied = ", ".join(
            {"id": "'other'", "name": "'Old one'", "integration": "NULL"}.get(one, one)
            for one in columns
        )
        names = ", ".join(columns)
        query = f"INSERT INTO printers ({names}) SELECT {copied} FROM printers"  # noqa: S608
        connection.execute(text(query))
        connection.commit()
    assert len(printers()) == 2
    command.downgrade(alembic_config(), "0016")
    with get_engine().connect() as connection:
        rows = connection.execute(text("SELECT name, integration FROM printers")).all()
        assert [tuple(row) for row in rows] == [("text", "text")]


def test_files_are_read_again_for_the_pictures_of_their_plates() -> None:
    """Those that were read. What they said stays until then."""
    _start_from("0017")
    with get_engine().connect() as connection:
        _fill(connection)
        connection.execute(text("UPDATE file_versions SET analysis = 'done', details = '{}'"))
        connection.commit()

    def versions() -> list[tuple[Any, ...]]:
        with get_engine().connect() as connection:
            query = text("SELECT analysis, details FROM file_versions")
            return [tuple(row) for row in connection.execute(query)]

    command.upgrade(alembic_config(), "0018")
    assert versions() == [("pending", "{}")]
    with get_engine().connect() as connection:
        connection.execute(text("UPDATE file_versions SET analysis = 'none'"))
        connection.commit()
    command.downgrade(alembic_config(), "0017")
    command.upgrade(alembic_config(), "0018")
    assert versions() == [("none", "{}")]


def test_prints_no_longer_say_what_was_told_of_their_spools() -> None:
    """What was only waiting to be given back goes, in the trash too."""
    _start_from("0018")
    orange = {"id": "1", "source": "spoolman", "name": "Orange", "grams": 12.5}
    told = {**orange, "counted": 12.5, "unsure": False}
    late, gone = {**told, "counted": 0, "unsure": True}, {**told, "grams": 0}
    trash = {"files": [], "prints": [{"id": "a", "spools": [late]}, {"id": "b", "spools": []}]}
    with get_engine().connect() as connection:
        _fill(connection)
        for query, value in (
            ("UPDATE prints SET spools = :value", [told, gone]),
            ("UPDATE trash SET content = :value", trash),
        ):
            connection.execute(text(query), {"value": json.dumps(value)})
        connection.commit()

    def read() -> list[Any]:
        with get_engine().connect() as connection:
            answers = ("SELECT spools FROM prints", "SELECT content FROM trash")
            return [json.loads(connection.scalar(text(query)) or "") for query in answers]

    def trashed(used: object) -> object:
        return {"files": [], "prints": [{"id": "a", "spools": [used]}, {"id": "b", "spools": []}]}

    command.upgrade(alembic_config(), "0019")
    assert read() == [[orange], trashed(orange)]
    command.downgrade(alembic_config(), "0018")
    assert read() == [[told], trashed(told)]


def test_photos_that_are_there_stay_centred() -> None:
    """As they were shown until then."""
    _start_from("0020")
    with get_engine().connect() as connection:
        _fill(connection)
        connection.commit()
    command.upgrade(alembic_config(), "0021")
    with get_engine().connect() as connection:
        assert connection.scalar(text("SELECT framing FROM photos")) == 50


@pytest.mark.parametrize(("before", "after"), [("0019", "0020"), ("0023", "0024")])
def test_3mf_that_are_there_are_read_again(before: str, after: str) -> None:
    """Those that were read, whatever the case of their name. What they said stays until then."""
    _start_from(before)
    with get_engine().connect() as connection:
        _fill(connection)
        connection.commit()

    def state(name: str, analysis: str) -> str:
        with get_engine().connect() as connection:
            connection.execute(text("UPDATE files SET name = :name"), {"name": name})
            values = {"analysis": analysis}
            connection.execute(text("UPDATE file_versions SET analysis = :analysis"), values)
            connection.commit()
        command.upgrade(alembic_config(), after)
        with get_engine().connect() as connection:
            found = connection.scalar(text("SELECT analysis FROM file_versions"))
        command.downgrade(alembic_config(), before)
        return found or ""

    assert state("TAPIS.3MF", "done") == "pending"
    assert state("plate.gcode.3mf", "done") == "pending"
    assert state("broken.3mf", "failed") == "failed"
    assert state("plate.gcode", "done") == "done"


def test_sliced_files_that_are_there_are_read_again_for_their_settings() -> None:
    """Those that were read, whatever the case of their name. What they said stays until then."""
    _start_from("0022")
    with get_engine().connect() as connection:
        _fill(connection)
        connection.commit()

    def state(name: str, analysis: str) -> str:
        with get_engine().connect() as connection:
            connection.execute(text("UPDATE files SET name = :name"), {"name": name})
            values = {"analysis": analysis}
            connection.execute(text("UPDATE file_versions SET analysis = :analysis"), values)
            connection.commit()
        command.upgrade(alembic_config(), "0023")
        with get_engine().connect() as connection:
            found = connection.scalar(text("SELECT analysis FROM file_versions"))
        command.downgrade(alembic_config(), "0022")
        return found or ""

    for name in ("TAPIS.3MF", "plate.gcode", "PLATE.GCO", "plate.bgcode", "plate.gcode.3mf"):
        assert state(name, "done") == "pending", name
    assert state("broken.gcode", "failed") == "failed"
    assert state("arm.sldprt", "done") == "done"


def test_cad_files_that_are_there_are_read_again() -> None:
    """They were kept without a look, in capitals or not. The others stay as they are."""
    _start_from("0014")
    with get_engine().connect() as connection:
        _fill(connection)
        connection.commit()

    def state(name: str, analysis: str) -> str:
        with get_engine().connect() as connection:
            connection.execute(text("UPDATE files SET name = :name"), {"name": name})
            values = {"analysis": analysis}
            connection.execute(text("UPDATE file_versions SET analysis = :analysis"), values)
            connection.commit()
        command.upgrade(alembic_config(), "0015")
        with get_engine().connect() as connection:
            found = connection.scalar(text("SELECT analysis FROM file_versions"))
        command.downgrade(alembic_config(), "0014")
        return found or ""

    assert state("MAT.SLDPRT", "none") == "pending"
    assert state("gear.FCStd", "none") == "pending"
    assert state("arm.stl", "none") == "none"
    assert state("plate.gcode", "done") == "done"


def test_uploads_without_a_project_do_not_survive_a_step_back() -> None:
    """The version before cannot finish them. The ones of a project go on."""
    _start_from("0025")
    with get_engine().connect() as connection:
        _fill(connection)
        connection.commit()
    command.upgrade(alembic_config(), "0026")
    with get_engine().connect() as connection:
        for name in ("alone", "again"):
            connection.execute(
                text(
                    "INSERT INTO uploads (id, project_id, user_id, size, created_at, updated_at) "
                    "SELECT :id, NULL, user_id, size, created_at, updated_at FROM uploads "
                    "WHERE project_id IS NOT NULL"
                ),
                {"id": name},
            )
        connection.commit()
        assert connection.scalar(text("SELECT count(*) FROM uploads")) == 3
    command.downgrade(alembic_config(), "0025")
    with get_engine().connect() as connection:
        assert connection.scalars(text("SELECT id FROM uploads")).all() == [ONE]


def test_a_step_back_leaves_no_hardware_in_the_trash() -> None:
    """The version before cannot say what it is, nor bring it back."""
    _start_from("0026")
    with get_engine().connect() as connection:
        _fill(connection)
    command.upgrade(alembic_config(), "0027")
    with get_engine().connect() as connection:
        assert connection.scalar(text("SELECT quantity FROM files")) == 1
        connection.execute(
            text(
                "INSERT INTO trash (id, project_id, kind, title, size, content, moving, "
                "created_at, updated_at) SELECT 'screw', project_id, 'hardware', title, 0, "
                "content, 0, created_at, updated_at FROM trash"
            )
        )
        connection.commit()
    command.downgrade(alembic_config(), "0026")
    with get_engine().connect() as connection:
        assert connection.scalars(text("SELECT id FROM trash")).all() == [ONE]


def test_files_that_are_there_make_one_object() -> None:
    """As before: nobody said anything else of them."""
    _start_from("0029")
    with get_engine().connect() as connection:
        _fill(connection)
    command.upgrade(alembic_config(), "0030")
    with get_engine().connect() as connection:
        assert connection.scalar(text("SELECT yields FROM files")) == 1
    command.downgrade(alembic_config(), "0029")


def test_files_that_an_update_left_aside_are_read_again() -> None:
    """Those with what an older version had found, and those that may only have been refused."""
    _start_from("0030")
    with get_engine().connect() as connection:
        _fill(connection)
    tables = ("file_versions", "waiting_files")

    def state(analysis: str, details: object) -> list[str | None]:
        values = {"analysis": analysis, "details": details and json.dumps(details)}
        command.downgrade(alembic_config(), "0030")
        with get_engine().connect() as connection:
            for table in tables:
                query = f"UPDATE {table} SET analysis = :analysis, details = :details"  # noqa: S608
                connection.execute(text(query), values)
            connection.commit()
        command.upgrade(alembic_config(), "0031")
        return states()

    def states() -> list[str | None]:
        with get_engine().connect() as connection:
            queries = (f"SELECT analysis FROM {table}" for table in tables)  # noqa: S608
            return [connection.scalar(text(query)) for query in queries]

    assert state("done", {"plates": []}) == ["pending"] * 2
    assert state("done", {"plates": [], "photos": 0}) == ["done"] * 2
    assert state("failed", None) == ["pending"] * 2
    assert state("none", None) == ["none"] * 2
    # An older version does not know those that are out of reach.
    assert state("away", None) == ["away"] * 2
    command.downgrade(alembic_config(), "0030")
    assert states() == ["pending"] * 2


def test_notes_that_are_there_start_without_a_history() -> None:
    """Nobody knows what they said before."""
    _start_from("0027")
    with get_engine().connect() as connection:
        _fill(connection)
    command.upgrade(alembic_config(), "head")
    with get_engine().connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM notes")) == 1
        assert connection.scalar(text("SELECT count(*) FROM old_notes")) == 0


def test_sliced_files_are_read_again_for_their_objects() -> None:
    """Prints that are there say nothing of what failed on them."""
    _start_from("0028")
    with get_engine().connect() as connection:
        _fill(connection)
        connection.execute(text("UPDATE files SET name = 'arm.GCODE'"))
        connection.execute(text("UPDATE file_versions SET analysis = 'done'"))
        connection.commit()
    command.upgrade(alembic_config(), "0029")
    with get_engine().connect() as connection:
        assert connection.scalar(text("SELECT analysis FROM file_versions")) == "pending"
        found = connection.execute(text("SELECT failed_pieces, lost FROM prints")).one()
        assert tuple(found) == ("[]", None)
        assert connection.scalar(text("SELECT stopped FROM offers")) == "[]"
    command.downgrade(alembic_config(), "0028")
    with get_engine().connect() as connection:
        columns = {one["name"] for one in inspect(connection).get_columns("prints")}
        assert columns.isdisjoint({"failed_pieces", "lost"})


@pytest.mark.parametrize(
    ("before", "after", "again", "left"),
    [
        # What was done by hand, whatever slicer wrote them.
        (
            *("0040", "0041"),
            ("arm.3MF", "plate.gcode.3mf", "plate.gcode", "plate.GCO", "plate.bgcode"),
            ("arm.sldprt",),
        ),
        # The movements of a binary G-code, and the objects of PrusaSlicer.
        ("0043", "0044", ("plate.BGCODE", "plate.gcode", "a.gco"), ("arm.3mf", "plate.gcode.3mf")),
    ],
)
def test_sliced_files_are_read_again(
    before: str, after: str, again: tuple[str, ...], left: tuple[str, ...]
) -> None:
    """In a project or not. What they said stays until then."""
    _start_from(before)
    with get_engine().connect() as connection:
        _fill(connection)
    tables = {"file_versions": "files", "waiting_files": "waiting_files"}

    def state(name: str, analysis: str) -> set[str | None]:
        with get_engine().connect() as connection:
            for table, named in tables.items():
                connection.execute(text(f"UPDATE {named} SET name = :name"), {"name": name})  # noqa: S608
                query = f"UPDATE {table} SET analysis = :analysis, details = '{{}}'"  # noqa: S608
                connection.execute(text(query), {"analysis": analysis})
            connection.commit()
        command.upgrade(alembic_config(), after)
        with get_engine().connect() as connection:
            found = {
                connection.scalar(text(f"SELECT analysis FROM {table} WHERE details = '{{}}'"))  # noqa: S608
                for table in tables
            }
        command.downgrade(alembic_config(), before)
        return found

    for name in again:
        assert state(name, "done") == {"pending"}
        assert state(name, "failed") == {"failed"}
    for name in left:
        assert state(name, "done") == {"done"}


def test_failed_objects_lose_their_quotes() -> None:
    """PrusaSlicer writes them for Klipper. The file does not have them any more."""
    _start_from("0043")
    pieces = [
        {"label": "'LEFT_ARM_STL_(INSTANCE_2)'", "name": "'left_arm_stl_(Instance_2)'"},
        {"label": "ARM.STL_ID_0_COPY_0", "name": "o'arm"},
    ]
    with get_engine().connect() as connection:
        _fill(connection)
        connection.execute(
            text("UPDATE prints SET failed_pieces = :all"), {"all": json.dumps(pieces)}
        )
        connection.commit()
    command.upgrade(alembic_config(), "0044")
    with get_engine().connect() as connection:
        found = connection.scalar(text("SELECT failed_pieces FROM prints"))
    assert json.loads(found or "") == [
        {"label": "LEFT_ARM_STL_(INSTANCE_2)", "name": "left_arm"},
        pieces[1],
    ]


def test_files_of_cura_are_read_again() -> None:
    """In a project or not. The others were read already, and a .ufp never was."""
    _start_from("0041")
    with get_engine().connect() as connection:
        _fill(connection)
    tables = {"file_versions": "files", "waiting_files": "waiting_files"}

    def state(name: str, analysis: str, slicer: str | None) -> list[str | None]:
        """Once updated, then once back."""
        details = json.dumps({"slicer": slicer})
        with get_engine().connect() as connection:
            for table, named in tables.items():
                connection.execute(text(f"UPDATE {named} SET name = :name"), {"name": name})  # noqa: S608
                query = f"UPDATE {table} SET analysis = :analysis, details = :details"  # noqa: S608
                connection.execute(text(query), {"analysis": analysis, "details": details})
            connection.commit()
        found: list[str | None] = []
        for move, revision in ((command.upgrade, "0042"), (command.downgrade, "0041")):
            move(alembic_config(), revision)
            with get_engine().connect() as connection:
                states = {
                    connection.scalar(text(f"SELECT analysis FROM {table}"))  # noqa: S608
                    for table in tables
                }
                assert len(states) == 1
                found += states
        return found

    def back(name: str, analysis: str) -> set[tuple[str, str | None]]:
        """What an older version finds once this one read a file."""
        command.upgrade(alembic_config(), "0042")
        with get_engine().connect() as connection:
            for table, named in tables.items():
                connection.execute(text(f"UPDATE {named} SET name = :name"), {"name": name})  # noqa: S608
                query = f"UPDATE {table} SET analysis = :analysis, details = :details"  # noqa: S608
                told = json.dumps({"slicer": "Cura 5.14.1", "slicing": {"supports": "on"}})
                connection.execute(text(query), {"analysis": analysis, "details": told})
            connection.commit()
        command.downgrade(alembic_config(), "0041")
        with get_engine().connect() as connection:
            query = "SELECT analysis, details FROM"
            return {
                (one, details)
                for table in tables
                for one, details in connection.execute(text(f"{query} {table}"))
            }

    assert state("plate.gcode", "done", "Cura 5.10.0") == ["pending", "pending"]
    # Its name was after the geometry.
    assert state("Arm.3MF", "done", None) == ["pending", "pending"]
    assert state("arm.gcode.3mf", "done", "OrcaSlicer 2.5.4") == ["done", "done"]
    assert state("plate.gcode", "failed", None) == ["failed", "failed"]
    assert state("plate.UFP", "none", None) == ["pending", "none"]
    assert state("arm.stl", "none", None) == ["none", "none"]
    assert back("plate.gcode", "done") == {("pending", None)}
    assert back("plate.ufp", "done") == {("none", None)}


def test_who_left_leaves_no_address() -> None:
    """Of the entry that says it only: the others were cleaned at the time."""
    _start_from("0037")
    entries = {
        "left": ("account_deleted", None),
        "sent away by": ("account_deleted", ONE),
        "stranger": ("sign_in_failed", None),
    }
    with get_engine().connect() as connection:
        _fill(connection)
        connection.execute(text("DELETE FROM audit_log"))
        for name, (action, actor) in entries.items():
            values = {"id": uuid.uuid7().hex, "action": action, "actor": actor, "detail": name}
            query = (
                "INSERT INTO audit_log (id, created_at, updated_at, action, actor_id, detail,"
                " address) VALUES (:id, '2026-12-21', '2026-12-21', :action, :actor, :detail,"
                " '203.0.113.77')"
            )
            connection.execute(text(query), values)
        connection.commit()
    command.upgrade(alembic_config(), "0038")
    with get_engine().connect() as connection:
        found = connection.execute(text("SELECT detail FROM audit_log WHERE address IS NOT NULL"))
        assert sorted(found.scalars()) == ["sent away by", "stranger"]
    command.downgrade(alembic_config(), "0037")


def test_lines_that_say_the_same_share_an_article() -> None:
    """With the last name and the last price, and a step back gives them to each line."""
    _start_from("0038")
    lines = [
        ("lamp", "M3 screw", 8, 0.05, "21"),
        ("lamp", "Vis à tête fraisée", 2, None, "21"),
        ("hook", "m3 SCREW", 4, 0.07, "22"),
        ("hook", "Vis a tete fraisee", 9000, 0.1, "20"),
        ("hook", "vis  à tête fraisée", 1500, None, "23"),
        ("lamp", "Écrou M4 \N{MULTIPLICATION SIGN} 3", 1, 0.2, "20"),
        ("hook", "ecrou M4x3", 1, None, "24"),
    ]
    projects = {name: uuid.uuid7().hex for name in ("lamp", "hook", "empty")}
    with get_engine().connect() as connection:
        _fill(connection)
        connection.execute(text("DELETE FROM hardware"))
        columns = [one["name"] for one in inspect(connection).get_columns("projects")]
        for name, project in projects.items():
            told = {"id": f"'{project}'", "title": f"'{name}'", "folder": f"'{name}'"}
            told["copies_due"] = "0"
            copied = ", ".join(told.get(one, one) for one in columns)
            query = (
                f"INSERT INTO projects ({', '.join(columns)}) "  # noqa: S608
                f"SELECT {copied} FROM projects WHERE id = '{ONE}'"
            )
            connection.execute(text(query))
        for project, name, quantity, price, day in lines:
            connection.execute(
                text(
                    "INSERT INTO hardware (id, project_id, name, quantity, price, created_at, "
                    "updated_at, created_by) VALUES (:id, :project, :name, :quantity, :price, "
                    "'2026-12-01 00:00:00.000000', :day, 'someone')"
                ),
                {
                    "id": uuid.uuid7().hex,
                    "project": projects[project],
                    "name": name,
                    "quantity": quantity,
                    "price": price,
                    "day": f"2026-12-{day} 00:00:00.000000",
                },
            )
        connection.commit()

    def read(query: str) -> list[tuple[Any, ...]]:
        with get_engine().connect() as connection:
            return sorted(tuple(row) for row in connection.execute(text(query)))

    command.upgrade(alembic_config(), "0039")
    nut = "ecrou M4x3"
    assert read("SELECT name, price, pack, created_by FROM articles") == [
        (nut, 0.2, 1, "someone"),
        ("m3 SCREW", 0.07, 1, "someone"),
        ("vis  à tête fraisée", 0.1, 1, "someone"),
    ]
    needed = [
        ("hook", nut, 1),
        ("hook", "m3 SCREW", 4),
        # As many as a line may say.
        ("hook", "vis  à tête fraisée", 9999),
        ("lamp", nut, 1),
        ("lamp", "m3 SCREW", 8),
        ("lamp", "vis  à tête fraisée", 2),
    ]
    query = (
        "SELECT projects.title, articles.name, hardware.quantity FROM hardware "
        "JOIN projects ON projects.id = project_id JOIN articles ON articles.id = article_id"
    )
    assert read(query) == needed
    late = "SELECT title FROM projects WHERE copies_due AND title != 'text'"
    assert read(late) == [("hook",), ("lamp",)]
    with get_engine().connect() as connection:
        connection.execute(
            text("UPDATE articles SET price = 7, pack = 100 WHERE name = :nut"), {"nut": nut}
        )
        connection.commit()
    command.downgrade(alembic_config(), "0038")
    prices = {nut: 0.07, "m3 SCREW": 0.07, "vis  à tête fraisée": 0.1}
    query = (
        "SELECT projects.title, name, quantity, price FROM hardware "
        "JOIN projects ON projects.id = project_id"
    )
    assert read(query) == [(*line, prices[line[1]]) for line in needed]


def test_a_migration_that_fails_changes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """The next start finds the database as it was, not half changed."""
    # The next one rebuilds a table that others refer to.
    _start_from("0006")
    with get_engine().connect() as connection:
        old = _fill(connection)
        columns = inspect(connection).get_columns("projects")

    def fail(self: object, *args: object, **options: object) -> None:
        raise RuntimeError("no more space")

    monkeypatch.setattr("alembic.operations.batch.BatchOperationsImpl.flush", fail)
    with pytest.raises(RuntimeError, match="no more space"):
        upgrade_database()
    with get_engine().connect() as connection:
        assert _filled(connection) == old
        assert set(inspect(connection).get_table_names()) == old | {"alembic_version"}
        assert len(inspect(connection).get_columns("projects")) == len(columns)


def test_connections_use_the_expected_sqlite_settings() -> None:
    """WAL for concurrent reads, and foreign keys, which SQLite ignores by default."""
    upgrade_database()
    with get_engine().connect() as connection:
        assert connection.scalar(text("PRAGMA journal_mode")) == "wal"
        assert connection.scalar(text("PRAGMA foreign_keys")) == 1
