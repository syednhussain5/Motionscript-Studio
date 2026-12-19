// Player: connects the machine's logical time to the browser's monotonic clock.
import { Machine, analyse } from "./machine.js";

export class Player {
  /** `onUpdate(player)` is called after every change of time or playing state. */
  constructor(program, onUpdate) {
    this.program = program;
    this.onUpdate = onUpdate;
    this.machine = new Machine(program);
    Object.assign(this, analyse(program));       // duration, guides
    this.playing = false;
    this.timing = null;                          // accuracy of the last uninterrupted run
    this.machine.advanceTo(0);
  }

  get time() { return this.machine.time; }

  play() {
    if (this.playing) return;
    if (this.time >= this.duration) this.machine.advanceTo(0);
    this.playing = true;
    // Logical time is "now - origin"; pausing simply stops reading the clock.
    const started = performance.now();
    this.origin = started - this.time;
    this.measuring = this.time === 0 ? started : null;
    this.request = requestAnimationFrame(this.tick);
    this.onUpdate(this);
  }

  tick = () => {
    const now = performance.now();
    this.machine.advanceTo(Math.min(now - this.origin, this.duration));
    if (this.time >= this.duration) {
      this.playing = false;
      if (this.measuring !== null) this.timing = { expected: this.duration, measured: now - this.measuring };
    } else {
      this.request = requestAnimationFrame(this.tick);
    }
    this.onUpdate(this);
  };

  pause() {
    cancelAnimationFrame(this.request);
    this.playing = false;
    this.onUpdate(this);
  }

  restart() {
    this.pause();
    this.machine.reset();
    this.play();
  }

  seek(time) {
    cancelAnimationFrame(this.request);
    this.playing = false;
    this.machine.advanceTo(Math.max(0, Math.min(time, this.duration)));
    this.onUpdate(this);
  }

  dispose() {
    cancelAnimationFrame(this.request);
  }
}
