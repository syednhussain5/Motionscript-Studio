"""Phase 5 - Optimization: simplify the IR without changing what is visible.

Two programs are equivalent when every object has the same state at every
moment of playback. Each pass below removes or rewrites instructions only when
that holds, and records what it did for the inspector. (Constant folding has
already happened during semantic analysis because the bytecode has no
arithmetic instructions.)
"""
from __future__ import annotations

from dataclasses import replace

from .ir import Instruction

TIMED = {"MOVE", "MOVE_PATH", "ROTATE", "SCALE", "WAIT"}
BLOCK_MARKERS = {"LOOP_START", "LOOP_END", "PARALLEL_START", "TRACK", "PARALLEL_END"}
BLACK = (0, 0, 0)
MAX_WAIT = 65535


class Optimizer:
    def __init__(self, code: list[Instruction], palette: list[tuple[int, int, int]]):
        self.code = list(code)
        self.palette = list(palette)
        self.log: list[dict] = []

    def run(self) -> tuple[list[Instruction], list[tuple[int, int, int]], list[dict]]:
        passes = [self.remove_overwritten_colors, self.remove_unchanged_state,
                  self.merge_waits, self.simplify_loops, self.simplify_parallel]
        # One pass can expose work for another, so repeat until nothing changes.
        changed = True
        while changed:
            before = self.code
            for optimize in passes:
                optimize()
            changed = self.code != before
        self.compact_palette()
        return self.code, self.palette, self.log

    def note(self, name: str, line: int, before: str, after: str) -> None:
        self.log.append({"pass": name, "line": line, "before": before, "after": after})

    def remove_overwritten_colors(self) -> None:
        """Drop SET_COLOR when the same object is recolored before any time passes."""
        kept = []
        for index, instruction in enumerate(self.code):
            if instruction.op == "SET_COLOR":
                later = self._overwriting_color(index)
                if later:
                    self.note("Redundant state elimination", instruction.line,
                              f"{instruction}; {later}", str(later))
                    continue
            kept.append(instruction)
        self.code = kept

    def _overwriting_color(self, index: int) -> Instruction | None:
        target = self.code[index].args[0]
        for later in self.code[index + 1:]:
            if later.op == "SET_COLOR":
                if later.args[0] == target:
                    return later
            elif not later.op.startswith("CREATE"):
                return None          # time passes or a block begins: the color may be seen
        return None

    def remove_unchanged_state(self) -> None:
        """Drop colors that are already set; turn motion that goes nowhere into WAIT.

        `known` holds the state proven at the current instruction. It is cleared
        at block boundaries, where control can arrive from more than one place.
        """
        known: dict[tuple[int, str], object] = {}
        kept: list[Instruction] = []
        for instruction in self.code:
            op, args = instruction.op, instruction.args
            if op in BLOCK_MARKERS:
                known.clear()
            elif op.startswith("CREATE"):
                known[args[0], "position"] = args[1:3]
                known[args[0], "color"] = BLACK
                known[args[0], "scale"] = 100
            elif op == "SET_COLOR":
                color = self.palette[args[1]]
                if known.get((args[0], "color")) == color:
                    self.note("Unchanged color removal", instruction.line, str(instruction), "(removed)")
                    continue
                known[args[0], "color"] = color
            elif op in TIMED and op != "WAIT":
                if op == "ROTATE":
                    unchanged = args[1] == 0
                else:
                    prop = "scale" if op == "SCALE" else "position"
                    final = args[1] if op == "SCALE" else args[1:3] if op == "MOVE" else args[-2:]
                    # A path leaves and returns, so only straight moves can be idle.
                    unchanged = op != "MOVE_PATH" and known.get((args[0], prop)) == final
                    known[args[0], prop] = final
                if unchanged:
                    if kept and kept[-1].op == "EASE":
                        kept.pop()
                    wait = replace(instruction, op="WAIT", args=(args[-1],))
                    self.note("Idle motion to WAIT", instruction.line, str(instruction), str(wait))
                    instruction = wait
            kept.append(instruction)
        self.code = kept

    def merge_waits(self) -> None:
        kept: list[Instruction] = []
        for instruction in self.code:
            previous = kept[-1] if kept else None
            if instruction.op == "WAIT" and previous and previous.op == "WAIT":
                total = previous.args[0] + instruction.args[0]
                if total <= MAX_WAIT:
                    kept[-1] = replace(previous, args=(total,))
                    self.note("Adjacent WAIT merging", previous.line, f"{previous}; {instruction}", str(kept[-1]))
                    continue
            kept.append(instruction)
        self.code = kept

    def simplify_loops(self) -> None:
        """Unwrap loops that run once, or whose body takes no time.

        A body without timed instructions only sets colors, so running it once
        gives the same result as running it many times.
        """
        kept: list[Instruction] = []
        index = 0
        while index < len(self.code):
            instruction = self.code[index]
            if instruction.op == "LOOP_START":
                # Loops cannot be nested, so the next LOOP_END belongs to this one.
                end = next(i for i in range(index, len(self.code)) if self.code[i].op == "LOOP_END")
                body = self.code[index + 1:end]
                if instruction.args[0] == 1 or not any(item.op in TIMED for item in body):
                    self.note("Loop simplification", instruction.line, f"{instruction} ... LOOP_END",
                              "body once" if body else "(removed)")
                    kept += body
                    index = end + 1
                    continue
            kept.append(instruction)
            index += 1
        self.code = kept

    def simplify_parallel(self) -> None:
        """Remove empty tracks, and PARALLEL blocks left with fewer than two."""
        kept: list[Instruction] = []
        index = 0
        while index < len(self.code):
            instruction = self.code[index]
            index += 1
            if instruction.op != "PARALLEL_START":
                kept.append(instruction)
                continue
            tracks: list[list[Instruction]] = []
            while self.code[index].op != "PARALLEL_END":
                if self.code[index].op == "TRACK":
                    tracks.append([])
                tracks[-1].append(self.code[index])
                index += 1
            used = [track for track in tracks if len(track) > 1]     # more than the TRACK marker
            if len(used) < 2:
                self.note("Parallel simplification", instruction.line, f"PARALLEL with {len(used)} active track(s)",
                          "sequential code" if used else "(removed)")
                kept += used[0][1:] if used else []
            else:
                if len(used) < len(tracks):
                    self.note("Parallel simplification", instruction.line, f"{len(tracks)} tracks", f"{len(used)} tracks")
                kept += [instruction, *(item for track in used for item in track), self.code[index]]
            index += 1
        self.code = kept

    def compact_palette(self) -> None:
        """Keep only the colors still in use and renumber them by first use."""
        used = list(dict.fromkeys(i.args[1] for i in self.code if i.op == "SET_COLOR"))
        if used == list(range(len(self.palette))):
            return
        self.code = [replace(i, args=(i.args[0], used.index(i.args[1]))) if i.op == "SET_COLOR" else i
                     for i in self.code]
        self.note("Palette compaction", 0, f"{len(self.palette)} color(s)", f"{len(used)} color(s)")
        self.palette = [self.palette[old] for old in used]


def optimize(code, palette):
    return Optimizer(code, palette).run()
