import { useRef } from "react";

const EXPORTS = [
  ["ms", "Source file (.ms)"],
  ["msc", "Compiled file (.msc)"],
  ["gif", "Animated GIF"],
  ["video", "Video (WebM)"],
];

export default function Toolbar({ title, unsaved, hasSource, exporting, onCompile, onRun, onSave, onSaveAs, onOpen, onExport }) {
  const menu = useRef(null);
  return (
    <nav className="toolbar" aria-label="Main">
      <h1>MotionScript Studio</h1>
      <div className="buttons">
        <button onClick={onCompile} disabled={!hasSource} title="Ctrl+B">Compile</button>
        <button className="primary" onClick={onRun} title="Ctrl+Enter">Run</button>
        <button onClick={onSave} disabled={!hasSource} title="Ctrl+S">Save</button>
        <button onClick={onSaveAs} disabled={!hasSource}>Save as</button>
        <button onClick={onOpen}>Open</button>
        <button popoverTarget="export-menu" disabled={exporting}>{exporting ? "Exporting…" : "Export"}</button>
        <div id="export-menu" popover="auto" ref={menu}>
          {EXPORTS.filter(([kind]) => hasSource || kind !== "ms").map(([kind, label]) => (
            <button key={kind} onClick={() => { menu.current.hidePopover(); onExport(kind); }}>{label}</button>
          ))}
        </div>
      </div>
      <span className="document">{title}{unsaved && " (unsaved)"}</span>
    </nav>
  );
}
