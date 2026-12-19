"""Compiler diagnostics: every error keeps the line and column it came from."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Span:
    """A position in the source text. Lines and columns start at 1."""
    line: int
    column: int
    length: int = 1


@dataclass
class Diagnostic:
    phase: str               # "lexical", "syntax" or "semantic"
    message: str
    span: Span
    severity: str = "error"  # "error" or "warning"
    note: str = ""

    def to_dict(self, source_lines: list[str]) -> dict:
        return {
            "phase": self.phase,
            "severity": self.severity,
            "message": self.message,
            "note": self.note,
            "line": self.span.line,
            "column": self.span.column,
            "length": self.span.length,
            "text": self.format(source_lines),
        }

    def format(self, source_lines: list[str]) -> str:
        """Render the message, the offending line and a caret marker below it."""
        line_no = self.span.line
        text = source_lines[line_no - 1] if line_no <= len(source_lines) else ""
        # Keep tabs so that the carets line up with the source line above them.
        pad = "".join("\t" if ch == "\t" else " " for ch in text[: self.span.column - 1])
        pad = pad.ljust(self.span.column - 1)
        carets = "^" * max(1, self.span.length)
        out = f"Line {line_no}, column {self.span.column}: {self.message}\n{text}\n{pad}{carets}"
        return f"{out}\n{self.note}" if self.note else out
