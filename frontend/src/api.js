// Calls to the Python compiler service.

async function request(path, options) {
  let response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch {
    throw new Error("The compiler service is not running. Start it with run.py and try again.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = typeof body.detail === "string" ? body.detail : "The request was not accepted.";
    throw Object.assign(new Error(detail), { status: response.status });
  }
  return response;
}

const json = (method, body) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});
const project = (name) => `/projects/${encodeURIComponent(name)}`;

export const api = {
  compile: async (program) => (await request("/compile", json("POST", program))).json(),
  examples: async () => (await request("/examples")).json(),
  example: async (name) => (await request(`/examples/${encodeURIComponent(name)}`)).text(),
  projects: async () => (await request("/projects")).json(),
  open: async (name) => (await request(project(name))).json(),
  openBinary: async (name) => new Uint8Array(await (await request(`${project(name)}/binary`)).arrayBuffer()),
  save: async (name, program) => (await request(project(name), json("PUT", program))).json(),
  remove: (name) => request(project(name), { method: "DELETE" }),
};

export const fromBase64 = (text) => Uint8Array.from(atob(text), (char) => char.charCodeAt(0));

export function download(name, data) {
  const url = URL.createObjectURL(data instanceof Blob ? data : new Blob([data]));
  const link = Object.assign(document.createElement("a"), { href: url, download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
