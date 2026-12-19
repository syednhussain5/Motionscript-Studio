"""Phase 3 - Semantic analysis: checks meaning and resolves names to numbers.

Input is the AST. Output is a list of `Checked` operations in which every
object name is an ID, every color is a palette ID and every expression has been
folded to an integer. Function calls are expanded in place (inlining), so the
later phases never see names or functions.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import ast_nodes as ast
from . import limits
from .diagnostics import Diagnostic, Span

MAX_REPORTED = 50


@dataclass
class Checked:
    """A validated operation; `args` holds plain integers only."""
    op: str
    args: list[int]
    span: Span
    text: str = ""
    easing: str = "LINEAR"
    body: list["Checked"] = field(default_factory=list)


@dataclass
class Symbol:
    name: str
    id: int
    type: str
    initial: dict
    line: int

    def to_dict(self) -> dict:
        return {"name": self.name, "id": self.id, "type": self.type, "line": self.line,
                "initial": "; ".join(f"{k}={v}" for k, v in self.initial.items())}


class _SemanticError(Exception):
    """Internal signal: abandon the current statement."""


class _TooLarge(Exception):
    """Internal signal: stop the whole analysis."""


class SemanticAnalyzer:
    def __init__(self):
        self.diagnostics: list[Diagnostic] = []
        self.symbols: dict[str, Symbol] = {}
        self.palette: list[tuple[int, int, int]] = []
        self.functions: dict[str, ast.Define] = {}
        self.called: set[str] = set()
        self.folds: dict[tuple, dict] = {}       # constant-folding log for the inspector
        self.instructions = 1                    # END is always emitted
        # Context of the statement being checked.
        self.loop = False
        self.parallel = False
        self.call_stack: list[ast.Call] = []
        self.scope: dict[str, int | ast.Name] = {}   # parameter -> value or object/color name
        self.handlers = {
            ast.Create: self.create, ast.Color: self.color, ast.Move: self.move,
            ast.Rotate: self.rotate, ast.Scale: self.scale, ast.Wait: self.wait,
            ast.Repeat: self.repeat, ast.Parallel: self.parallel_block,
            ast.Track: self.stray_track, ast.Define: self.stray_define, ast.Call: self.call,
        }

    # ------------------------------------------------------------ entry point
    def analyze(self, program: list[ast.Statement]) -> list[Checked]:
        for node in program:
            if isinstance(node, ast.Define):
                self.declare_function(node)
        try:
            checked = self.statements([n for n in program if not isinstance(n, ast.Define)])
            if not self.diagnostics:
                self.check_playback(checked, program)
        except _TooLarge:
            return []
        for name, node in self.functions.items():
            if name not in self.called:
                self.diagnostics.append(Diagnostic(
                    "semantic", f"function '{name}' is never called, so its body was not checked",
                    node.name.span, "warning"))
        return checked

    # ---------------------------------------------------------------- helpers
    def fail(self, message: str, span: Span) -> _SemanticError:
        note = "".join(f"in function '{c.name.value}' called at line {c.span.line}\n"
                       for c in reversed(self.call_stack)).rstrip()
        diagnostic = Diagnostic("semantic", message, span, note=note)
        if diagnostic not in self.diagnostics:
            self.diagnostics.append(diagnostic)
        if len(self.diagnostics) >= MAX_REPORTED:
            raise _TooLarge()
        return _SemanticError()

    def count(self, span: Span, amount: int = 1) -> None:
        self.instructions += amount
        if self.instructions > limits.MAX_INSTRUCTIONS:
            self.fail(f"program needs more than {limits.MAX_INSTRUCTIONS} instructions", span)
            raise _TooLarge()

    def statements(self, nodes: list[ast.Statement]) -> list[Checked]:
        result = []
        for node in nodes:
            try:
                result += self.handlers[type(node)](node)
            except _SemanticError:
                pass                             # already reported; check the next one
        return result

    def emit(self, op: str, args: list[int], node, **extra) -> list[Checked]:
        self.count(node.span, 2 if extra.get("easing", "LINEAR") != "LINEAR" else 1)
        return [Checked(op, args, node.span, **extra)]

    # ------------------------------------------------- names and expressions
    def resolve(self, name: ast.Name) -> int | ast.Name:
        """Replace a parameter by the argument it was called with."""
        return self.scope.get(name.value, name)

    def object_id(self, name: ast.Name) -> int:
        actual = self.resolve(name)
        if isinstance(actual, int):
            raise self.fail(f"parameter '{name.value}' is a number here, expected an object", name.span)
        if actual.value not in self.symbols:
            raise self.fail(f"undefined object '{actual.value}'", actual.span)
        return self.symbols[actual.value].id

    def color_id(self, name: ast.Name) -> int:
        actual = self.resolve(name)
        rgb = None if isinstance(actual, int) else limits.COLORS.get(actual.value)
        if rgb is None:
            shown, span = (actual, name.span) if isinstance(actual, int) else (actual.value, actual.span)
            raise self.fail(f"unknown color '{shown}'", span)
        if rgb not in self.palette:
            if len(self.palette) >= limits.MAX_PALETTE:
                raise self.fail(f"more than {limits.MAX_PALETTE} colors", name.span)
            self.palette.append(rgb)
        return self.palette.index(rgb)

    def evaluate(self, expr: ast.Expr) -> int:
        if isinstance(expr, ast.Number):
            return expr.value
        if isinstance(expr, ast.Negate):
            return -self.evaluate(expr.operand)
        if isinstance(expr, ast.Name):
            value = self.resolve(expr)
            if not isinstance(value, int):
                raise self.fail(f"'{value.value}' is not a number", value.span)
            return value
        left, right = self.evaluate(expr.left), self.evaluate(expr.right)
        return {"+": left + right, "-": left - right, "*": left * right}[expr.operator]

    def number(self, expr: ast.Expr, bounds: tuple[int, int], what: str, scale: int = 1, unit: str = "") -> int:
        """Constant folding: evaluate an expression now and range-check it."""
        value = self.evaluate(expr)
        literal = expr.operand if isinstance(expr, ast.Negate) else expr
        if not isinstance(literal, ast.Number):
            key = (expr.span, value)
            self.folds[key] = {"line": expr.span.line, "before": ast.expr_text(expr), "after": str(value)}
        low, high = bounds
        if not low <= value * scale <= high:
            shown = str(value * scale) if abs(value) < 10**12 else "a much larger number"
            raise self.fail(f"{what} must be between {low} and {high}{unit}, got {shown}{unit}", expr.span)
        return value * scale

    def point(self, point: ast.Point) -> list[int]:
        return [self.number(point.x, limits.INT16, "x coordinate"),
                self.number(point.y, limits.INT16, "y coordinate")]

    def milliseconds(self, duration: ast.Duration) -> int:
        return self.number(duration.amount, limits.UINT16, "duration",
                           1 if duration.unit == "MS" else 1000, " ms")

    # ------------------------------------------------------------- statements
    def create(self, node: ast.Create) -> list[Checked]:
        if self.call_stack or self.loop or self.parallel:
            raise self.fail("CREATE is not allowed inside a block", node.span)
        name = node.name
        if name.value in self.symbols:
            first = self.symbols[name.value].line
            raise self.fail(f"object '{name.value}' was already created on line {first}", name.span)
        if len(self.symbols) >= limits.MAX_OBJECTS:
            raise self.fail(f"more than {limits.MAX_OBJECTS} objects", name.span)

        object_id = len(self.symbols) + 1
        # Declare the object first: one bad number must not cause a second,
        # misleading "undefined object" error on every later line.
        symbol = Symbol(name.value, object_id, node.shape.capitalize(), {}, node.span.line)
        self.symbols[name.value] = symbol
        x, y = self.point(node.position)
        labels = {"CIRCLE": ["radius"], "RECTANGLE": ["width", "height"], "TEXT": ["size"]}[node.shape]
        bounds = limits.TEXT_SIZE if node.shape == "TEXT" else limits.UINT16
        sizes = [self.number(e, bounds, label) for label, e in zip(labels, node.sizes)]
        if len(node.text.encode("utf-8")) > limits.MAX_TEXT_BYTES:
            raise self.fail(f"text is longer than {limits.MAX_TEXT_BYTES} bytes", node.span)
        symbol.initial = {"x": x, "y": y, **dict(zip(labels, sizes))}
        if node.shape == "TEXT":
            symbol.initial["value"] = f'"{node.text}"'
        return self.emit(f"CREATE_{node.shape}", [object_id, x, y, *sizes], node, text=node.text)

    def color(self, node: ast.Color) -> list[Checked]:
        return self.emit("SET_COLOR", [self.object_id(node.target), self.color_id(node.color)], node)

    def move(self, node: ast.Move) -> list[Checked]:
        target = self.object_id(node.target)
        if len(node.points) > limits.MAX_PATH_POINTS:
            raise self.fail(f"a path can have at most {limits.MAX_PATH_POINTS} points", node.span)
        coordinates = [value for point in node.points for value in self.point(point)]
        time = self.milliseconds(node.duration)
        if len(node.points) == 1:
            return self.emit("MOVE", [target, *coordinates, time], node, easing=node.easing)
        return self.emit("MOVE_PATH", [target, time, *coordinates], node, easing=node.easing)

    def rotate(self, node: ast.Rotate) -> list[Checked]:
        target = self.object_id(node.target)
        degrees = self.number(node.degrees, limits.INT16, "rotation")
        return self.emit("ROTATE", [target, degrees, self.milliseconds(node.duration)], node, easing=node.easing)

    def scale(self, node: ast.Scale) -> list[Checked]:
        target = self.object_id(node.target)
        percent = self.number(node.percent, limits.SCALE_PERCENT, "scale", unit=" percent")
        return self.emit("SCALE", [target, percent, self.milliseconds(node.duration)], node, easing=node.easing)

    def wait(self, node: ast.Wait) -> list[Checked]:
        return self.emit("WAIT", [self.milliseconds(node.duration)], node)

    def repeat(self, node: ast.Repeat) -> list[Checked]:
        if self.loop:
            raise self.fail("nested REPEAT is not allowed", node.span)
        count = self.number(node.count, (1, limits.MAX_LOOP_COUNT), "repeat count")
        self.count(node.span, 2)
        self.loop = True
        try:
            return [Checked("LOOP", [count], node.span, body=self.statements(node.body))]
        finally:
            self.loop = False

    def parallel_block(self, node: ast.Parallel) -> list[Checked]:
        if self.parallel:
            raise self.fail("nested PARALLEL is not allowed", node.span)
        self.count(node.span, 2 + len(node.body))
        self.parallel = True
        try:
            tracks = []
            for child in node.body:
                # A single action written directly in PARALLEL is its own track.
                body = child.body if isinstance(child, ast.Track) else [child]
                tracks.append(Checked("TRACK", [], child.span, body=self.statements(body)))
            self.check_conflicts(tracks)
            return [Checked("PARALLEL", [], node.span, body=tracks)]
        finally:
            self.parallel = False

    def check_conflicts(self, tracks: list[Checked]) -> None:
        """Two tracks must not animate the same property of the same object."""
        properties = {"MOVE": "position", "MOVE_PATH": "position", "ROTATE": "rotation",
                      "SCALE": "scale", "SET_COLOR": "color"}
        names = {symbol.id: symbol.name for symbol in self.symbols.values()}
        owner: dict[tuple[int, str], int] = {}

        def visit(operations: list[Checked], track: int) -> None:
            for operation in operations:
                visit(operation.body, track)
                if operation.op in properties:
                    key = (operation.args[0], properties[operation.op])
                    if owner.setdefault(key, track) != track:
                        self.fail(f"the {key[1]} of '{names[key[0]]}' is changed by two parallel tracks",
                                  operation.span)

        for number, track in enumerate(tracks):
            visit(track.body, number)

    def stray_track(self, node: ast.Track) -> list[Checked]:
        raise self.fail("TRACK is only allowed directly inside PARALLEL", node.span)

    # -------------------------------------------------------------- functions
    def declare_function(self, node: ast.Define) -> None:
        if node.name.value in self.functions:
            self.fail(f"function '{node.name.value}' is already defined", node.name.span)
            return
        seen = set()
        for param in node.params:
            if param.value in seen:
                self.fail(f"duplicate parameter '{param.value}'", param.span)
            seen.add(param.value)
        self.functions[node.name.value] = node

    def stray_define(self, node: ast.Define) -> list[Checked]:
        raise self.fail("DEFINE is not allowed inside a block", node.span)

    def call(self, node: ast.Call) -> list[Checked]:
        name = node.name.value
        function = self.functions.get(name)
        if function is None:
            raise self.fail(f"undefined function '{name}'", node.name.span)
        self.called.add(name)
        if any(active.name.value == name for active in self.call_stack):
            raise self.fail(f"function '{name}' cannot call itself", node.name.span)
        if len(node.args) != len(function.params):
            raise self.fail(f"function '{name}' expects {len(function.params)} argument(s), "
                            f"got {len(node.args)}", node.span)
        self.count(node.span)
        arguments = {param.value: self.resolve(arg) if isinstance(arg, ast.Name) else self.evaluate(arg)
                     for param, arg in zip(function.params, node.args)}
        outer_scope, self.scope = self.scope, arguments
        self.call_stack.append(node)
        try:
            return self.statements(function.body)
        finally:
            self.call_stack.pop()
            self.scope = outer_scope

    # -------------------------------------------------------- resource limits
    def check_playback(self, checked: list[Checked], program: list[ast.Statement]) -> None:
        duration, steps = measure(checked)
        span = program[0].span if program else Span(1, 1)
        if duration > limits.MAX_PLAYBACK_MS:
            self.fail(f"animation lasts {duration / 1000:g} s; the limit is {limits.MAX_PLAYBACK_MS // 1000} s", span)
        if steps > limits.MAX_STEPS:
            self.fail(f"animation executes {steps} instructions; the limit is {limits.MAX_STEPS}", span)


def measure(operations: list[Checked]) -> tuple[int, int]:
    """Return (duration in ms, instructions executed), including loop iterations."""
    duration = steps = 0
    for operation in operations:
        steps += 1
        if operation.op == "LOOP":
            inner_time, inner_steps = measure(operation.body)
            duration += operation.args[0] * inner_time
            steps += operation.args[0] * (inner_steps + 1)
        elif operation.op == "PARALLEL":
            tracks = [measure(track.body) for track in operation.body]
            duration += max((time for time, _ in tracks), default=0)
            steps += sum(count for _, count in tracks)
        elif operation.op == "MOVE_PATH":
            duration += operation.args[1]
        elif operation.op in ("MOVE", "ROTATE", "SCALE", "WAIT"):
            duration += operation.args[-1]
    return duration, steps
