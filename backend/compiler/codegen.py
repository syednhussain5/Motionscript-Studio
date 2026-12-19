"""Phase 6 - Code generation: IR -> binary .msc file.

File layout (all multi-byte integers are little-endian):

    header        16 bytes   magic "MSC1", version, flags, canvas width and height,
                             palette count, instruction section length
    palette       3 bytes per color (R, G, B)
    instructions  one opcode byte followed by packed operands, closed by END

A program that uses only version 1 instructions is written as a version 1 file.
"""
from __future__ import annotations

import struct

from .ir import Instruction

MAGIC = b"MSC1"
HEADER = struct.Struct("<4sBBHHHI")

# instruction -> (opcode, struct layout of the operands)
#   B = u8, h = i16, H = u16
VERSION_1 = {
    "CREATE_CIRCLE": (0x01, "<BhhH"),    # id, x, y, radius
    "SET_COLOR": (0x02, "<BB"),          # id, palette id
    "MOVE": (0x03, "<BhhH"),             # id, x, y, duration
    "WAIT": (0x06, "<H"),                # duration
    "LOOP_START": (0x07, "<H"),          # count
    "LOOP_END": (0x08, "<"),
    "END": (0xFF, "<"),
}
VERSION_2 = {
    "CREATE_RECTANGLE": (0x04, "<BhhHH"),  # id, x, y, width, height
    "CREATE_TEXT": (0x05, "<BhhH"),        # id, x, y, size, then u8 length + UTF-8 bytes
    "ROTATE": (0x09, "<BhH"),              # id, degrees, duration
    "SCALE": (0x0A, "<BHH"),               # id, percent, duration
    "EASE": (0x0B, "<B"),                  # mode, applies to the next instruction only
    "MOVE_PATH": (0x0C, "<BH"),            # id, duration, then u8 count + (x, y) pairs
    "PARALLEL_START": (0x0D, "<"),
    "TRACK": (0x0E, "<"),
    "PARALLEL_END": (0x0F, "<"),
}
OPCODES = {**VERSION_1, **VERSION_2}


def encode(instruction: Instruction) -> bytes:
    opcode, layout = OPCODES[instruction.op]
    if instruction.op == "MOVE_PATH":
        object_id, duration, *coordinates = instruction.args
        return (bytes([opcode]) + struct.pack(layout, object_id, duration)
                + struct.pack(f"<B{len(coordinates)}h", len(coordinates) // 2, *coordinates))
    data = bytes([opcode]) + struct.pack(layout, *instruction.args)
    if instruction.op == "CREATE_TEXT":
        text = instruction.text.encode("utf-8")
        data += bytes([len(text)]) + text
    return data


def generate(code: list[Instruction], palette: list[tuple[int, int, int]],
             width: int, height: int) -> tuple[bytes, list[dict]]:
    """Return the complete .msc file and its source map (byte offset -> source line)."""
    payload = bytearray()
    source_map = []
    for instruction in code:
        source_map.append({"offset": len(payload), "line": instruction.line})
        payload += encode(instruction)
    version = 1 if all(i.op in VERSION_1 for i in code) else 2
    header = HEADER.pack(MAGIC, version, 0, width, height, len(palette), len(payload))
    colors = b"".join(bytes(rgb) for rgb in palette)
    return header + colors + bytes(payload), source_map
