// Loader: validates a .msc file and decodes it into instructions.
// The virtual machine never sees a file that has not passed every check here.

const HEADER_BYTES = 16;
const MAX_CANVAS = 4096;
const MAX_PLAYBACK_MS = 600_000;
const MAX_STEPS = 1_000_000;           // above the compiler's own limit, which ignores block markers

export const EASING_NAMES = { 1: "IN", 2: "OUT", 3: "INOUT" };

// opcode -> name, format version that introduced it, operand layout
const OPCODES = {
  0x01: ["CREATE_CIRCLE", 1, { id: "u8", x: "i16", y: "i16", radius: "u16" }],
  0x02: ["SET_COLOR", 1, { id: "u8", color: "u8" }],
  0x03: ["MOVE", 1, { id: "u8", x: "i16", y: "i16", duration: "u16" }],
  0x04: ["CREATE_RECTANGLE", 2, { id: "u8", x: "i16", y: "i16", width: "u16", height: "u16" }],
  0x05: ["CREATE_TEXT", 2, { id: "u8", x: "i16", y: "i16", size: "u16", text: "string" }],
  0x06: ["WAIT", 1, { duration: "u16" }],
  0x07: ["LOOP_START", 1, { count: "u16" }],
  0x08: ["LOOP_END", 1, {}],
  0x09: ["ROTATE", 2, { id: "u8", degrees: "i16", duration: "u16" }],
  0x0a: ["SCALE", 2, { id: "u8", percent: "u16", duration: "u16" }],
  0x0b: ["EASE", 2, { mode: "u8" }],
  0x0c: ["MOVE_PATH", 2, { id: "u8", duration: "u16", points: "points" }],
  0x0d: ["PARALLEL_START", 2, {}],
  0x0e: ["TRACK", 2, {}],
  0x0f: ["PARALLEL_END", 2, {}],
  0xff: ["END", 1, {}],
};
const ANIMATED = new Set(["MOVE", "MOVE_PATH", "ROTATE", "SCALE"]);

export class LoadError extends Error {}

const hex = (value, digits = 2) => value.toString(16).toUpperCase().padStart(digits, "0");

/** Reads little-endian values and refuses to run past the end of the data. */
class Reader {
  constructor(bytes, position, end) {
    this.bytes = bytes;
    this.view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    this.position = position;
    this.end = end;
  }

  take(count) {
    if (this.position + count > this.end) throw new LoadError("The file is truncated in the middle of an instruction.");
    const start = this.position;
    this.position += count;
    return start;
  }

  u8() { return this.view.getUint8(this.take(1)); }
  u16() { return this.view.getUint16(this.take(2), true); }
  i16() { return this.view.getInt16(this.take(2), true); }

  string() {
    const length = this.u8();
    const start = this.take(length);
    try {
      return new TextDecoder("utf-8", { fatal: true }).decode(this.bytes.subarray(start, start + length));
    } catch {
      throw new LoadError("The file contains text that is not valid UTF-8.");
    }
  }

  points() {
    return Array.from({ length: this.u8() }, () => ({ x: this.i16(), y: this.i16() }));
  }
}

/** Decode and validate a complete .msc file given as a Uint8Array. */
export function load(bytes) {
  const header = readHeader(bytes);
  const paletteEnd = HEADER_BYTES + header.paletteCount * 3;
  const palette = [];
  for (let at = HEADER_BYTES; at < paletteEnd; at += 3) palette.push([...bytes.subarray(at, at + 3)]);

  const reader = new Reader(bytes, paletteEnd, bytes.length);
  const instructions = [];
  while (reader.position < reader.end) {
    const start = reader.position;
    const opcode = reader.u8();
    const [op, version, layout] = OPCODES[opcode] ?? [];
    if (!op) throw new LoadError(`Unknown opcode ${hex(opcode)} at offset ${start}.`);
    if (version > header.version) throw new LoadError(`Opcode ${hex(opcode)} (${op}) is not part of format version ${header.version}.`);
    const instruction = { op, offset: start - paletteEnd };
    for (const [field, type] of Object.entries(layout)) instruction[field] = reader[type]();
    instruction.bytes = bytes.subarray(start, reader.position);
    instructions.push(instruction);
  }
  checkProgram(instructions, palette.length);
  return { ...header, palette, instructions, bytes };
}

function readHeader(bytes) {
  if (bytes.length < HEADER_BYTES) throw new LoadError("The file is too short to be a MotionScript program.");
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  if (String.fromCharCode(...bytes.subarray(0, 4)) !== "MSC1") throw new LoadError("This is not a .msc file (the MSC1 signature is missing).");
  const header = {
    version: view.getUint8(4),
    flags: view.getUint8(5),
    width: view.getUint16(6, true),
    height: view.getUint16(8, true),
    paletteCount: view.getUint16(10, true),
    payloadLength: view.getUint32(12, true),
  };
  if (header.version !== 1 && header.version !== 2) throw new LoadError(`Format version ${header.version} is not supported.`);
  if (header.flags !== 0) throw new LoadError("The reserved header flags must be zero.");
  if (!header.width || !header.height || header.width > MAX_CANVAS || header.height > MAX_CANVAS) {
    throw new LoadError(`The canvas size ${header.width} x ${header.height} is not supported.`);
  }
  if (header.paletteCount > 256) throw new LoadError("The palette has more than 256 colors.");
  const expected = HEADER_BYTES + header.paletteCount * 3 + header.payloadLength;
  if (bytes.length < expected) throw new LoadError(`The file is truncated: ${expected} bytes expected, ${bytes.length} found.`);
  if (bytes.length > expected) throw new LoadError("The file has extra data after the program.");
  return header;
}

/**
 * Check operands and block structure, and link each block start to its end.
 * Also measures playback, so a damaged file cannot make the player hang.
 */
function checkProgram(code, paletteCount) {
  const objects = new Set();
  // One frame per open block; time and steps are added to the enclosing block on close.
  const stack = [{ kind: "program", time: 0, steps: 0 }];
  const fail = (index, message) => {
    throw new LoadError(`Invalid ${code[index].op} at offset ${code[index].offset}: ${message}.`);
  };
  const inside = (kind) => stack.some((frame) => frame.kind === kind);

  code.forEach((item, index) => {
    const frame = stack.at(-1);
    frame.steps += 1;
    if (index > 0 && code[index - 1].op === "EASE" && !ANIMATED.has(item.op)) fail(index, "EASE must be followed by an animation");
    if (frame.kind === "parallel" && item.op !== "TRACK" && item.op !== "PARALLEL_END") fail(index, "instruction outside a track");

    if (item.op.startsWith("CREATE")) {
      if (stack.length > 1) fail(index, "objects cannot be created inside a block");
      if (item.id === 0 || objects.has(item.id)) fail(index, `object ID ${item.id} is already used or not allowed`);
      for (const size of ["radius", "width", "height", "size"]) if (item[size] === 0) fail(index, `${size} is zero`);
      objects.add(item.id);
    } else if (item.id !== undefined && !objects.has(item.id)) {
      fail(index, `object ${item.id} does not exist`);
    }
    if (item.duration === 0) fail(index, "duration is zero");
    if (item.percent === 0) fail(index, "scale is zero");
    if (item.op === "SET_COLOR" && item.color >= paletteCount) fail(index, `color ${item.color} is not in the palette`);
    if (item.op === "EASE" && !EASING_NAMES[item.mode]) fail(index, `unknown easing mode ${item.mode}`);
    if (item.op === "MOVE_PATH" && item.points.length < 2) fail(index, "a path needs at least two points");
    frame.time += item.duration ?? 0;

    if (item.op === "LOOP_START") {
      if (item.count === 0) fail(index, "repeat count is zero");
      if (inside("loop")) fail(index, "loops cannot be nested");
      stack.push({ kind: "loop", start: index, time: 0, steps: 0 });
    } else if (item.op === "LOOP_END") {
      if (frame.kind !== "loop") fail(index, "no matching LOOP_START");
      stack.pop();
      const { count } = code[frame.start];
      stack.at(-1).time += frame.time * count;
      stack.at(-1).steps += frame.steps * count;
    } else if (item.op === "PARALLEL_START") {
      if (inside("parallel")) fail(index, "parallel blocks cannot be nested");
      item.tracks = [];
      stack.push({ kind: "parallel", start: index, time: 0, steps: 0 });
    } else if (item.op === "TRACK" || item.op === "PARALLEL_END") {
      let parent = frame;
      if (frame.kind === "track") {               // close the previous track
        stack.pop();
        parent = stack.at(-1);
        code[parent.start].tracks.at(-1).end = index;
        parent.time = Math.max(parent.time, frame.time);
        parent.steps += frame.steps;
      }
      if (parent.kind !== "parallel") fail(index, "not inside a parallel block");
      if (item.op === "TRACK") {
        code[parent.start].tracks.push({ start: index + 1, end: index + 1 });
        stack.push({ kind: "track", time: 0, steps: 0 });
      } else {
        stack.pop();
        code[parent.start].next = index + 1;
        stack.at(-1).time += parent.time;
        stack.at(-1).steps += parent.steps;
      }
    } else if (item.op === "END" && index !== code.length - 1) {
      fail(index, "instructions after the end of the program");
    }
  });

  if (code.at(-1)?.op !== "END") throw new LoadError("The program does not finish with END.");
  if (stack.length > 1) throw new LoadError("A loop or parallel block is never closed.");
  if (stack[0].time > MAX_PLAYBACK_MS || stack[0].steps > MAX_STEPS) throw new LoadError("The animation is too long to play.");
}

/** Human-readable operands for the hex view. */
export function describe(item) {
  const parts = [];
  if (item.id !== undefined) parts.push(`object=${item.id}`);
  if (item.x !== undefined) parts.push(`x=${item.x}`, `y=${item.y}`);
  for (const field of ["radius", "width", "height", "size", "degrees", "percent", "count"]) {
    if (item[field] !== undefined) parts.push(`${field}=${item[field]}`);
  }
  if (item.text !== undefined) parts.push(`"${item.text}"`);
  if (item.color !== undefined) parts.push(`color=${item.color}`);
  if (item.mode !== undefined) parts.push(`mode=${EASING_NAMES[item.mode]}`);
  if (item.points) parts.push(item.points.map((p) => `(${p.x}, ${p.y})`).join(" "));
  if (item.duration !== undefined) parts.push(`t=${item.duration} ms`);
  return parts.join(", ");
}
