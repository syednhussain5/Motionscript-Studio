import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, download, fromBase64 } from "./api.js";
import { OpenDialog, SaveDialog } from "./components/Dialogs.jsx";
import Inspector from "./components/Inspector.jsx";
import PreviewPanel from "./components/PreviewPanel.jsx";
import SourceEditor from "./components/SourceEditor.jsx";
import Toolbar from "./components/Toolbar.jsx";
import { exportGif, exportVideo } from "./vm/exporter.js";
import { load } from "./vm/loader.js";

const SAMPLE = `CREATE CIRCLE BALL AT (50, 100) RADIUS 20
COLOR BALL RED
MOVE BALL TO (250, 100) IN 2 SECONDS
MOVE BALL TO (250, 200) IN 1 SECOND
WAIT 1 SECOND`;
const NEW_DOCUMENT = { source: SAMPLE, width: 320, height: 250 };
const LIVE_CHECK_DELAY = 350;

const same = (a, b) => a && b && a.source === b.source && a.width === b.width && a.height === b.height;

export default function App() {
  const [doc, setDoc] = useState(NEW_DOCUMENT);          // what the editor shows
  const [saved, setSaved] = useState(NEW_DOCUMENT);      // what was last saved or opened
  const [openCount, setOpenCount] = useState(0);         // a new number gives the next file a fresh editor
  const [project, setProject] = useState("");
  const [binaryName, setBinaryName] = useState("");      // set while playing a .msc without source
  const [compiled, setCompiled] = useState(null);        // { doc, result } of the last Compile
  const [program, setProgram] = useState(null);          // decoded .msc given to the player
  const [diagnostics, setDiagnostics] = useState([]);
  const [tab, setTab] = useState("Tokens");
  const [dialog, setDialog] = useState("");
  const [status, setStatus] = useState({ text: "Ready", tone: "" });
  const [playRequest, setPlayRequest] = useState(0);
  const [running, setRunning] = useState([]);
  const [linkedLine, setLinkedLine] = useState(null);
  const [reveal, setReveal] = useState(null);
  const [timing, setTiming] = useState(null);
  const [exporting, setExporting] = useState(false);

  const latest = useRef(doc);
  latest.current = doc;
  const result = compiled?.result ?? null;
  const stale = Boolean(compiled) && !same(compiled.doc, doc);
  const unsaved = !binaryName && !same(doc, saved);
  const baseName = binaryName.replace(/\.msc$/i, "") || project || "animation";

  // Check the program shortly after typing stops, to mark errors in the editor.
  useEffect(() => {
    if (binaryName) return undefined;
    const timer = setTimeout(async () => {
      try {
        const checked = await api.compile(doc);
        if (latest.current === doc) setDiagnostics(checked.diagnostics);
      } catch (error) {
        setStatus({ text: error.message, tone: "error" });
      }
    }, LIVE_CHECK_DELAY);
    return () => clearTimeout(timer);
  }, [doc, binaryName]);

  useEffect(() => {
    if (!unsaved) return undefined;
    const warn = (event) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsaved]);

  /** Compile the source. Returns the loaded program, or null if it was rejected. */
  async function compile() {
    try {
      const output = await api.compile(doc);
      const loaded = output.ok ? load(fromBase64(output.binary)) : null;
      setCompiled({ doc, result: output });
      setDiagnostics(output.diagnostics);
      setProgram(loaded);
      setTiming(null);
      if (loaded) {
        if (tab === "Errors") setTab("Tokens");
        setStatus({ text: `Compiled in ${output.metrics.compile_ms.toFixed(2)} ms: ${output.metrics.source_bytes} source bytes to a ${output.metrics.file_bytes}-byte file`, tone: "success" });
      } else {
        const count = output.diagnostics.filter((item) => item.severity === "error").length;
        setTab("Errors");
        setStatus({ text: `${count} error${count === 1 ? "" : "s"}. No compiled file was produced.`, tone: "error" });
      }
      return loaded;
    } catch (error) {
      setStatus({ text: error.message, tone: "error" });
      return null;
    }
  }

  async function run() {
    if (binaryName || (program && !stale) || (await compile())) setPlayRequest((number) => number + 1);
  }

  function openSource(next, name = "") {
    const opened = { source: next.source, width: next.width, height: next.height };
    setDoc(opened);
    setSaved(opened);
    setOpenCount((count) => count + 1);
    setProject(name);
    setBinaryName("");
    setCompiled(null);
    setProgram(null);
    setDiagnostics([]);
    setTab("Tokens");
    setStatus({ text: name ? `Opened ${name}.ms` : "Opened. Select Run to compile and play.", tone: "" });
  }

  /** Play a compiled file on its own: nothing is parsed and no source is loaded. */
  function openBinary(name, bytes) {
    const loaded = load(bytes);                           // throws when the file is malformed
    setBinaryName(name);
    setProject("");
    setCompiled(null);
    setDiagnostics([]);
    setProgram(loaded);
    setTiming(null);
    setTab("Hex");
    setStatus({ text: `Loaded ${name} (${bytes.length} bytes) without source`, tone: "success" });
  }

  async function openFile(file) {
    if (/\.msc$/i.test(file.name)) return openBinary(file.name, new Uint8Array(await file.arrayBuffer()));
    if (!/\.ms$/i.test(file.name)) throw new Error("Choose a .ms or .msc file.");
    return openSource({ source: (await file.text()).replace(/\r\n?/g, "\n"), width: 320, height: 250 }, "");
  }

  async function save(name, overwrite) {
    const row = await api.save(name, { ...doc, overwrite });
    setProject(row.name);
    setSaved(doc);
    setStatus(row.binary_file
      ? { text: `Saved ${row.source_file} and ${row.binary_file}`, tone: "success" }
      : { text: `Saved ${row.source_file}. It has errors, so there is no .msc file.`, tone: "error" });
  }

  function saveCurrent() {
    if (!project) return setDialog("save");
    return save(project, true).catch((error) => setStatus({ text: error.message, tone: "error" }));
  }

  async function exportAs(kind) {
    const exportFile = (extension, data) => {
      download(`${baseName}.${extension}`, data);
      setStatus({ text: `Exported ${baseName}.${extension}`, tone: "success" });
    };
    if (kind === "ms") return exportFile("ms", doc.source);
    const current = binaryName || !stale ? program : null;
    const ready = current ?? (await compile());
    if (!ready) return undefined;
    if (kind === "msc") return exportFile("msc", ready.bytes);
    setExporting(true);
    const label = kind === "gif" ? "GIF" : "video";
    try {
      const write = kind === "gif" ? exportGif : exportVideo;
      const output = await write(ready, (done) => setStatus({ text: `Exporting ${label}: ${Math.round(done * 100)}%`, tone: "" }));
      exportFile(output.extension, output.blob);
    } catch (error) {
      setStatus({ text: error.message, tone: "error" });
    }
    return setExporting(false);
  }

  const actions = { compile, run, save: saveCurrent };
  const shortcuts = useRef(actions);
  shortcuts.current = actions;
  useEffect(() => {
    function onKey(event) {
      if (!(event.ctrlKey || event.metaKey)) return;
      const action = { Enter: "run", b: "compile", s: "save" }[event.key];
      if (!action) return;
      event.preventDefault();
      event.stopPropagation();
      shortcuts.current[action]();
    }
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, []);

  // The source map turns the running instructions into lines to mark in the editor.
  const highlight = useMemo(() => {
    if (stale || binaryName) return null;
    if (linkedLine) return { kind: "linked", lines: [linkedLine] };
    const lines = result?.source_map.filter((entry) => running.includes(entry.offset)).map((entry) => entry.line) ?? [];
    return { kind: "running", lines };
  }, [linkedLine, running, result, stale, binaryName]);

  const changeSource = useCallback((source) => {
    setDoc((current) => (current.source === source ? current : { ...current, source }));
  }, []);

  return (
    <div className="app">
      <Toolbar
        title={binaryName || (project ? `${project}.ms` : "Untitled")}
        unsaved={unsaved}
        hasSource={!binaryName}
        exporting={exporting}
        onCompile={compile}
        onRun={run}
        onSave={saveCurrent}
        onSaveAs={() => setDialog("save")}
        onOpen={() => setDialog("open")}
        onExport={exportAs}
      />
      <main>
        <section className="panel source">
          <header>
            <h2>Source editor</h2>
            {!binaryName && <CanvasSize doc={doc} onChange={(size) => setDoc((current) => ({ ...current, ...size }))} />}
          </header>
          {binaryName ? (
            <div className="empty binary">
              <p><strong>{binaryName}</strong> is playing from its bytecode alone.</p>
              <p>A compiled file does not contain the source text, so there is nothing to edit.</p>
              <button className="primary" onClick={() => openSource(NEW_DOCUMENT)}>Start a new source file</button>
            </div>
          ) : (
            <SourceEditor key={openCount} initialValue={doc.source} onChange={changeSource} diagnostics={diagnostics} highlight={highlight} reveal={reveal} />
          )}
        </section>
        <PreviewPanel
          program={program}
          playRequest={playRequest}
          emptyMessage={result && !result.ok ? "The last compile was rejected, so there is nothing to play. See the Errors tab." : "Select Run to compile the source and play it here."}
          onRunning={setRunning}
          onTiming={setTiming}
        />
        <Inspector
          tab={tab}
          onTab={setTab}
          result={result}
          program={program}
          errors={diagnostics}
          runningOffsets={running}
          sourceMap={result?.source_map}
          stale={stale}
          timing={timing}
          onLine={setLinkedLine}
          onGoTo={(item) => setReveal({ line: item.line, column: item.column })}
        />
      </main>
      <footer className={status.tone} role="status">{status.text}</footer>

      {dialog === "open" && (
        <OpenDialog
          unsaved={unsaved}
          onClose={() => setDialog("")}
          onSource={(opened) => openSource(opened, opened.name)}
          onBinary={openBinary}
          onFile={openFile}
          onDeleted={(name) => { if (name === project) { setProject(""); setSaved(null); } }}
        />
      )}
      {dialog === "save" && <SaveDialog initialName={project} onClose={() => setDialog("")} onSave={save} />}
    </div>
  );
}

/** Canvas width and height; stored in the .msc header, not in the language. */
function CanvasSize({ doc, onChange }) {
  const field = (name) => (
    <input
      key={`${name}${doc[name]}`}
      type="number" min="1" max="4096" aria-label={`Canvas ${name}`} defaultValue={doc[name]}
      onBlur={(event) => {
        const value = Math.min(4096, Math.max(1, Math.round(Number(event.target.value)) || doc[name]));
        event.target.value = value;
        if (value !== doc[name]) onChange({ [name]: value });
      }}
      onKeyDown={(event) => event.key === "Enter" && event.currentTarget.blur()}
    />
  );
  return <div className="canvas-size">Canvas {field("width")} × {field("height")}</div>;
}
