"""HTTP service: compiles source, stores projects and serves the editor."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .compiler import compile_source
from .compiler.limits import CANVAS_SIZE, MAX_SOURCE_CHARS
from .storage import ProjectStore

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
EDITOR = ROOT / "frontend" / "dist"

app = FastAPI(title="MotionScript Studio")
store = ProjectStore(Path(os.environ.get("MOTIONSCRIPT_PROJECTS", ROOT / "projects")))


class Program(BaseModel):
    source: str = Field(max_length=MAX_SOURCE_CHARS)
    width: int = Field(320, ge=CANVAS_SIZE[0], le=CANVAS_SIZE[1])
    height: int = Field(250, ge=CANVAS_SIZE[0], le=CANVAS_SIZE[1])


class SaveRequest(Program):
    overwrite: bool = False


def find_project(name: str) -> dict:
    project = store.get(name)
    if project is None:
        raise HTTPException(404, f"There is no project called '{name}'.")
    return project


@app.middleware("http")
async def check_for_updates(request, call_next):
    """Make the browser ask for a newer version instead of reusing an old page."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.post("/api/compile")
def compile_program(program: Program) -> dict:
    return compile_source(program.source, program.width, program.height).to_dict()


@app.get("/api/examples")
def list_examples() -> list[str]:
    return sorted(path.stem for path in EXAMPLES.glob("*.ms"))


@app.get("/api/examples/{name}", response_class=PlainTextResponse)
def read_example(name: str) -> str:
    if name not in list_examples():
        raise HTTPException(404, f"There is no example called '{name}'.")
    return (EXAMPLES / f"{name}.ms").read_text(encoding="utf-8")


@app.get("/api/projects")
def list_projects() -> list[dict]:
    return store.list()


@app.put("/api/projects/{name}")
def save_project(name: str, request: SaveRequest) -> dict:
    if not store.valid_name(name):
        raise HTTPException(400, "Use letters, digits, spaces, '-' and '_' in the project name.")
    if store.get(name) and not request.overwrite:
        raise HTTPException(409, f"A project called '{name}' already exists.")
    result = compile_source(request.source, request.width, request.height)
    return store.save(name, result, request.width, request.height)


@app.get("/api/projects/{name}")
def open_project(name: str) -> dict:
    project = find_project(name)
    try:
        return {**project, "source": store.read_source(project)}
    except FileNotFoundError:
        raise HTTPException(410, f"{project['source_file']} is missing from the projects folder.")


@app.get("/api/projects/{name}/binary")
def open_binary(name: str) -> Response:
    """Return the stored .msc bytes. The source file is never read here."""
    project = find_project(name)
    if project["binary_file"] is None:
        raise HTTPException(404, f"'{name}' was saved with errors, so it has no compiled file.")
    try:
        return Response(store.read_binary(project), media_type="application/octet-stream")
    except FileNotFoundError:
        raise HTTPException(410, f"{project['binary_file']} is missing from the projects folder.")


@app.delete("/api/projects/{name}", status_code=204)
def delete_project(name: str) -> Response:
    store.delete(find_project(name))
    return Response(status_code=204)


if EDITOR.is_dir():
    app.mount("/", StaticFiles(directory=EDITOR, html=True), name="editor")
