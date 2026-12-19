"""Phase 4 - Intermediate representation: a flat list of numeric instructions."""
from __future__ import annotations

from dataclasses import dataclass

from .semantic import Checked

EASING_MODES = {"IN": 1, "OUT": 2, "INOUT": 3}   # LINEAR is the default and needs no instruction


@dataclass(frozen=True)
class Instruction:
    uid: int                 # identifies the instruction before and after optimization
    op: str
    args: tuple[int, ...] = ()
    line: int = 0            # source line, kept for the source map
    text: str = ""           # only used by CREATE_TEXT

    def __str__(self) -> str:
        operands = ", ".join(map(str, self.args))
        if self.op == "CREATE_TEXT":
            operands += f', "{self.text}"'
        return f"{self.op} {operands}".rstrip()

    def to_dict(self) -> dict:
        op, _, operands = str(self).partition(" ")
        return {"uid": self.uid, "op": op, "operands": operands, "line": self.line}


def generate(checked: list[Checked], last_line: int) -> list[Instruction]:
    """Flatten blocks into start/end markers and append END."""
    code: list[Instruction] = []

    def emit(op: str, args=(), line: int = 0, text: str = "") -> None:
        code.append(Instruction(len(code), op, tuple(args), line, text))

    def lower(operations: list[Checked]) -> None:
        for item in operations:
            line = item.span.line
            if item.op == "LOOP":
                emit("LOOP_START", item.args, line)
                lower(item.body)
                emit("LOOP_END", line=line)
            elif item.op == "PARALLEL":
                emit("PARALLEL_START", line=line)
                for track in item.body:
                    emit("TRACK", line=track.span.line)
                    lower(track.body)
                emit("PARALLEL_END", line=line)
            else:
                if item.easing != "LINEAR":
                    emit("EASE", [EASING_MODES[item.easing]], line)
                emit(item.op, item.args, line, item.text)

    lower(checked)
    emit("END", line=last_line)
    return code
