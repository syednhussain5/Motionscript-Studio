// Virtual machine: executes decoded instructions against logical time.
// It knows nothing about the screen or the real clock, so the same program
// always produces the same scene at the same time.

const EASING = {
  0: (p) => p,
  1: (p) => p * p,
  2: (p) => p * (2 - p),
  3: (p) => (p < 0.5 ? 2 * p * p : 1 - 2 * (1 - p) * (1 - p)),
};
const SAMPLES_PER_CURVE = 24;

export class Machine {
  /** `onMotion(start, curve)` is called for every movement (used to draw guides). */
  constructor(program, onMotion = null) {
    this.program = program;
    this.onMotion = onMotion;
    this.reset();
  }

  /** Restart: clear the scene and set the program counter back to zero. */
  reset() {
    this.time = 0;
    this.objects = new Map();
    this.main = this.newThread(0, this.program.instructions.length, 0);
  }

  // The main program is one thread; every parallel track gets its own.
  newThread(start, end, clock) {
    return { pc: start, end, clock, loop: null, easing: 0, active: null, done: false };
  }

  get finished() { return this.main.done; }

  /** Execute everything that happens up to `time`. Earlier times replay from the start. */
  advanceTo(time) {
    if (time < this.time) this.reset();
    this.time = time;
    this.run(this.main, time);
  }

  run(thread, now) {
    while (!thread.done) {
      if (thread.active && !this.finishActive(thread, now)) return;
      if (thread.pc >= thread.end) thread.done = true;
      else this.execute(thread, this.program.instructions[thread.pc]);
    }
  }

  /** Update the running operation. Returns true when it is complete. */
  finishActive(thread, now) {
    const { active } = thread;
    if (active.tracks) {
      for (const track of active.tracks) this.run(track, now);
      if (!active.tracks.every((track) => track.done)) return false;
      thread.clock = Math.max(thread.clock, ...active.tracks.map((track) => track.clock));
    } else {
      const end = thread.clock + active.item.duration;
      if (now < end) {
        active.update?.(active.ease((now - thread.clock) / active.item.duration));
        return false;
      }
      active.update?.(1);
      thread.clock = end;
    }
    thread.active = null;
    return true;
  }

  execute(thread, item) {
    thread.pc += 1;
    const object = this.objects.get(item.id);
    switch (item.op) {
      case "CREATE_CIRCLE":
      case "CREATE_RECTANGLE":
      case "CREATE_TEXT": {
        const { op, offset, bytes, ...shape } = item;
        this.objects.set(item.id, { ...shape, type: op.slice(7), color: [0, 0, 0], rotation: 0, scale: 100 });
        break;
      }
      case "SET_COLOR":
        object.color = this.program.palette[item.color];
        break;
      case "EASE":
        thread.easing = item.mode;
        break;
      case "WAIT":
        this.start(thread, item);
        break;
      case "MOVE": {
        const from = { x: object.x, y: object.y };
        this.onMotion?.(from, [item]);
        this.start(thread, item, (p) => {
          object.x = mix(from.x, item.x, p);
          object.y = mix(from.y, item.y, p);
        });
        break;
      }
      case "MOVE_PATH": {
        const path = new SmoothPath([{ x: object.x, y: object.y }, ...item.points]);
        this.onMotion?.(path.samples[0], path.samples.slice(1));
        this.start(thread, item, (p) => Object.assign(object, path.at(p)));
        break;
      }
      case "ROTATE": {
        const from = object.rotation;
        this.start(thread, item, (p) => { object.rotation = from + item.degrees * p; });
        break;
      }
      case "SCALE": {
        const from = object.scale;
        this.start(thread, item, (p) => { object.scale = mix(from, item.percent, p); });
        break;
      }
      case "LOOP_START":
        thread.loop = { start: thread.pc, count: item.count, iteration: 1 };
        break;
      case "LOOP_END":
        // Only the program counter goes back; objects keep their current state.
        if (thread.loop.iteration < thread.loop.count) {
          thread.loop.iteration += 1;
          thread.pc = thread.loop.start;
        } else {
          thread.loop = null;
        }
        break;
      case "PARALLEL_START":
        thread.active = { item, tracks: item.tracks.map((t) => this.newThread(t.start, t.end, thread.clock)) };
        thread.pc = item.next;
        break;
      case "END":
        thread.done = true;
        break;
    }
  }

  /** Begin a timed operation; `update` receives the eased progress from 0 to 1. */
  start(thread, item, update = null) {
    thread.active = { item, update, ease: EASING[thread.easing] };
    thread.easing = 0;
  }

  /** Objects in drawing order. */
  scene() {
    return [...this.objects.values()].sort((a, b) => a.id - b.id);
  }

  /** Instructions running now, with their thread's loop state (for the inspector). */
  running(thread = this.main) {
    if (!thread.active) return [];
    if (thread.active.tracks) {
      return thread.active.tracks.flatMap((track) => this.running(track).map((r) => ({ ...r, loop: r.loop ?? thread.loop })));
    }
    return [{ item: thread.active.item, loop: thread.loop }];
  }
}

const mix = (from, to, p) => from + (to - from) * p;

/** A Catmull-Rom curve through all points, travelled at constant speed. */
class SmoothPath {
  constructor(points) {
    this.samples = [points[0]];
    for (let i = 0; i < points.length - 1; i++) {
      const [a, b, c, d] = [points[i - 1] ?? points[i], points[i], points[i + 1], points[i + 2] ?? points[i + 1]];
      for (let step = 1; step < SAMPLES_PER_CURVE; step++) {
        const t = step / SAMPLES_PER_CURVE;
        this.samples.push({ x: catmullRom(a.x, b.x, c.x, d.x, t), y: catmullRom(a.y, b.y, c.y, d.y, t) });
      }
      this.samples.push({ x: c.x, y: c.y });
    }
    this.distances = [0];
    for (let i = 1; i < this.samples.length; i++) {
      const [p, q] = [this.samples[i - 1], this.samples[i]];
      this.distances.push(this.distances[i - 1] + Math.hypot(q.x - p.x, q.y - p.y));
    }
  }

  at(p) {
    const total = this.distances.at(-1);
    if (p >= 1 || total === 0) return this.samples.at(-1);
    const distance = p * total;
    const next = this.distances.findIndex((d) => d > distance);
    const [from, to] = [this.distances[next - 1], this.distances[next]];
    const local = (distance - from) / (to - from);
    const [a, b] = [this.samples[next - 1], this.samples[next]];
    return { x: mix(a.x, b.x, local), y: mix(a.y, b.y, local) };
  }
}

const catmullRom = (a, b, c, d, t) =>
  0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t * t * t);

const MAX_GUIDES = 400;

/** Run the program once, instantly, to find its duration and the paths travelled. */
export function analyse(program) {
  const guides = new Map();
  const machine = new Machine(program, (start, points) => {
    if (guides.size >= MAX_GUIDES) return;
    const line = [start, ...points].map(({ x, y }) => ({ x, y }));
    guides.set(JSON.stringify(line), line);      // loops repeat the same path
  });
  machine.advanceTo(Infinity);
  return { duration: machine.main.clock, guides: [...guides.values()] };
}

/** Compare two programs at many moments; used to check that optimization is safe. */
export function compareStates(first, second, samples = 240) {
  const duration = analyse(first).duration;
  const otherDuration = analyse(second).duration;
  if (duration !== otherDuration) {
    return { equal: false, samples: 0, reason: `durations differ: ${duration} ms and ${otherDuration} ms` };
  }
  const [a, b] = [new Machine(first), new Machine(second)];
  for (let i = 0; i <= samples; i++) {
    const time = (duration * i) / samples;
    a.advanceTo(time);
    b.advanceTo(time);
    if (JSON.stringify(a.scene().map(visibleState)) !== JSON.stringify(b.scene().map(visibleState))) {
      return { equal: false, samples: i + 1, reason: `scenes differ at ${time.toFixed(1)} ms` };
    }
  }
  return { equal: true, samples: samples + 1 };
}

const visibleState = ({ x, y, rotation, scale, ...rest }) =>
  ({ ...rest, x: x.toFixed(6), y: y.toFixed(6), rotation: rotation.toFixed(6), scale: scale.toFixed(6) });
