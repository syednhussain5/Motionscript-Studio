import { useMemo } from "react";
import { fromBase64 } from "../api.js";
import { load } from "../vm/loader.js";
import { analyse, compareStates } from "../vm/machine.js";

const PHASES = { lexer: "Lexer", parser: "Parser", semantic: "Semantic analyzer", ir: "IR generator", optimizer: "Optimizer", codegen: "Code generator" };

function SizeBars({ rows }) {
  const largest = Math.max(...rows.map(([, bytes]) => bytes), 1);
  return (
    <div className="bars">{rows.map(([label, bytes, tone]) => (
      <div key={label}><span>{label}</span><i><i className={tone} style={{ width: `${(bytes / largest) * 100}%` }} /></i><b>{bytes} B</b></div>
    ))}</div>
  );
}

function Facts({ rows }) {
  return <table><tbody>{rows.map(([name, value]) => <tr key={name}><td>{name}</td><td className="number">{value}</td></tr>)}</tbody></table>;
}

/** Measured sizes, instruction counts, timings and the optimization check. */
export default function MetricsView({ result, program, timing }) {
  const sections = [["Header", 16, "blue"], ["Palette", program.palette.length * 3, "gold"], ["Instructions", program.payloadLength, "teal"]];
  const total = program.bytes.length;
  const metrics = result?.metrics;
  // Run both versions in the real virtual machine and compare what they show.
  const check = useMemo(
    () => result?.ok && compareStates(load(fromBase64(result.unoptimized_binary)), program),
    [result, program],
  );
  const duration = useMemo(() => analyse(program).duration, [program]);
  const saved = metrics && metrics.source_bytes - metrics.file_bytes;

  return (
    <div className="columns three">
      <div>
        <h3>File size</h3>
        {metrics && <SizeBars rows={[
          ["Source (.ms)", metrics.source_bytes, "blue"],
          ["Unoptimized bytecode", metrics.unoptimized_payload, "muted-bar"],
          ["Optimized bytecode", metrics.payload, "gold"],
          ["Full .msc file", metrics.file_bytes, "teal"],
        ]} />}
        {metrics && <p>{saved >= 0
          ? `The .msc file is ${((saved / metrics.source_bytes) * 100).toFixed(1)}% smaller than the source (${saved} fewer bytes).`
          : `The .msc file is ${-saved} bytes larger than the source. Very short programs do not recover the 16-byte header.`}</p>}
        <h3>On-disk structure ({total} bytes)</h3>
        <div className="structure">{sections.map(([name, size, tone]) => size > 0 &&
          <span key={name} className={tone} style={{ flexGrow: size }} title={`${name}: ${size} bytes`} />)}</div>
        <ul className="legend">{sections.map(([name, size, tone]) => <li key={name}><i className={tone} />{name}: {size} B</li>)}</ul>
      </div>
      <div>
        <h3>Compilation</h3>
        {metrics ? <Facts rows={[
          ["IR instructions before", metrics.ir_count],
          ["IR instructions after", metrics.optimized_ir_count],
          ...Object.entries(result.timings).map(([phase, ms]) => [PHASES[phase], `${ms.toFixed(3)} ms`]),
          ["Total compile time", `${metrics.compile_ms.toFixed(3)} ms`],
        ]} /> : <p className="muted">Opened from a compiled file; nothing was compiled.</p>}
      </div>
      <div>
        <h3>Optimization check</h3>
        {check ? <p className={check.equal ? "pass" : "fail"}>{check.equal
          ? `Same scene in all ${check.samples} sampled moments, with and without optimization.`
          : `The optimized program behaves differently: ${check.reason}.`}</p>
          : <p className="muted">Needs a program compiled from source.</p>}
        <h3>Playback timing</h3>
        <Facts rows={[
          ["Programmed duration", `${duration} ms`],
          ["Measured duration", timing ? `${timing.measured.toFixed(1)} ms` : "Play to the end"],
          ["Difference", timing ? `${(timing.measured - timing.expected).toFixed(1)} ms` : "–"],
        ]} />
        <p className="muted">Measured when an animation plays from start to end without a pause. The last frame can arrive up to one screen refresh late.</p>
      </div>
    </div>
  );
}
