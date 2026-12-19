"""Runs the compiler phases in order and collects the result of each one."""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
from time import perf_counter

from . import ast_nodes, codegen, ir, limits, optimizer
from .codegen import HEADER
from .diagnostics import Diagnostic, Span
from .ir import Instruction
from .lexer import Token, tokenize
from .parser import parse
from .semantic import SemanticAnalyzer, Symbol


@dataclass
class CompileResult:
    source: str
    diagnostics: list[Diagnostic] = field(default_factory=list)
    tokens: list[Token] = field(default_factory=list)
    ast: list = field(default_factory=list)
    symbols: list[Symbol] = field(default_factory=list)
    palette: list[tuple[int, int, int]] = field(default_factory=list)
    folds: list[dict] = field(default_factory=list)
    ir: list[Instruction] = field(default_factory=list)
    optimized_ir: list[Instruction] = field(default_factory=list)
    optimizations: list[dict] = field(default_factory=list)
    binary: bytes | None = None               # None whenever the program is rejected
    unoptimized_binary: bytes | None = None
    source_map: list[dict] = field(default_factory=list)
    timings: dict[str, float] = field(default_factory=dict)   # phase -> milliseconds

    @property
    def ok(self) -> bool:
        return self.binary is not None

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "error"]

    def error_report(self) -> str:
        lines = self.source.split("\n")
        return "\n\n".join(f"{d.phase.upper()} {d.severity.upper()}\n{d.format(lines)}" for d in self.diagnostics)

    def metrics(self) -> dict:
        overhead = HEADER.size + 3 * len(self.palette)
        unoptimized_palette = int.from_bytes(self.unoptimized_binary[10:12], "little")
        return {
            "source_bytes": len(self.source.rstrip("\n").encode("utf-8")),
            "unoptimized_payload": len(self.unoptimized_binary) - HEADER.size - 3 * unoptimized_palette,
            "payload": len(self.binary) - overhead,
            "header": HEADER.size,
            "palette": 3 * len(self.palette),
            "file_bytes": len(self.binary),
            "ir_count": len(self.ir),
            "optimized_ir_count": len(self.optimized_ir),
            "compile_ms": sum(self.timings.values()),
        }

    def to_dict(self) -> dict:
        """JSON form used by the editor; one entry per inspector tab."""
        lines = self.source.split("\n")
        return {
            "ok": self.ok,
            "diagnostics": [d.to_dict(lines) for d in self.diagnostics],
            "tokens": [t.to_dict() for t in self.tokens if t.kind != "eof"],
            "ast": [ast_nodes.to_tree(node) for node in self.ast],
            "symbols": [s.to_dict() for s in self.symbols],
            "palette": [list(rgb) for rgb in self.palette],
            "folds": self.folds,
            "ir": [i.to_dict() for i in self.ir],
            "optimized_ir": [i.to_dict() for i in self.optimized_ir],
            "optimizations": self.optimizations,
            "source_map": self.source_map,
            "timings": self.timings,
            "metrics": self.metrics() if self.ok else None,
            "binary": _base64(self.binary),
            "unoptimized_binary": _base64(self.unoptimized_binary),
        }


def _base64(data: bytes | None) -> str | None:
    return base64.b64encode(data).decode("ascii") if data is not None else None


def normalize(source: str) -> str:
    """Use LF newlines and valid Unicode so that positions and byte counts are stable."""
    source = source.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    return source.encode("utf-8", "replace").decode("utf-8")


def compile_source(source: str, width: int = 320, height: int = 250) -> CompileResult:
    result = CompileResult(normalize(source))

    def timed(phase: str, action, *args):
        start = perf_counter()
        value = action(*args)
        result.timings[phase] = result.timings.get(phase, 0.0) + (perf_counter() - start) * 1000
        return value

    low, high = limits.CANVAS_SIZE
    if not (low <= width <= high and low <= height <= high):
        raise ValueError(f"canvas width and height must be between {low} and {high}")
    if len(result.source) > limits.MAX_SOURCE_CHARS:
        result.diagnostics.append(Diagnostic("lexical", "source file is too large", Span(1, 1)))
        return result

    result.tokens, lexical_errors = timed("lexer", tokenize, result.source)
    result.ast, syntax_errors = timed("parser", parse, result.tokens)
    result.diagnostics = sorted(lexical_errors + syntax_errors, key=lambda d: (d.span.line, d.span.column))
    if result.errors:
        return result

    analyzer = SemanticAnalyzer()
    checked = timed("semantic", analyzer.analyze, result.ast)
    result.symbols = list(analyzer.symbols.values())
    result.palette = analyzer.palette
    result.folds = list(analyzer.folds.values())
    result.diagnostics += sorted(analyzer.diagnostics, key=lambda d: (d.span.line, d.span.column))
    if result.errors:
        return result

    last_line = result.source.rstrip("\n").count("\n") + 1
    result.ir = timed("ir", ir.generate, checked, last_line)
    # The unoptimized program is kept so that both versions can be compared.
    result.unoptimized_binary, _ = codegen.generate(result.ir, result.palette, width, height)
    result.optimized_ir, result.palette, result.optimizations = timed(
        "optimizer", optimizer.optimize, result.ir, result.palette)
    result.binary, result.source_map = timed(
        "codegen", codegen.generate, result.optimized_ir, result.palette, width, height)
    return result
