"""Optional local Watch Folder service that automatically processes newly added PDFs."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, Signal

from oblique.core.paths import get_downloads_dir
from oblique.core.registry import JobResult, registry


class WatchFolderService(QObject):
    """Watches a local folder and automatically compresses newly dropped PDFs into Downloads."""

    file_processed = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._watcher = QFileSystemWatcher(self)
        self._watcher.directoryChanged.connect(self._on_dir_changed)
        self._watched_dir: Path | None = None
        self._output_dir: Path = get_downloads_dir()
        self._seen: set[Path] = set()

    @property
    def watched_dir(self) -> Path | None:
        return self._watched_dir

    def set_output_dir(self, path: Path) -> None:
        self._output_dir = path

    def start(self, folder: Path) -> None:
        self.stop()
        if not folder.exists() or not folder.is_dir():
            return
        self._watched_dir = folder
        self._seen = {p for p in folder.glob("*.pdf")}
        self._watcher.addPath(str(folder))

    def stop(self) -> None:
        if self._watched_dir is not None:
            self._watcher.removePath(str(self._watched_dir))
            self._watched_dir = None
        self._seen.clear()

    def _on_dir_changed(self, _path: str) -> None:
        if self._watched_dir is None:
            return
        current_pdfs = {p for p in self._watched_dir.glob("*.pdf")}
        new_pdfs = sorted(current_pdfs - self._seen)
        self._seen = current_pdfs
        engine = registry.get_engine("compress")
        if engine is None:
            return
        for pdf in new_pdfs:
            try:
                res = engine.run([pdf], {"quality": "Balanced", "output_dir": str(self._output_dir)})
                self.file_processed.emit(res)
            except Exception:
                continue
