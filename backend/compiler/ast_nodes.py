"""Abstract syntax tree nodes produced by the parser."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Union

from .diagnostics import Span


# ---------------------------------------------------------------- expressions
@dataclass
class Number:
    value: int
    span: Span


@dataclass
class Name:
    """An identifier: an object, a color or a function parameter."""
    value: str
    span: Span


@dataclass
class Negate:
    operand: "Expr"
    span: Span


@dataclass
class Binary:
    operator: str
    left: "Expr"
    right: "Expr"
    span: Span


Expr = Union[Number, Name, Negate, Binary]


@dataclass
class Point:
    x: Expr
    y: Expr


@dataclass
class Duration:
    amount: Expr
    unit: str        # SECOND, SECONDS or MS


# ----------------------------------------------------------------- statements
@dataclass
class Create:
    shape: str       # CIRCLE, RECTANGLE or TEXT
    name: Name
    position: Point
    span: Span
    sizes: list[Expr] = field(default_factory=list)   # radius | width, height | font size
    text: str = ""


@dataclass
class Color:
    target: Name
    color: Name
    span: Span


@dataclass
class Move:
    target: Name
    points: list[Point]        # one point: straight line, several: smooth path
    duration: Duration
    easing: str
    span: Span


@dataclass
class Rotate:
    target: Name
    degrees: Expr
    duration: Duration
    easing: str
    span: Span


@dataclass
class Scale:
    target: Name
    percent: Expr
    duration: Duration
    easing: str
    span: Span


@dataclass
class Wait:
    duration: Duration
    span: Span


@dataclass
class Repeat:
    count: Optional[Expr]
    body: list["Statement"]
    span: Span


@dataclass
class Track:
    body: list["Statement"]
    span: Span


@dataclass
class Parallel:
    body: list["Statement"]    # TRACK blocks or single actions
    span: Span


@dataclass
class Define:
    name: Name
    params: list[Name]
    body: list["Statement"]
    span: Span


@dataclass
class Call:
    name: Name
    args: list[Expr]
    span: Span


Statement = Union[Create, Color, Move, Rotate, Scale, Wait, Repeat, Track, Parallel, Define, Call]


# ------------------------------------------------------- printing / inspection
def expr_text(expr: Expr) -> str:
    """Turn an expression back into readable text (minimal parentheses)."""
    if isinstance(expr, Number):
        return str(expr.value)
    if isinstance(expr, Name):
        return expr.value
    if isinstance(expr, Negate):
        inner = expr_text(expr.operand)
        return f"-({inner})" if isinstance(expr.operand, Binary) else f"-{inner}"
    left, right = expr_text(expr.left), expr_text(expr.right)
    if expr.operator == "*" and isinstance(expr.left, Binary) and expr.left.operator != "*":
        left = f"({left})"
    if isinstance(expr.right, Binary) and (expr.operator == "*" or expr.right.operator != "*"):
        right = f"({right})"
    return f"{left} {expr.operator} {right}"


def _node(label: str, children: list[dict] = (), line: int = 0) -> dict:
    return {"label": label, "line": line, "children": list(children)}


def _expr_node(label: str, expr: Expr) -> dict:
    """A literal is a single leaf; a compound expression shows its operator tree."""
    if isinstance(expr, (Number, Name)) or (isinstance(expr, Negate) and isinstance(expr.operand, Number)):
        return _node(f"{label}: {expr_text(expr)}")
    return _node(label, [_operator_node(expr)])


def _operator_node(expr: Expr) -> dict:
    if isinstance(expr, Binary):
        return _node(expr.operator, [_operator_node(expr.left), _operator_node(expr.right)])
    if isinstance(expr, Negate):
        return _node("negate", [_operator_node(expr.operand)])
    return _node(expr_text(expr))


def _point_node(label: str, point: Point) -> dict:
    return _node(label, [_expr_node("x", point.x), _expr_node("y", point.y)])


def _duration_node(duration: Duration) -> dict:
    unit = "ms" if duration.unit == "MS" else "s"
    if isinstance(duration.amount, (Number, Name)):
        return _node(f"duration: {expr_text(duration.amount)} {unit}")
    return _node(f"duration ({unit})", [_operator_node(duration.amount)])


def _timed(node) -> list[dict]:
    extra = [] if node.easing == "LINEAR" else [_node(f"easing: {node.easing}")]
    return [_duration_node(node.duration), *extra]


def to_tree(node: Statement) -> dict:
    """Convert a statement to the {label, children} tree drawn by the editor."""
    line = node.span.line
    if isinstance(node, Create):
        size_labels = {"CIRCLE": ["radius"], "RECTANGLE": ["width", "height"], "TEXT": ["size"]}
        children = [_node(f"object: {node.name.value}"), _point_node("position", node.position)]
        children += [_expr_node(lbl, e) for lbl, e in zip(size_labels[node.shape], node.sizes)]
        if node.shape == "TEXT":
            children.append(_node(f'value: "{node.text}"'))
        return _node(f"CREATE {node.shape}", children, line)
    if isinstance(node, Color):
        return _node("COLOR", [_node(f"object: {node.target.value}"), _node(f"color: {node.color.value}")], line)
    if isinstance(node, Move):
        target = _node(f"object: {node.target.value}")
        if len(node.points) == 1:
            where = _point_node("target", node.points[0])
        else:
            where = _node("path", [_point_node(f"point {i}", p) for i, p in enumerate(node.points, 1)])
        return _node("MOVE", [target, where, *_timed(node)], line)
    if isinstance(node, Rotate):
        return _node("ROTATE", [_node(f"object: {node.target.value}"), _expr_node("degrees", node.degrees), *_timed(node)], line)
    if isinstance(node, Scale):
        return _node("SCALE", [_node(f"object: {node.target.value}"), _expr_node("percent", node.percent), *_timed(node)], line)
    if isinstance(node, Wait):
        return _node("WAIT", [_duration_node(node.duration)], line)
    if isinstance(node, Call):
        return _node(f"CALL {node.name.value}", [_expr_node(f"argument {i}", a) for i, a in enumerate(node.args, 1)], line)

    body = _node("body", [to_tree(child) for child in node.body])
    if isinstance(node, Repeat):
        return _node("REPEAT", [_expr_node("count", node.count), body], line)
    if isinstance(node, Define):
        params = [_node(f"parameter: {p.value}") for p in node.params]
        return _node(f"DEFINE {node.name.value}", [*params, body], line)
    return _node("PARALLEL" if isinstance(node, Parallel) else "TRACK", body["children"], line)
