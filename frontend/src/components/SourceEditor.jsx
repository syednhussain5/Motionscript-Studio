import { useEffect, useRef } from "react";
import { LANGUAGE, monaco } from "../monaco.js";

/**
 * The live source editor. Monaco owns the text while the user types, so
 * `initialValue` is only read once; opening another file mounts a new editor.
 * `highlight` marks lines: { kind: "running" | "linked", lines: number[] }.
 */
export default function SourceEditor({ initialValue, onChange, diagnostics, highlight, reveal }) {
  const host = useRef(null);
  const editor = useRef(null);
  const marks = useRef(null);
  const changed = useRef(onChange);
  changed.current = onChange;

  useEffect(() => {
    const instance = monaco.editor.create(host.current, {
      value: initialValue,
      language: LANGUAGE,
      theme: LANGUAGE,
      automaticLayout: true,
      minimap: { enabled: false },
      scrollBeyondLastLine: false,
      fontSize: 14,
      lineHeight: 22,
      fontFamily: '"Cascadia Code", Consolas, "DejaVu Sans Mono", monospace',
      tabSize: 2,
      padding: { top: 10, bottom: 10 },
      wordBasedSuggestions: "off",
      acceptSuggestionOnEnter: "smart",
      fixedOverflowWidgets: true,
      ariaLabel: "MotionScript source",
    });
    instance.getModel().setEOL(monaco.editor.EndOfLineSequence.LF);
    instance.onDidChangeModelContent(() => changed.current(instance.getValue()));
    editor.current = instance;
    marks.current = instance.createDecorationsCollection();
    return () => {
      instance.getModel().dispose();
      instance.dispose();
    };
  }, []);

  useEffect(() => {
    monaco.editor.setModelMarkers(editor.current.getModel(), LANGUAGE, diagnostics.map((d) => ({
      severity: d.severity === "error" ? monaco.MarkerSeverity.Error : monaco.MarkerSeverity.Warning,
      message: d.note ? `${d.message}\n${d.note}` : d.message,
      startLineNumber: d.line,
      endLineNumber: d.line,
      startColumn: d.column,
      endColumn: d.column + d.length,
    })));
  }, [diagnostics]);

  useEffect(() => {
    marks.current.set((highlight?.lines ?? []).map((line) => ({
      range: new monaco.Range(line, 1, line, 1),
      options: { isWholeLine: true, className: `line-${highlight.kind}` },
    })));
  }, [highlight]);

  useEffect(() => {
    if (!reveal) return;
    editor.current.setPosition({ lineNumber: reveal.line, column: reveal.column ?? 1 });
    editor.current.revealLineInCenterIfOutsideViewport(reveal.line);
    editor.current.focus();
  }, [reveal]);

  return <div className="editor" ref={host} />;
}
