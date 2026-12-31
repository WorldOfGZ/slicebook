"""The formulas of Cura are worked out, and never run."""

import math

import pytest

from slicebook.metadata.formulas import Known, Unknown, literal, work_out

SETTINGS: dict[str, Known] = {
    "layer_height": 0.2,
    "wall_line_count": 3,
    "infill_pattern": "gyroid",
    "support_enable": True,
    "magic_spiralize": False,
    "speeds": [30, 60.0, 45],
    "nothing": [],
}


def _look(name: str) -> Known:
    if name not in SETTINGS:
        raise Unknown
    return SETTINGS[name]


def _of(name: Known) -> Known:
    return _look(str(name))


def _work(expression: str) -> Known:
    return work_out(expression, _look, {"resolveOrValue": _of, "first": lambda: 0})


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("0.1 + layer_height * 2", 0.5),
        ("(wall_line_count - 1) / 4", 0.5),
        ("-wall_line_count % 2", 1),
        ("2 ** wall_line_count", 8),
        ("math.ceil(0.7 / layer_height)", 4),
        ("round(math.pi, 2)", 3.14),
        ("'zigzag' if infill_pattern == 'grid' else 'lines'", "lines"),
        ("infill_pattern in ('grid', 'gyroid')", True),
        ("infill_pattern not in ['grid']", True),
        ("1 < wall_line_count", True),
        ("1 if wall_line_count >= 3 else 2", 1),
        ("not support_enable", False),
        # As in Python, the first value that settles it is the answer.
        ("support_enable and wall_line_count", 3),
        ("magic_spiralize or infill_pattern", "gyroid"),
        ("support_enable or not_a_setting", True),
        ("0 if magic_spiralize else max(1, wall_line_count)", 3),
        ("min(speeds)", 30),
        ("sum(speeds) / len(speeds)", 45),
        ("any(speeds) and all(speeds)", True),
        ("int(float('4.7')) + abs(-1)", 5),
        ("resolveOrValue('layer_height')", 0.2),
        ("map(resolveOrValue, ['layer_height', 'wall_line_count'])", [0.2, 3]),
        ("max(['skirt', 'raft'], key=('raft', 'brim', 'skirt').index)", "skirt"),
        ("min(['skirt', 'raft'], key=('raft', 'brim', 'skirt').index)", "raft"),
        ("first()", 0),
        (" [45, -45] ", [45, -45]),
    ],
)
def test_what_settings_are_made_of(expression: str, expected: Known) -> None:
    """The kinds of formulas that Cura has."""
    found = _work(expression)
    assert found == pytest.approx(expected) if isinstance(expected, float) else found == expected


@pytest.mark.parametrize(
    "expression",
    [
        "not_a_setting",
        "1 +",
        "1 / 0",
        "'a' + 'b'",
        "'a' * 1000000000",
        "[0] * 1000000000",
        "9 ** 9 ** 9 ** 9",
        "10 ** 19",
        "math.sqrt(-1)",
        "math.inf",
        "math.factorial(5)",
        "math.sqrt(1, 2)",
        "1 if 1 < 2 < 3 else 0",
        "speeds[0]",
        "nothing.append(1)",
        "max(nothing)",
        "max('ab', key=1)",
        "unknown('a')",
        "map(1, [1])",
        "resolveOrValue(name='layer_height')",
        "[one for one in speeds]",
        "{'a': 1}",
        "lambda: 1",
        "f'{layer_height}'",
        "~1",
        "+1",
        "1 << 2",
        "None",
        "b'a'",
        "(" * 300 + ")" * 300,
        "-" * 4000 + "1",
        "1" + " " * 5000,
    ],
)
def test_anything_else_is_unknown(expression: str) -> None:
    """And says so, whatever Python would make of it."""
    with pytest.raises(Unknown):
        _work(expression)


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os').getcwd()",
        "open('/etc/passwd')",
        "eval('1')",
        "print(1)",
        "().__class__.__bases__",
        "math.__loader__",
        "getattr(math, 'pi')",
        "(lambda: 1)()",
        "(first := 1)",
    ],
)
def test_nothing_is_ever_run(expression: str) -> None:
    """A project comes from anyone."""
    with pytest.raises(Unknown):
        _work(expression)


def test_a_long_list_is_not_gone_through() -> None:
    """Of a file that is there to take time."""
    many: Known = [*range(1000)]
    with pytest.raises(Unknown):
        work_out("map(first, many)", lambda _name: many, {"first": lambda one: one})


def test_values_that_are_written_as_they_are() -> None:
    """In a file, everything is text."""
    assert (literal("0.2"), literal("5"), literal("[]")) == (0.2, 5, [])
    assert literal("-0.05") == -0.05
    for text in ("layer_height", "", "nan"):
        with pytest.raises(Unknown):
            literal(text)
    with pytest.raises(Unknown):
        work_out("-large", lambda _name: math.inf, {})
