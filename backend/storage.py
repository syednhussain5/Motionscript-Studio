"""Project storage: .ms and .msc files on disk, names and dates in SQLite.

The binary file is the real compiled program; the database only tracks it.
"""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .compiler import CompileResult

NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,62}[A-Za-z0-9_-]|[A-Za-z0-9]")
RESERVED_ON_WINDOWS = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)", re.IGNORECASE)

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    name         TEXT PRIMARY KEY COLLATE NOCASE,
    source_file  TEXT NOT NULL,
    binary_file  TEXT,
    width        INTEGER NOT NULL,
    height       INTEGER NOT NULL,
    source_bytes INTEGER NOT NULL,
    binary_bytes INTEGER,
    updated_at   TEXT NOT NULL
)
"""


class ProjectStore:
    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute(SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.folder / "projects.db")
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def valid_name(name: str) -> bool:
        return bool(NAME_PATTERN.fullmatch(name)) and not RESERVED_ON_WINDOWS.fullmatch(name)

    def list(self) -> list[dict]:
        with closing(self._connect()) as db:
            return [dict(row) for row in db.execute("SELECT * FROM projects ORDER BY updated_at DESC")]

    def get(self, name: str) -> dict | None:
        with closing(self._connect()) as db:
            row = db.execute("SELECT * FROM projects WHERE name = ?", (name,)).fetchone()
        return dict(row) if row else None

    def save(self, name: str, result: CompileResult, width: int, height: int) -> dict:
        """Write name.ms and, if the program is valid, name.msc and its source map.

        When the program has errors an older .msc is deleted, so a compiled
        file never disagrees with the source saved next to it.
        """
        existing = self.get(name)
        name = existing["name"] if existing else name
        source, binary = self._path(name, ".ms"), self._path(name, ".msc")
        source_map = self._path(name, ".msc.map")
        source.write_bytes(result.source.encode("utf-8"))
        if result.ok:
            binary.write_bytes(result.binary)
            source_map.write_text(json.dumps(result.source_map), encoding="utf-8")
        else:
            binary.unlink(missing_ok=True)
            source_map.unlink(missing_ok=True)

        row = (name, source.name, binary.name if result.ok else None, width, height,
               source.stat().st_size, len(result.binary) if result.ok else None,
               datetime.now(timezone.utc).isoformat(timespec="milliseconds"))
        with closing(self._connect()) as db, db:
            db.execute("INSERT OR REPLACE INTO projects VALUES (?, ?, ?, ?, ?, ?, ?, ?)", row)
        return self.get(name)

    def read_source(self, project: dict) -> str:
        return (self.folder / project["source_file"]).read_text(encoding="utf-8")

    def read_binary(self, project: dict) -> bytes:
        return (self.folder / project["binary_file"]).read_bytes()

    def delete(self, project: dict) -> None:
        for suffix in (".ms", ".msc", ".msc.map"):
            self._path(project["name"], suffix).unlink(missing_ok=True)
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM projects WHERE name = ?", (project["name"],))

    def _path(self, name: str, suffix: str) -> Path:
        return self.folder / (name + suffix)
