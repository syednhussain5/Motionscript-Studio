import { useEffect, useRef, useState } from "react";
import { Player } from "../vm/player.js";
import { drawScene } from "../vm/renderer.js";

/** 1500 -> "00:01.5" */
export function clock(milliseconds) {
  const tenths = Math.floor(milliseconds / 100 + 1e-6);
  const minutes = String(Math.floor(tenths / 600)).padStart(2, "0");
  return `${minutes}:${String(Math.floor(tenths / 10) % 60).padStart(2, "0")}.${tenths % 10}`;
}

/**
 * Plays one loaded program. A new `playRequest` number starts it from the beginning;
 * `onRunning` receives the byte offsets of the instructions being executed.
 */
export default function PreviewPanel({ program, playRequest, emptyMessage, onRunning, onTiming }) {
  const stage = useRef(null);
  const canvas = useRef(null);
  const player = useRef(null);
  const handledRequest = useRef(0);
  const lastRunning = useRef("");
  const showPaths = useRef(true);
  const [view, setView] = useState({ time: 0, duration: 0, playing: false, running: [] });
  const [pointer, setPointer] = useState(null);

  function draw() {
    const { current } = player;
    if (!current || !canvas.current) return;
    const context = canvas.current.getContext("2d");
    drawScene(context, current.program, current.machine.scene(), {
      guides: showPaths.current ? current.guides : [],
      pixelRatio: canvas.current.width / current.program.width,
    });
  }

  function update(current) {
    draw();
    const running = current.machine.running();
    setView({ time: current.time, duration: current.duration, playing: current.playing, running });
    const offsets = current.playing || current.time > 0 ? running.map(({ item }) => item.offset) : [];
    if (offsets.join() !== lastRunning.current) {
      lastRunning.current = offsets.join();
      onRunning(offsets);
    }
    if (!current.playing && current.timing) onTiming(current.timing);
  }

  useEffect(() => {
    if (!program) {
      setView({ time: 0, duration: 0, playing: false, running: [] });
      return undefined;
    }
    const current = new Player(program, update);
    player.current = current;
    const observer = new ResizeObserver(resize);
    observer.observe(stage.current);
    resize();
    update(current);
    return () => {
      observer.disconnect();
      current.dispose();
      player.current = null;
      lastRunning.current = "";
      onRunning([]);
    };
  }, [program]);

  useEffect(() => {
    if (playRequest === handledRequest.current) return;
    handledRequest.current = playRequest;
    player.current?.restart();
  }, [playRequest, program]);

  /** Fit the canvas in the panel and match the screen's pixel density. */
  function resize() {
    if (!program || !canvas.current) return;
    const { clientWidth, clientHeight } = stage.current;
    const scale = Math.max(0.05, Math.min((clientWidth - 24) / program.width, (clientHeight - 24) / program.height));
    const width = program.width * scale;
    canvas.current.style.width = `${width}px`;
    canvas.current.width = Math.round(width * window.devicePixelRatio);
    canvas.current.height = Math.round(program.height * scale * window.devicePixelRatio);
    draw();
  }

  function trackPointer(event) {
    const box = canvas.current.getBoundingClientRect();
    setPointer({
      x: Math.round(((event.clientX - box.left) / box.width) * program.width),
      y: Math.round(((event.clientY - box.top) / box.height) * program.height),
    });
  }

  const current = player.current;
  const first = view.running[0];
  return (
    <section className="panel preview">
      <header>
        <h2>Preview canvas</h2>
        {program && <span className="muted">{program.width} × {program.height}{pointer && ` · cursor (${pointer.x}, ${pointer.y})`}</span>}
        <label className="check">
          <input type="checkbox" defaultChecked onChange={(event) => { showPaths.current = event.target.checked; draw(); }} />
          Show paths
        </label>
      </header>
      <div className="stage" ref={stage}>
        {program
          ? <canvas ref={canvas} role="img" aria-label="Animation preview" onPointerMove={trackPointer} onPointerLeave={() => setPointer(null)} />
          : <p className="empty">{emptyMessage}</p>}
      </div>
      <div className="controls">
        <button className="primary" disabled={!program} onClick={() => (view.playing ? current.pause() : current.play())}>
          {view.playing ? "Pause" : "Play"}
        </button>
        <button disabled={!program} onClick={() => current.restart()}>Restart</button>
        <input type="range" aria-label="Playback position" min="0" max={view.duration || 1} step="1" disabled={!program}
          value={view.time} onChange={(event) => current.seek(Number(event.target.value))} />
        <output>{clock(view.time)} / {clock(view.duration)}</output>
      </div>
      <p className="registers">
        {first
          ? <>PC {first.item.offset.toString(16).toUpperCase().padStart(4, "0")} {view.running.map(({ item }) => item.op).join(" + ")}
            {first.loop && ` · loop ${first.loop.iteration} of ${first.loop.count}`}</>
          : program ? (view.time >= view.duration ? "END reached" : "Ready") : "No program loaded"}
      </p>
    </section>
  );
}
