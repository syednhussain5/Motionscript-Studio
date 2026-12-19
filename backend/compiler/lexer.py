"""Phase 1 - Lexical analysis: source text -> token stream with positions."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .diagnostics import Diagnostic, Span

# Keywords of the version 1 language, followed by those added by version 2.
KEYWORDS = {
    "CREATE", "CIRCLE", "AT", "RADIUS", "COLOR", "MOVE", "TO", "IN", "WAIT",
    "REPEAT", "TIMES", "END",
    "RECTANGLE", "TEXT", "SIZE", "VALUE", "ROTATE", "BY", "SCALE", "DEGREES",
    "PERCENT", "EASE", "OUT", "INOUT", "LINEAR", "THROUGH", "PARALLEL",
    "TRACK", "DEFINE", "CALL",
}
TIME_UNITS = {"SECOND", "SECONDS", "MS"}

MAX_INTEGER_DIGITS = 9

# One alternative per token category; the first one that matches wins.
TOKEN_PATTERN = re.compile(
    r"""
    (?P<space>[ \t]+)
  | (?P<comment>\#[^\n]*)
  | (?P<newline>\n)
  | (?P<integer>[0-9]+)
  | (?P<word>[A-Za-z][A-Za-z0-9_]*)
  | (?P<string>"[^"\n]*")
  | (?P<operator>[+\-*])
  | (?P<punctuation>[(),])
    """,
    re.VERBOSE,
)


@dataclass(frozen=True)
class Token:
    kind: str     # keyword, identifier, integer, unit, string, operator, punctuation, newline, eof
    lexeme: str   # text exactly as written
    value: object # normalised value: upper-case word, int or str
    span: Span

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "lexeme": "\\n" if self.kind == "newline" else self.lexeme,
            "line": self.span.line,
            "column": self.span.column,
            "length": self.span.length,
        }


def tokenize(source: str) -> tuple[list[Token], list[Diagnostic]]:
    """Scan the whole source. Bad characters are reported and skipped."""
    tokens: list[Token] = []
    errors: list[Diagnostic] = []
    pos, line, line_start = 0, 1, 0

    while pos < len(source):
        match = TOKEN_PATTERN.match(source, pos)
        if match is None:
            span = Span(line, pos - line_start + 1)
            errors.append(Diagnostic("lexical", _bad_character(source, pos), span))
            pos = _after_bad_character(source, pos)
            continue

        category, text = match.lastgroup, match.group()
        span = Span(line, pos - line_start + 1, len(text))
        pos = match.end()

        if category in ("space", "comment"):
            continue
        if category == "newline":
            tokens.append(Token("newline", text, "\n", span))
            line += 1
            line_start = pos
        elif category == "integer":
            if len(text) > MAX_INTEGER_DIGITS:
                errors.append(Diagnostic("lexical", f"integer '{text[:12]}...' is too large", span))
                text = "0"
            tokens.append(Token("integer", text, int(text), span))
        elif category == "word":
            word = text.upper()              # the language is not case sensitive
            kind = "keyword" if word in KEYWORDS else "unit" if word in TIME_UNITS else "identifier"
            tokens.append(Token(kind, text, word, span))
        elif category == "string":
            tokens.append(Token("string", text, text[1:-1], span))
        else:
            tokens.append(Token(category, text, text, span))

    tokens.append(Token("eof", "", None, Span(line, pos - line_start + 1)))
    return tokens, errors


def _bad_character(source: str, pos: int) -> str:
    char = source[pos]
    if char == '"':
        return "text is missing its closing quote"
    if char == "." and pos > 0 and source[pos - 1].isdigit():
        return "decimal numbers are not supported; use MS for fractions of a second"
    return f"unexpected character {char!r}"


def _after_bad_character(source: str, pos: int) -> int:
    """Skip enough text that one mistake does not produce several errors."""
    if source[pos] == '"':
        end = source.find("\n", pos)
        return len(source) if end < 0 else end
    if source[pos] == ".":
        return re.compile(r"\.[0-9]*").match(source, pos).end()
    return pos + 1
