"""Command line compiler.

    python -m backend.compiler examples/ball.ms            writes ball.msc beside the source
    python -m backend.compiler examples/ball.ms --dump     also prints every stage
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .codegen import encode
from .pipeline import CompileResult, compile_source


def dump(result: CompileResult) -> None:
    print("\nTOKENS")
    for token in result.tokens:
        if token.kind not in ("newline", "eof"):
            print(f"  {token.span.line:>3}:{token.span.column:<3} {token.kind:<12} {token.lexeme}")
    print("\nSYMBOL TABLE")
    for symbol in result.symbols:
        row = symbol.to_dict()
        print(f"  {row['name']:<12} id={row['id']:<3} {row['type']:<10} {row['initial']}")
    print("\nIR")
    print("\n".join(f"  {i}" for i in result.ir))
    print("\nOPTIMIZED IR AND BYTECODE")
    for instruction in result.optimized_ir:
        print(f"  {encode(instruction).hex(' ').upper():<36} {instruction}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.compiler", description="Compile .ms files to .msc")
    parser.add_argument("files", nargs="+", type=Path, help="source files")
    parser.add_argument("--out-dir", type=Path, help="folder for the .msc files (default: beside the source)")
    parser.add_argument("--canvas", nargs=2, type=int, default=(320, 250), metavar=("WIDTH", "HEIGHT"))
    parser.add_argument("--no-optimize", action="store_true", help="write the unoptimized bytecode")
    parser.add_argument("--dump", action="store_true", help="print tokens, symbols, IR and bytecode")
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):      # a console may not support every character
        stream.reconfigure(errors="replace")

    failed = False
    for path in args.files:
        try:
            result = compile_source(path.read_text(encoding="utf-8"), *args.canvas)
        except (OSError, ValueError) as error:
            print(f"{path}: {error}", file=sys.stderr)
            failed = True
            continue
        if result.diagnostics:
            print(f"{path}\n{result.error_report()}", file=sys.stderr)
        if not result.ok:
            failed = True
            continue
        target = (args.out_dir or path.parent) / f"{path.stem}.msc"
        target.parent.mkdir(parents=True, exist_ok=True)
        data = result.unoptimized_binary if args.no_optimize else result.binary
        target.write_bytes(data)
        print(f"{path} -> {target} ({len(data)} bytes)")
        if args.dump:
            dump(result)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
