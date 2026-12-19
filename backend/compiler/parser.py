"""Phase 2 - Syntax analysis: a handwritten recursive-descent parser.

There is one method per grammar rule. When a statement contains a syntax error
the parser records it, skips to the next line and carries on ("panic mode"),
so one compilation can report several mistakes.

    program    = { statement newline } [ statement ] ;
    statement  = create | define | action | repeat | parallel ;
    create     = "CREATE" ( circle | rectangle | text ) ;
    circle     = "CIRCLE" id "AT" point "RADIUS" expr ;
    rectangle  = "RECTANGLE" id "AT" point "SIZE" point ;
    text       = "TEXT" id "AT" point "SIZE" expr "VALUE" string ;
    action     = color | move | rotate | scale | wait | call ;
    color      = "COLOR" id colorName ;
    move       = "MOVE" id ( "TO" point | "THROUGH" point { "," point } ) timing ;
    rotate     = "ROTATE" id "BY" expr "DEGREES" timing ;
    scale      = "SCALE" id "TO" expr "PERCENT" timing ;
    wait       = "WAIT" duration ;
    timing     = "IN" duration [ "EASE" ( "LINEAR" | "IN" | "OUT" | "INOUT" ) ] ;
    repeat     = "REPEAT" expr "TIMES" newline { action newline } "END" ;
    parallel   = "PARALLEL" newline { ( track | action ) newline } "END" ;
    track      = "TRACK" newline { ( action | repeat ) newline } "END" ;
    define     = "DEFINE" id "(" [ id { "," id } ] ")" newline { action newline } "END" ;
    call       = "CALL" id "(" [ expr { "," expr } ] ")" ;
    point      = "(" expr "," expr ")" ;
    duration   = expr ( "SECOND" | "SECONDS" | "MS" ) ;
    expr       = term { ( "+" | "-" ) term } ;
    term       = atom { "*" atom } ;
    atom       = integer | id | "-" atom | "(" expr ")" ;

Block bodies are parsed permissively; the semantic phase rejects statements in
the wrong place, which gives clearer messages ("nested REPEAT is not allowed").
"""
from __future__ import annotations

from . import ast_nodes as ast
from .diagnostics import Diagnostic, Span
from .lexer import Token

MAX_EXPRESSION_SIZE = 100
MAX_BLOCK_DEPTH = 20
MAX_ERRORS = 50


class _SyntaxError(Exception):
    """Internal signal: abandon the current statement."""


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.index = 0
        self.errors: list[Diagnostic] = []
        self.expression_size = 0
        self.depth = 0
        self.statements = {
            "CREATE": self.create, "COLOR": self.color, "MOVE": self.move,
            "ROTATE": self.rotate, "SCALE": self.scale, "WAIT": self.wait,
            "REPEAT": self.repeat, "PARALLEL": self.parallel, "TRACK": self.track,
            "DEFINE": self.define, "CALL": self.call,
        }

    # -------------------------------------------------------- token utilities
    @property
    def current(self) -> Token:
        return self.tokens[self.index]

    def advance(self) -> Token:
        token = self.current
        if token.kind != "eof":
            self.index += 1
        return token

    def at(self, *values: str) -> bool:
        """Is the current token one of these keywords, units or symbols?"""
        return self.current.kind in ("keyword", "unit", "operator", "punctuation") and self.current.value in values

    def accept(self, *values: str) -> Token | None:
        return self.advance() if self.at(*values) else None

    def expect(self, *values: str) -> Token:
        if self.at(*values):
            return self.advance()
        raise self.error("expected " + " or ".join(v if v.isalpha() else f"'{v}'" for v in values))

    def expect_kind(self, kind: str, description: str) -> Token:
        if self.current.kind == kind:
            return self.advance()
        hint = f" ('{self.current.lexeme}' is a reserved word)" if kind == "identifier" and self.current.kind in ("keyword", "unit") else ""
        raise self.error(f"expected {description}{hint}")

    def error(self, message: str) -> _SyntaxError:
        token = self.current
        found = {"newline": "end of line", "eof": "end of file"}.get(token.kind, f"'{token.lexeme}'")
        self.report(f"{message}, found {found}", token.span)
        return _SyntaxError()

    def report(self, message: str, span: Span) -> None:
        if len(self.errors) < MAX_ERRORS:
            self.errors.append(Diagnostic("syntax", message, span))

    def skip_line(self) -> None:
        while self.current.kind not in ("newline", "eof"):
            self.advance()

    def skip_newlines(self) -> None:
        while self.current.kind == "newline":
            self.advance()

    def end_of_line(self) -> None:
        if self.current.kind not in ("newline", "eof"):
            raise self.error("expected end of line")

    # ------------------------------------------------------------- statements
    def program(self) -> list[ast.Statement]:
        statements = []
        while True:
            statements += self.statement_list()
            if self.current.kind == "eof":
                return statements
            self.report("END without a matching block", self.current.span)
            self.skip_line()

    def statement_list(self) -> list[ast.Statement]:
        """Parse statements until END or the end of the file."""
        statements = []
        self.skip_newlines()
        while self.current.kind != "eof" and not self.at("END"):
            try:
                statements.append(self.statement())
                self.end_of_line()
            except _SyntaxError:
                self.skip_line()
            self.skip_newlines()
        return statements

    def statement(self) -> ast.Statement:
        token = self.current
        rule = self.statements.get(token.value) if token.kind == "keyword" else None
        if rule is None:
            raise self.error("expected a statement such as CREATE, COLOR, MOVE, WAIT or REPEAT")
        self.advance()
        return rule(token.span)

    def create(self, span: Span) -> ast.Create:
        shape = self.expect("CIRCLE", "RECTANGLE", "TEXT").value
        name = self.identifier("an object name")
        self.expect("AT")
        position = self.point()
        if shape == "CIRCLE":
            self.expect("RADIUS")
            return ast.Create(shape, name, position, span, [self.expression()])
        self.expect("SIZE")
        if shape == "RECTANGLE":
            size = self.point()
            return ast.Create(shape, name, position, span, [size.x, size.y])
        size = self.expression()
        self.expect("VALUE")
        text = self.expect_kind("string", "text in double quotes").value
        return ast.Create(shape, name, position, span, [size], text)

    def color(self, span: Span) -> ast.Color:
        return ast.Color(self.identifier("an object name"), self.identifier("a color name"), span)

    def move(self, span: Span) -> ast.Move:
        target = self.identifier("an object name")
        points = []
        if self.expect("TO", "THROUGH").value == "TO":
            points.append(self.point())
        else:
            points.append(self.point())
            while self.accept(","):
                points.append(self.point())
            if len(points) < 2:
                raise self.error("expected ',' and another point (a path needs at least two)")
        return ast.Move(target, points, *self.timing(), span)

    def rotate(self, span: Span) -> ast.Rotate:
        target = self.identifier("an object name")
        self.expect("BY")
        degrees = self.expression()
        self.expect("DEGREES")
        return ast.Rotate(target, degrees, *self.timing(), span)

    def scale(self, span: Span) -> ast.Scale:
        target = self.identifier("an object name")
        self.expect("TO")
        percent = self.expression()
        self.expect("PERCENT")
        return ast.Scale(target, percent, *self.timing(), span)

    def wait(self, span: Span) -> ast.Wait:
        return ast.Wait(self.duration(), span)

    def call(self, span: Span) -> ast.Call:
        name = self.identifier("a function name")
        return ast.Call(name, self.comma_list(self.expression), span)

    def repeat(self, span: Span) -> ast.Repeat:
        def header():
            count = self.expression()
            self.expect("TIMES")
            return count
        count, body = self.block("REPEAT", span, header)
        return ast.Repeat(count, body, span)

    def parallel(self, span: Span) -> ast.Parallel:
        return ast.Parallel(self.block("PARALLEL", span)[1], span)

    def track(self, span: Span) -> ast.Track:
        return ast.Track(self.block("TRACK", span)[1], span)

    def define(self, span: Span) -> ast.Define:
        def header():
            name = self.identifier("a function name")
            return name, self.comma_list(lambda: self.identifier("a parameter name"))
        signature, body = self.block("DEFINE", span, header)
        name, params = signature or (ast.Name("?", span), [])
        return ast.Define(name, params, body, span)

    def block(self, keyword: str, span: Span, header=None):
        """Parse `header newline { statement newline } END`.

        The body is still parsed when the header is wrong, otherwise its END
        would be reported as a second, misleading error.
        """
        self.depth += 1
        if self.depth > MAX_BLOCK_DEPTH:
            self.report("blocks are nested too deeply", span)
            self.index = len(self.tokens) - 1
        result = None
        try:
            result = header() if header else None
            self.end_of_line()
        except _SyntaxError:
            self.skip_line()
        body = self.statement_list()
        self.depth -= 1
        if not self.accept("END"):
            self.report(f"{keyword} block is missing its END", span)
            raise _SyntaxError()
        return result, body

    # ----------------------------------------------------- parts of statements
    def identifier(self, description: str) -> ast.Name:
        token = self.expect_kind("identifier", description)
        return ast.Name(token.value, token.span)

    def comma_list(self, rule) -> list:
        items = []
        self.expect("(")
        if not self.at(")"):
            items.append(rule())
            while self.accept(","):
                items.append(rule())
        self.expect(")")
        return items

    def point(self) -> ast.Point:
        self.expect("(")
        x = self.expression()
        self.expect(",")
        y = self.expression()
        self.expect(")")
        return ast.Point(x, y)

    def duration(self) -> ast.Duration:
        amount = self.expression()
        return ast.Duration(amount, self.expect("SECOND", "SECONDS", "MS").value)

    def timing(self) -> tuple[ast.Duration, str]:
        self.expect("IN")
        duration = self.duration()
        easing = self.expect("LINEAR", "IN", "OUT", "INOUT").value if self.accept("EASE") else "LINEAR"
        return duration, easing

    # ------------------------------------------------------------ expressions
    def expression(self) -> ast.Expr:
        self.expression_size = 0
        return self.sum()

    def sum(self) -> ast.Expr:
        left = self.term()
        while self.at("+", "-"):
            operator = self.advance().value
            left = self.binary(operator, left, self.term())
        return left

    def term(self) -> ast.Expr:
        left = self.atom()
        while self.accept("*"):
            left = self.binary("*", left, self.atom())
        return left

    def atom(self) -> ast.Expr:
        self.expression_size += 1
        if self.expression_size > MAX_EXPRESSION_SIZE:
            raise self.error("expression is too long")
        token = self.current
        if token.kind == "integer":
            self.advance()
            return ast.Number(token.value, token.span)
        if token.kind == "identifier":
            self.advance()
            return ast.Name(token.value, token.span)
        if self.accept("-"):
            operand = self.atom()
            return ast.Negate(operand, _join(token.span, operand.span))
        if self.accept("("):
            inner = self.sum()
            self.expect(")")
            return inner
        raise self.error("expected a number")

    @staticmethod
    def binary(operator: str, left: ast.Expr, right: ast.Expr) -> ast.Binary:
        return ast.Binary(operator, left, right, _join(left.span, right.span))


def _join(first: Span, last: Span) -> Span:
    """Expressions never cross a line, so a joined span is one range of columns."""
    return Span(first.line, first.column, last.column + last.length - first.column)


def parse(tokens: list[Token]) -> tuple[list[ast.Statement], list[Diagnostic]]:
    parser = Parser(tokens)
    return parser.program(), parser.errors
