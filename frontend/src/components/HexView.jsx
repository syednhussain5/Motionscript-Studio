import { describe } from "../vm/loader.js";

const hex = (bytes) => [...bytes].map((byte) => byte.toString(16).toUpperCase().padStart(2, "0")).join(" ");
const MAX_ROWS = 2000;

/** The real bytes of the .msc file, split into header, palette and instructions. */
export default function HexView({ program, sourceMap, running, onLine }) {
  const { bytes, instructions, palette } = program;
  const payloadStart = 16 + palette.length * 3;
  const lines = new Map(sourceMap?.map((entry) => [entry.offset, entry.line]));
  const header = [
    [0, 4, "Magic", "MSC1"],
    [4, 1, "Format version", program.version],
    [5, 1, "Flags (reserved)", program.flags],
    [6, 2, "Canvas width", program.width],
    [8, 2, "Canvas height", program.height],
    [10, 2, "Palette count", palette.length],
    [12, 4, "Instruction length", program.payloadLength],
  ];
  const row = (offset, length, name, detail) => (
    <tr key={offset}><td className="number">{offset}</td><td><code>{hex(bytes.subarray(offset, offset + length))}</code></td><td>{name}</td><td>{detail}</td></tr>
  );

  return (
    <div className="columns hex">
      <div>
        <h3>Instruction stream ({program.payloadLength} bytes)</h3>
        <table>
          <thead><tr><th className="number">Offset</th><th>Bytes</th><th>Instruction</th><th>Operands</th>{sourceMap && <th className="number">Line</th>}</tr></thead>
          <tbody>{instructions.slice(0, MAX_ROWS).map((item) => (
            <tr key={item.offset} className={running.includes(item.offset) ? "running" : ""} onPointerEnter={() => onLine(lines.get(item.offset) ?? null)}>
              <td className="number">{payloadStart + item.offset}</td><td><code>{hex(item.bytes)}</code></td>
              <td><b>{item.op}</b></td><td>{describe(item)}</td>
              {sourceMap && <td className="number">{lines.get(item.offset)}</td>}
            </tr>
          ))}</tbody>
        </table>
      </div>
      <div>
        <h3>Header (16 bytes) and palette ({palette.length * 3} bytes)</h3>
        <table>
          <thead><tr><th className="number">Offset</th><th>Bytes</th><th>Field</th><th>Value</th></tr></thead>
          <tbody>
            {header.map((field) => row(...field))}
            {palette.map((rgb, id) => row(16 + id * 3, 3, `Color ${id}`,
              <><span className="swatch" style={{ background: `rgb(${rgb.join(",")})` }} />RGB ({rgb.join(", ")})</>))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
