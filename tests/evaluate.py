"""Measure the compiler on the example programs (evaluation metrics).

Run from the project folder with:  python -m tests.evaluate
"""
from pathlib import Path
from statistics import median

from backend.compiler import compile_source

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
RUNS = 50


def main() -> None:
    columns = "{:<22}{:>8}{:>13}{:>11}{:>8}{:>12}{:>14}"
    print(columns.format("Program", "Source", "Unoptimized", "Optimized", ".msc", "IR count", "Compile (ms)"))
    for path in sorted(EXAMPLES.glob("*.ms")):
        source = path.read_text(encoding="utf-8")
        results = [compile_source(source) for _ in range(RUNS)]
        if not results[0].ok:
            continue                      # errors.ms is rejected on purpose
        metrics = results[0].metrics()
        latency = median(result.metrics()["compile_ms"] for result in results)
        print(columns.format(path.stem, metrics["source_bytes"], metrics["unoptimized_payload"], metrics["payload"],
                             metrics["file_bytes"], f"{metrics['ir_count']} -> {metrics['optimized_ir_count']}", f"{latency:.3f}"))
    print(f"\nSizes are in bytes. Compile time is the median of {RUNS} runs.")


if __name__ == "__main__":
    main()
