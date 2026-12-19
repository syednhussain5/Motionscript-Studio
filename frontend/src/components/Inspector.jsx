import { useState } from "react";
import AstView from "./AstView.jsx";
import HexView from "./HexView.jsx";
import MetricsView from "./MetricsView.jsx";

const TABS = ["Tokens", "AST", "Symbols", "IR", "Optimized IR", "Hex", "Errors", "Metrics"];

/** Shows the output of every compiler phase. Pointing at a row marks its source line. */
export default function Inspector({ tab, onTab, result, program, errors, runningOffsets, sourceMap, stale, timing, onLine, onGoTo }) {
  const available = { Hex: program, Errors: true, Metrics: program };
  const content = () => {
    if (tab === "Errors") return <Errors items={errors} onGoTo={onGoTo} />;
    if (tab === "Hex" && program) return <HexView program={program} sourceMap={sourceMap} running={runningOffsets} onLine={onLine} />;
    if (tab === "Metrics" && program) return <MetricsView result={result} program={program} timing={timing} />;
    if (!result) {
      return <p className="empty">{program
        ? "This program was opened from a .msc file. The bytecode plays without its source, so this stage is not available."
        : "Select Compile to see this stage."}</p>;
    }
    if (tab === "Tokens") return <Tokens items={result.tokens} onLine={onLine} />;
    if (tab === "AST") return <AstView statements={result.ast} onLine={onLine} />;
    if (!result.ok) return <p className="empty">The program has errors, so compilation stopped before this stage.</p>;
    if (tab === "Symbols") return <Symbols result={result} onLine={onLine} />;
    if (tab === "IR") return <Ir result={result} onLine={onLine} />;
    if (tab === "Optimized IR") return <OptimizedIr result={result} onLine={onLine} />;
    return null;
  };
  const errorCount = errors.filter((item) => item.severity === "error").length;

  return (
    <section className="panel inspector">
      <header>
        <h2>Inspector</h2>
        <div role="tablist" aria-label="Compiler stages">
          {TABS.map((name) => (
            <button key={name} role="tab" aria-selected={tab === name} onClick={() => onTab(name)}
              className={!result && !available[name] ? "unavailable" : ""}>
              {name}{name === "Errors" && errorCount > 0 && <span className="badge">{errorCount}</span>}
            </button>
          ))}
        </div>
        {stale && <span className="stale">Source changed since the last compile</span>}
      </header>
      <div className="inspector-body" role="tabpanel" aria-label={tab} onPointerLeave={() => onLine(null)}>{content()}</div>
    </section>
  );
}

const TOKEN_NAMES = {
  keyword: "Keyword", identifier: "Identifier", integer: "Integer", unit: "Time unit",
  string: "String", operator: "Operator", punctuation: "Punctuation", newline: "Newline",
};
const MAX_ROWS = 2000;

function Tokens({ items, onLine }) {
  const [byCategory, setByCategory] = useState(false);
  const groups = Object.keys(TOKEN_NAMES)
    .map((kind) => [kind, items.filter((token) => token.kind === kind)])
    .filter(([, tokens]) => tokens.length);
  return (
    <>
      <div className="tab-tools">
        <span>{items.length} tokens</span>
        <label className="check"><input type="checkbox" checked={byCategory} onChange={(e) => setByCategory(e.target.checked)} />Group by category</label>
      </div>
      {byCategory ? (
        <table>
          <thead><tr><th>Token category</th><th className="number">Count</th><th>Lexemes</th></tr></thead>
          <tbody>{groups.map(([kind, tokens]) => (
            <tr key={kind}><td>{TOKEN_NAMES[kind]}</td><td className="number">{tokens.length}</td>
              <td><code>{[...new Set(tokens.map((token) => token.lexeme))].join("  ")}</code></td></tr>
          ))}</tbody>
        </table>
      ) : (
        <table>
          <thead><tr><th className="number">Line</th><th className="number">Column</th><th>Category</th><th>Lexeme</th></tr></thead>
          <tbody>{items.slice(0, MAX_ROWS).map((token, index) => (
            <tr key={index} onPointerEnter={() => onLine(token.line)}>
              <td className="number">{token.line}</td><td className="number">{token.column}</td>
              <td><span className={`token ${token.kind}`}>{TOKEN_NAMES[token.kind]}</span></td><td><code>{token.lexeme}</code></td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </>
  );
}

const hexColor = (rgb) => `#${rgb.map((part) => part.toString(16).padStart(2, "0")).join("").toUpperCase()}`;

function Symbols({ result, onLine }) {
  return (
    <div className="columns">
      <div>
        <h3>Symbol table</h3>
        <table>
          <thead><tr><th>Object</th><th className="number">ID</th><th>Type</th><th>Initial state</th><th className="number">Line</th></tr></thead>
          <tbody>{result.symbols.map((symbol) => (
            <tr key={symbol.id} onPointerEnter={() => onLine(symbol.line)}>
              <td><code>{symbol.name}</code></td><td className="number">{symbol.id}</td><td>{symbol.type}</td>
              <td>{symbol.initial}</td><td className="number">{symbol.line}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <div>
        <h3>Palette</h3>
        {result.palette.length === 0 ? <p className="muted">No colors are used, so every object stays black.</p> : (
          <table>
            <thead><tr><th className="number">ID</th><th>Color</th><th>RGB</th></tr></thead>
            <tbody>{result.palette.map((rgb, id) => (
              <tr key={id}><td className="number">{id}</td>
                <td><span className="swatch" style={{ background: hexColor(rgb) }} />{hexColor(rgb)}</td><td>({rgb.join(", ")})</td></tr>
            ))}</tbody>
          </table>
        )}
      </div>
    </div>
  );
}

function Code({ items, marks = {}, onLine, title }) {
  return (
    <div>
      <h3>{title}</h3>
      <ol className="code">{items.slice(0, MAX_ROWS).map((item) => (
        <li key={item.uid} className={marks[item.uid] ?? ""} onPointerEnter={() => onLine(item.line)}>
          <b>{item.op}</b> {item.operands}
        </li>
      ))}</ol>
    </div>
  );
}

function ChangeTable({ rows, empty }) {
  if (rows.length === 0) return <p className="muted">{empty}</p>;
  return (
    <table>
      <thead><tr>{rows[0].pass && <th>Optimization</th>}<th className="number">Line</th><th>Before</th><th>After</th></tr></thead>
      <tbody>{rows.slice(0, MAX_ROWS).map((row, index) => (
        <tr key={index}>{row.pass && <td>{row.pass}</td>}<td className="number">{row.line || "–"}</td>
          <td><code>{row.before}</code></td><td><code>{row.after}</code></td></tr>
      ))}</tbody>
    </table>
  );
}

function Ir({ result, onLine }) {
  return (
    <div className="columns">
      <Code title={`Intermediate instructions (${result.ir.length})`} items={result.ir} onLine={onLine} />
      <div>
        <h3>Constant folding</h3>
        <ChangeTable rows={result.folds} empty="No constant expressions to evaluate: every operand is already a number." />
      </div>
    </div>
  );
}

function OptimizedIr({ result, onLine }) {
  const after = new Map(result.optimized_ir.map((item) => [item.uid, `${item.op} ${item.operands}`]));
  const marks = {};
  for (const item of result.ir) {
    if (!after.has(item.uid)) marks[item.uid] = "removed";
    else if (after.get(item.uid) !== `${item.op} ${item.operands}`) marks[item.uid] = "changed";
  }
  return (
    <div className="columns three">
      <Code title={`Before (${result.ir.length})`} items={result.ir} marks={marks} onLine={onLine} />
      <Code title={`After (${result.optimized_ir.length})`} items={result.optimized_ir} onLine={onLine}
        marks={Object.fromEntries(Object.entries(marks).filter(([, mark]) => mark === "changed"))} />
      <div>
        <h3>What changed</h3>
        <ChangeTable rows={result.optimizations} empty="Nothing to simplify: the instructions are already minimal." />
      </div>
    </div>
  );
}

function Errors({ items, onGoTo }) {
  if (items.length === 0) return <p className="empty">No errors.</p>;
  return items.map((item, index) => (
    <button key={index} className={`diagnostic ${item.severity}`} onClick={() => onGoTo(item)}>
      <strong>{item.phase} {item.severity}</strong>
      <pre>{item.text}</pre>
    </button>
  ));
}
