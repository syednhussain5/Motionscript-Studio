// Runtime tests: the real compiler output is loaded and executed by the real VM.
// Run with:  npm test        (Python must be installed, because it compiles the programs)
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { after, test } from "node:test";
import { load, LoadError } from "../src/vm/loader.js";
import { analyse, compareStates, Machine } from "../src/vm/machine.js";

const ROOT = resolve(import.meta.dirname, "../..");
const WORK = mkdtempSync(join(tmpdir(), "motionscript-"));
const PYTHON = ["python3", "python", "py"].find((name) => spawnSync(name, ["-c", "import sys; sys.exit(sys.version_info < (3, 9))"]).status === 0);
after(() => rmSync(WORK, { recursive: true, force: true }));

/** Compile { name: source } in one go; returns optimized and unoptimized programs. */
function compileAll(sources) {
  const files = Object.entries(sources).map(([name, source]) => {
    const file = join(WORK, `${name}.ms`);
    writeFileSync(file, source);
    return file;
  });
  const build = (folder, ...flags) => {
    const run = spawnSync(PYTHON, ["-m", "backend.compiler", ...files, "--out-dir", join(WORK, folder), ...flags], { cwd: ROOT, encoding: "utf8" });
    assert.equal(run.status, 0, run.stderr);
    return (name) => new Uint8Array(readFileSync(join(WORK, folder, `${name}.msc`)));
  };
  const [optimized, plain] = [build("optimized"), build("plain", "--no-optimize")];
  return Object.fromEntries(Object.keys(sources).map((name) => [name, { bytes: optimized(name), program: load(optimized(name)), plain: load(plain(name)) }]));
}
const compile = (source) => compileAll({ program: source }).program;

function stateAt(program, time) {
  const machine = new Machine(program);
  machine.advanceTo(time);
  return machine.scene();
}
const position = (program, time) => stateAt(program, time).map(({ x, y }) => [x, y])[0];

const BALL = readFileSync(join(ROOT, "examples/ball.ms"), "utf8");
const CIRCLE = "CREATE CIRCLE BALL AT (50, 100) RADIUS 20\n";

test("the sample program plays for 4 seconds through the specified positions", () => {
  const { bytes, program } = compile(BALL);
  assert.equal(bytes.length, 50);
  assert.equal(analyse(program).duration, 4000);
  assert.deepEqual(position(program, 0), [50, 100]);
  assert.deepEqual(position(program, 1000), [150, 100]);
  assert.deepEqual(position(program, 2000), [250, 100]);
  assert.deepEqual(position(program, 2500), [250, 150]);
  assert.deepEqual(position(program, 4000), [250, 200]);
  assert.deepEqual(stateAt(program, 0)[0].color, [255, 0, 0]);
});

test("objects are black until a COLOR instruction changes them", () => {
  const { program } = compile(`${CIRCLE}WAIT 1 SECOND\nCOLOR BALL RED\nWAIT 1 SECOND`);
  assert.deepEqual(stateAt(program, 999)[0].color, [0, 0, 0]);
  assert.deepEqual(stateAt(program, 1000)[0].color, [255, 0, 0]);
});

test("a repeat block runs its body the right number of times without resetting positions", () => {
  const { program } = compile(`${CIRCLE}REPEAT 3 TIMES\nMOVE BALL TO (150, 100) IN 1 SECOND\nEND`);
  assert.equal(analyse(program).duration, 3000);
  assert.deepEqual(position(program, 1000), [150, 100]);
  assert.deepEqual(position(program, 1500), [150, 100]);      // second iteration starts where the first ended
});

test("seeking backwards gives the same scene as playing forwards", () => {
  const { program } = compile(readFileSync(join(ROOT, "examples/parallel_tracks.ms"), "utf8"));
  const machine = new Machine(program);
  machine.advanceTo(1234);
  const forwards = JSON.stringify(machine.scene());
  machine.advanceTo(3000);
  machine.advanceTo(1234);
  assert.equal(JSON.stringify(machine.scene()), forwards);
});

test("parallel tracks run together and the block lasts as long as the longest", () => {
  const { program } = compile(`${CIRCLE}PARALLEL
    MOVE BALL TO (150, 100) IN 2 SECONDS
    TRACK
      WAIT 1 SECOND
      SCALE BALL TO 200 PERCENT IN 2 SECONDS
    END
  END
  WAIT 1 SECOND`);
  assert.equal(analyse(program).duration, 4000);
  const [ball] = stateAt(program, 1500);
  assert.deepEqual([ball.x, ball.scale], [125, 125]);
});

test("rotation, easing and smooth paths", () => {
  const { turn, path } = compileAll({
    turn: `${CIRCLE}ROTATE BALL BY 100 DEGREES IN 1 SECOND EASE IN\nROTATE BALL BY -40 DEGREES IN 1 SECOND`,
    path: `${CIRCLE}MOVE BALL THROUGH (100, 50), (150, 100) IN 2 SECONDS`,
  });
  assert.equal(stateAt(turn.program, 500)[0].rotation, 25);   // 0.5 squared
  assert.equal(stateAt(turn.program, 2000)[0].rotation, 60);
  const [x, y] = position(path.program, 1000);                // symmetric curve: half way is the middle point
  assert.ok(Math.abs(x - 100) < 0.5 && Math.abs(y - 50) < 0.5, `${x}, ${y}`);
  assert.deepEqual(position(path.program, 2000), [150, 100]);
});

test("optimization never changes what is visible: examples", () => {
  const names = readdirSync(join(ROOT, "examples")).filter((file) => file.endsWith(".ms") && file !== "errors.ms");
  const sources = Object.fromEntries(names.map((file) => [file.slice(0, -3), readFileSync(join(ROOT, "examples", file), "utf8")]));
  for (const [name, { program, plain }] of Object.entries(compileAll(sources))) {
    assert.deepEqual(compareStates(plain, program), { equal: true, samples: 241 }, name);
  }
});

test("optimization never changes what is visible: 150 generated programs", () => {
  const programs = compileAll(Object.fromEntries(Array.from({ length: 150 }, (_, seed) => [`random${seed}`, randomProgram(seed + 1)])));
  let reduced = 0;
  for (const [name, { program, plain }] of Object.entries(programs)) {
    const check = compareStates(plain, program, 400);
    assert.ok(check.equal, `${name}: ${check.reason}`);
    if (program.payloadLength < plain.payloadLength) reduced += 1;
  }
  assert.ok(reduced > 75, "the generator should trigger the optimizer often");
});

/** Small values make repeated positions, colors and waits likely. */
function randomProgram(seed) {
  let state = seed;
  const random = (count) => {
    state = (Math.imul(state, 1103515245) + 12345) & 0x7fffffff;
    return (state >> 8) % count;
  };
  const pick = (...items) => items[random(items.length)];
  const time = () => `${pick(100, 200, 300)} MS`;
  const ease = () => pick("", "", " EASE IN", " EASE INOUT");
  const action = (name) => [
    () => `COLOR ${name} ${pick("BLACK", "RED", "BLUE")}`,
    () => `COLOR ${name} ${pick("BLACK", "RED", "BLUE")}`,
    () => `MOVE ${name} TO (${pick(10, 20)}, 10) IN ${time()}${ease()}`,
    () => `MOVE ${name} THROUGH (${pick(10, 20)}, 30), (10, 10) IN ${time()}${ease()}`,
    () => `SCALE ${name} TO ${pick(100, 150)} PERCENT IN ${time()}${ease()}`,
    () => `ROTATE ${name} BY ${pick(0, 45)} DEGREES IN ${time()}`,
    () => `WAIT ${time()}`,
  ][random(7)]();
  const actions = (name, count) => Array.from({ length: random(count) }, () => action(name ?? pick("A", "B")));
  const repeat = (name) => [`REPEAT ${pick(1, 2, 3)} TIMES`, ...actions(name, 4), "END"];
  const track = (name) => ["TRACK", ...actions(name, 3), ...(random(2) ? repeat(name) : []), ...actions(name, 3), "END"];
  const lines = ["CREATE CIRCLE A AT (10, 10) RADIUS 5", "CREATE RECTANGLE B AT (20, 10) SIZE (4, 6)"];
  for (let i = 0; i < 6; i++) {
    lines.push(...[() => actions(null, 5), () => repeat(null), () => ["PARALLEL", ...track("A"), ...track("B"), "END"]][random(3)]());
  }
  return lines.join("\n");
}

test("the loader rejects malformed files", () => {
  const { bytes } = compile(BALL);
  const changed = (offset, ...values) => {
    const copy = bytes.slice();
    copy.set(values, offset);
    return copy;
  };
  const payload = 19;                                         // 16-byte header and one palette color
  const cases = {
    "empty file": [new Uint8Array(), /too short/],
    "truncated file": [bytes.slice(0, -1), /truncated/],
    "extra data": [new Uint8Array([...bytes, 0]), /extra data/],
    "bad magic": [changed(0, 0x58), /not a \.msc file/],
    "future version": [changed(4, 9), /version 9 is not supported/],
    "reserved flags": [changed(5, 1), /flags/],
    "zero canvas": [changed(6, 0, 0), /canvas size/],
    "unknown opcode": [changed(payload, 0x77), /Unknown opcode 77/],
    "version 2 opcode in a version 1 file": [changed(payload, 0x0d), /not part of format version 1/],
    "missing object": [changed(payload + 9, 7), /object 7 does not exist/],
    "color outside the palette": [changed(payload + 10, 3), /not in the palette/],
    "zero duration": [changed(payload + 17, 0, 0), /duration is zero/],
    "stray LOOP_END": [changed(bytes.length - 1, 0x08), /no matching LOOP_START/],
  };
  for (const [name, [file, message]] of Object.entries(cases)) {
    assert.throws(() => load(file), (error) => error instanceof LoadError && message.test(error.message), name);
  }
});

test("no damaged file crashes the loader or the machine", () => {
  const { bytes } = compile(readFileSync(join(ROOT, "examples/parallel_tracks.ms"), "utf8"));
  for (let offset = 0; offset < bytes.length; offset++) {
    for (const value of [0x00, 0x01, 0x08, 0x0d, 0x0e, 0x0f, 0x7f, 0xff]) {
      const copy = bytes.slice();
      copy[offset] = value;
      let program;
      try {
        program = load(copy);
      } catch (error) {
        assert.ok(error instanceof LoadError, `offset ${offset}, value ${value}: ${error.stack}`);
        continue;
      }
      analyse(program);
    }
  }
});
