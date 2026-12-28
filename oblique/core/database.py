"""SQLite persistence for job history and application metadata."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path.home() / ".oblique_docs" / "oblique.db"


@dataclass
class JobRecord:
    id: int
    tool_id: str
    tool_name: str
    output_path: str
    output_name: str
    action_label: str
    pages: int
    status: str
    created_at: str


class ObliqueDatabase:
    """Lightweight local SQLite database for Oblique Docs job history."""

    def __init__(self, db_path: Path | None = None) -> None:
        self._db_path = db_path or DEFAULT_DB_PATH
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tool_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    input_files TEXT NOT NULL,
                    output_path TEXT NOT NULL,
                    output_name TEXT NOT NULL,
                    action_label TEXT NOT NULL,
                    pages INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'completed',
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def record_job(
        self,
        tool_id: str,
        tool_name: str,
        inputs: list[Path],
        output_path: Path | None,
        action_label: str,
        pages: int = 0,
        status: str = "completed",
    ) -> int:
        out_str = str(output_path) if output_path else ""
        out_name = output_path.name if output_path else ""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO jobs (
                    tool_id, tool_name, input_files, output_path,
                    output_name, action_label, pages, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tool_id,
                    tool_name,
                    json.dumps([str(p) for p in inputs]),
                    out_str,
                    out_name,
                    action_label,
                    pages,
                    status,
                    now,
                ),
            )
            conn.commit()
            return int(cur.lastrowid or 0)

    def recent_jobs(self, limit: int = 8) -> list[JobRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, tool_id, tool_name, output_path, output_name,
                       action_label, pages, status, created_at
                FROM jobs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            JobRecord(
                id=row["id"],
                tool_id=row["tool_id"],
                tool_name=row["tool_name"],
                output_path=row["output_path"],
                output_name=row["output_name"],
                action_label=row["action_label"],
                pages=row["pages"],
                status=row["status"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def stats(self) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(pages), 0) AS pages FROM jobs"
            ).fetchone()
        return {"total_jobs": row["cnt"], "total_pages": row["pages"]}


db = ObliqueDatabase()
