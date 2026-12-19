import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";

function Dialog({ title, onClose, children }) {
  const dialog = useRef(null);
  useEffect(() => { dialog.current.showModal(); }, []);
  return (
    <dialog ref={dialog} onClose={onClose} aria-label={title}>
      <header>
        <h2>{title}</h2>
        <button onClick={() => dialog.current.close()}>Close</button>
      </header>
      {children}
    </dialog>
  );
}

/** Open a saved project, an example or a file from the computer. */
export function OpenDialog({ unsaved, onClose, onSource, onBinary, onFile, onDeleted }) {
  const [projects, setProjects] = useState(null);
  const [examples, setExamples] = useState([]);
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(null);

  useEffect(() => {
    Promise.all([api.projects(), api.examples()])
      .then(([saved, samples]) => { setProjects(saved); setExamples(samples); })
      .catch((failure) => setError(failure.message));
  }, []);

  /** Run an action; close the dialog only if it worked. */
  async function attempt(action) {
    try {
      setError("");
      await action();
      onClose();
    } catch (failure) {
      setError(failure.message);
    }
  }

  async function remove(name) {
    if (deleting !== name) return setDeleting(name);
    try {
      await api.remove(name);
      setProjects((list) => list.filter((project) => project.name !== name));
      onDeleted(name);
    } catch (failure) {
      setError(failure.message);
    }
    setDeleting(null);
  }

  return (
    <Dialog title="Open" onClose={onClose}>
      {unsaved && <p className="notice">Your current source has unsaved changes. Opening something else discards them.</p>}
      {error && <p className="notice error" role="alert">{error}</p>}

      <h3>Saved projects</h3>
      {projects?.length === 0 && <p className="muted">Nothing saved yet.</p>}
      {projects?.length > 0 && (
        <table>
          <thead><tr><th>Name</th><th className="number">.ms</th><th className="number">.msc</th><th>Open</th><th /></tr></thead>
          <tbody>
            {projects.map((project) => (
              <tr key={project.name}>
                <td>{project.name}<br /><small className="muted">{new Date(project.updated_at).toLocaleString()}</small></td>
                <td className="number">{project.source_bytes} B</td>
                <td className="number">{project.binary_bytes === null ? "has errors" : `${project.binary_bytes} B`}</td>
                <td className="actions">
                  <button onClick={() => attempt(async () => onSource(await api.open(project.name)))}>Source</button>
                  <button disabled={project.binary_bytes === null}
                    onClick={() => attempt(async () => onBinary(project.binary_file, await api.openBinary(project.name)))}>
                    Compiled file
                  </button>
                </td>
                <td><button className="danger" onClick={() => remove(project.name)}>{deleting === project.name ? "Confirm delete" : "Delete"}</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h3>Examples</h3>
      <div className="actions wrap">
        {examples.map((name) => (
          <button key={name} onClick={() => attempt(async () => onSource({ source: await api.example(name), width: 320, height: 250 }))}>{name}</button>
        ))}
      </div>

      <h3>From this computer</h3>
      <input type="file" accept=".ms,.msc" aria-label="Choose a .ms or .msc file"
        onChange={(event) => event.target.files[0] && attempt(() => onFile(event.target.files[0]))} />
    </Dialog>
  );
}

export function SaveDialog({ initialName, onClose, onSave }) {
  const [name, setName] = useState(initialName);
  const [error, setError] = useState("");
  const [replace, setReplace] = useState(false);
  const input = useRef(null);

  // An opening dialog moves the focus to its first button; move it on to the name.
  useEffect(() => { input.current.select(); }, []);

  async function submit(event) {
    event.preventDefault();
    try {
      await onSave(name.trim(), replace);
      onClose();
    } catch (failure) {
      setReplace(failure.status === 409);
      setError(failure.status === 409 ? `${failure.message} Save again to replace it.` : failure.message);
    }
  }

  return (
    <Dialog title="Save project" onClose={onClose}>
      <form onSubmit={submit}>
        <label htmlFor="project-name">Project name</label>
        <input id="project-name" ref={input} value={name} maxLength={64} required
          onChange={(event) => { setName(event.target.value); setReplace(false); setError(""); }} />
        {error && <p className="notice error" role="alert">{error}</p>}
        <p className="muted">Saves the source (.ms) and, when it compiles, the bytecode (.msc) in the projects folder.</p>
        <button className="primary">{replace ? "Replace project" : "Save"}</button>
      </form>
    </Dialog>
  );
}
