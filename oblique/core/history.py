"""Undo/Redo state stack and automatic local session recovery."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Generic, TypeVar

T = TypeVar("T")

DEFAULT_SESSION_PATH = Path.home() / ".oblique_docs" / "session.json"


class UndoStack(Generic[T]):
    """Simple immutable-snapshot Undo/Redo stack for document workspace edits."""

    def __init__(self, initial_state: T, max_depth: int = 50) -> None:
        self._stack: list[T] = [copy.deepcopy(initial_state)]
        self._index = 0
        self._max_depth = max_depth

    @property
    def current(self) -> T:
        return copy.deepcopy(self._stack[self._index])

    @property
    def can_undo(self) -> bool:
        return self._index > 0

    @property
    def can_redo(self) -> bool:
        return self._index < len(self._stack) - 1

    def push(self, state: T) -> None:
        self._stack = self._stack[: self._index + 1]
        self._stack.append(copy.deepcopy(state))
        if len(self._stack) > self._max_depth:
            self._stack.pop(0)
        self._index = len(self._stack) - 1

    def undo(self) -> T:
        if self.can_undo:
            self._index -= 1
        return self.current

    def redo(self) -> T:
        if self.can_redo:
            self._index += 1
        return self.current

    def reset(self, state: T) -> None:
        self._stack = [copy.deepcopy(state)]
        self._index = 0


@dataclass
class TabSnapshot:
    file_path: str
    page_order: list[int] = field(default_factory=list)
    rotations: dict[str, int] = field(default_factory=dict)


class SessionRecovery:
    """Persists open document tabs and unsaved page edits for crash/restart recovery."""

    def __init__(self, session_path: Path | None = None) -> None:
        self._path = session_path or DEFAULT_SESSION_PATH
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def save(self, tabs: list[TabSnapshot], active_index: int = 0) -> None:
        payload: dict[str, Any] = {
            "active_index": active_index,
            "tabs": [
                {
                    "file_path": t.file_path,
                    "page_order": t.page_order,
                    "rotations": t.rotations,
                }
                for t in tabs
            ],
        }
        self._path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def load(self) -> tuple[list[TabSnapshot], int]:
        if not self._path.exists():
            return [], 0
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            tabs = [
                TabSnapshot(
                    file_path=item["file_path"],
                    page_order=list(item.get("page_order", [])),
                    rotations={str(k): int(v) for k, v in item.get("rotations", {}).items()},
                )
                for item in data.get("tabs", [])
                if Path(item.get("file_path", "")).exists()
            ]
            active = int(data.get("active_index", 0))
            if tabs:
                active = max(0, min(active, len(tabs) - 1))
            else:
                active = 0
            return tabs, active
        except Exception:
            return [], 0

    def clear(self) -> None:
        if self._path.exists():
            self._path.unlink()


session_recovery = SessionRecovery()
