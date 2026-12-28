"""Background QThread worker for running BaseToolEngine jobs with automatic ProcessingReport generation."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, Signal

from oblique.core.registry import BaseToolEngine, JobResult, registry
from oblique.core.reports import ProcessingReport


def _friendly_error(exc: Exception) -> str:
    if isinstance(exc, ValueError):
        return str(exc)
    if isinstance(exc, PermissionError):
        return "Could not access or save the file. Close it if it is open in another app, or choose a different save folder."
    if isinstance(exc, FileNotFoundError):
        return "One of the selected files could not be found. It may have been moved or renamed."
    if isinstance(exc, MemoryError):
        return "This file is too large to process all at once. Try processing fewer files at a time."
    if isinstance(exc, OSError):
        return "A file system error occurred while reading or saving. Check disk space and folder permissions."
    msg = str(exc).strip()
    lower = msg.lower()
    if "stream has ended unexpectedly" in lower or "eof marker" in lower or "invalid pdf" in lower:
        return "This file does not appear to be a valid PDF, or it may be damaged."
    if "encrypted" in lower or "password" in lower:
        return "This PDF is password-protected. Unlock it first, then try again."
    if "timed out" in lower or "timeout" in lower:
        return "The operation took too long and was stopped. Try again with a smaller file."
    if not msg or len(msg) > 160 or "traceback" in lower or "\\" in msg:
        return "Could not complete this action on the selected file. Please check the file and try again."
    return msg


class ToolJobWorker(QThread):
    progress = Signal(int, str)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        engine: BaseToolEngine,
        inputs: list[Path],
        options: dict[str, Any],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._engine = engine
        self._inputs = inputs
        self._options = options

    def run(self) -> None:
        started = time.perf_counter()
        input_bytes = sum(p.stat().st_size for p in self._inputs if p.exists())
        self.progress.emit(15, "Reading files...")
        try:
            result: JobResult = self._engine.run(
                self._inputs,
                self._options,
                on_progress=lambda pct, msg: self.progress.emit(max(15, pct), msg),
            )
            self.progress.emit(100, "Done")
            elapsed = time.perf_counter() - started
            output_bytes = (
                result.output_path.stat().st_size
                if result.output_path and result.output_path.exists() and result.output_path.is_file()
                else 0
            )
            spec = registry.get_tool(self._engine.tool_id)
            report = ProcessingReport(
                tool_name=spec.name if spec else self._engine.tool_id,
                input_names=[p.name for p in self._inputs],
                input_bytes=input_bytes,
                output_path=result.output_path,
                output_bytes=output_bytes,
                pages=int(result.metadata.get("pages", 0)),
                duration_seconds=elapsed,
            )
            result.metadata["report"] = report
            self.completed.emit(result)
        except Exception as exc:
            self.failed.emit(_friendly_error(exc))
