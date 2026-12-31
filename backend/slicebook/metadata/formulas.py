"""Works out the formulas of Cura, such as "math.ceil(top_thickness / layer_height)".

They are small expressions of Python, and files come from anywhere: none of it is ever given to
Python to run. An expression is read as a tree, where only what the settings of Cura are made of is
worked out. Anything else is unknown, which is an answer too.
"""

import ast
import math
import operator
from collections.abc import Callable, Mapping
from typing import Any

type Known = bool | int | float | str | list[Known]
type Look = Callable[[str], Known]
type Function = Callable[..., Known]

# The longest one of Cura 5.14 has 3303 characters.
_LONGEST = 5000
# Beyond, it is not a setting. Numbers that keep growing would end up filling the memory.
_LARGEST = 1e18
_LONGEST_LIST = 256

_WORKED: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: math.pow,
}
_COMPARED: dict[type[ast.cmpop], Callable[[Any, Any], bool]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda one, many: one in many,
    ast.NotIn: lambda one, many: one not in many,
}
# Each of them takes several kinds of values, which no type says.
_FUNCTIONS: dict[str, Any] = {
    "abs": abs,
    "all": all,
    "any": any,
    "float": float,
    "int": int,
    "len": len,
    "max": max,
    "min": min,
    "round": round,
    "sum": sum,
}
_MATH: dict[str, Function] = {
    name: getattr(math, name)
    for name in ("atan", "ceil", "cos", "degrees", "floor", "radians", "sin", "sqrt", "tan")
}


class Unknown(Exception):
    """Only Cura could tell."""


def work_out(expression: str, look: Look, functions: Mapping[str, Function]) -> Known:
    """The value of an expression.

    ``look`` gives the value of another setting. ``functions`` are those that Cura adds.
    """
    if len(expression) > _LONGEST:
        raise Unknown
    try:
        tree = ast.parse(expression.strip(), mode="eval")
        return _Formula(look, _FUNCTIONS | dict(functions)).value(tree.body)
    # What Python says of an expression that makes no sense, or that is made to be too deep.
    except (
        ArithmeticError,
        AttributeError,
        LookupError,
        MemoryError,
        RecursionError,
        SyntaxError,
        TypeError,
        ValueError,
    ) as exc:
        raise Unknown from exc


def literal(text: str) -> Known:
    """A value that is written as it is: a number, or a list of them."""

    def nothing(_name: str) -> Known:
        raise Unknown

    return work_out(text, nothing, {})


class _Formula:
    def __init__(self, look: Look, functions: Mapping[str, Function]) -> None:
        self._look = look
        self._functions = functions

    def value(self, node: ast.expr) -> Known:  # noqa: PLR0911 - one for each kind of node
        """The value of a part of the expression."""
        match node:
            case ast.Constant(value=bool() | int() | float() | str() as said):
                return said
            case ast.Name(id=name):
                return self._look(name)
            case ast.Attribute(value=ast.Name(id="math"), attr="pi"):
                return math.pi
            case ast.List(elts=parts) | ast.Tuple(elts=parts):
                return [self.value(one) for one in parts]
            case ast.IfExp(test=test, body=body, orelse=other):
                return self.value(body if self.value(test) else other)
            case ast.BoolOp(op=op, values=parts):
                return self._either(parts, until=isinstance(op, ast.Or))
            case ast.UnaryOp(op=ast.Not(), operand=one):
                return not self.value(one)
            case ast.UnaryOp(op=ast.USub(), operand=one):
                return -_number(self.value(one))
            case ast.BinOp(left=left, op=op, right=right):
                one, other = _number(self.value(left)), _number(self.value(right))
                return _number(_WORKED[type(op)](one, other))
            case ast.Compare(left=left, ops=[op], comparators=[right]):
                return _COMPARED[type(op)](self.value(left), self.value(right))
            case ast.Call():
                return self._call(node)
            case _:
                raise Unknown

    def _either(self, parts: list[ast.expr], *, until: bool) -> Known:
        """As Python does: the first value that settles it, and nothing of those that follow."""
        found: Known = not until
        for part in parts:
            found = self.value(part)
            if bool(found) is until:
                break
        return found

    def _call(self, node: ast.Call) -> Known:
        match node:
            case ast.Call(
                func=ast.Attribute(value=ast.Name(id="math"), attr=name), args=[one], keywords=[]
            ):
                return _MATH[name](_number(self.value(one)))
            case ast.Call(func=ast.Name(id="map"), args=[ast.Name(id=name), many], keywords=[]):
                return [self._functions[name](one) for one in _several(self.value(many))]
            # min(..., key=("raft", "brim", "skirt", "none").index)
            case ast.Call(
                func=ast.Name(id="max" | "min" as name),
                args=[many],
                keywords=[ast.keyword(arg="key", value=ast.Attribute(value=order, attr="index"))],
            ):
                ranks = _several(self.value(order))
                chosen = max if name == "max" else min
                return chosen(_several(self.value(many)), key=ranks.index)
            case ast.Call(func=ast.Name(id=name), args=args, keywords=[]):
                return self._functions[name](*map(self.value, args))
            case _:
                raise Unknown


def _number(value: Known) -> int | float:
    if not isinstance(value, (int, float)) or not abs(value) <= _LARGEST:
        raise Unknown
    return value


def _several(value: Known) -> list[Known]:
    if not isinstance(value, list) or len(value) > _LONGEST_LIST:
        raise Unknown
    return value
