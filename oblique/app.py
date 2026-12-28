
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QIcon
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QMainWindow

import oblique.engine
from oblique.bridge import DesktopBridge
from oblique.theme.tokens import ASSETS_DIR, LOGO_PATH

UI_HTML_PATH = ASSETS_DIR / "ui.html"


class _ObliqueWebView(QWebEngineView):
    """QWebEngineView that intercepts native OS file drops and forwards real local paths to DesktopBridge."""

    def __init__(self, bridge: DesktopBridge, parent=None) -> None:
        super().__init__(parent)
        self._bridge = bridge
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasUrls():
            paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
            if paths:
                self._bridge.emit_dropped_files(paths)
                event.acceptProposedAction()
                return
        super().dropEvent(event)


class ObliqueMainWindow(QMainWindow):
    """Desktop shell rendering the exact Oblique_Docs_redesign.html UI backed by local Python PDF engines."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Oblique Docs")
        self.resize(1320, 840)
        self.setMinimumSize(960, 640)

        if LOGO_PATH.exists():
            self.setWindowIcon(QIcon(str(LOGO_PATH)))

        self._bridge = DesktopBridge(self)
        self._channel = QWebChannel(self)
        self._channel.registerObject("desktop", self._bridge)

        self._view = _ObliqueWebView(self._bridge, self)
        self._view.page().setBackgroundColor(QColor("#14111f"))
        self._view.page().setWebChannel(self._channel)

        settings = self._view.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)

        self.setCentralWidget(self._view)

        self._pending_cli_files: list[Path] = []
        self._bridge.progressChanged.connect(self._push_progress)
        self._bridge.jobCompleted.connect(self._push_done)
        self._bridge.jobFailed.connect(self._push_fail)
        self._bridge.filesDropped.connect(self._push_drop)
        self._bridge.updateChecked.connect(self._push_update_check)
        self._bridge.updateProgress.connect(self._push_update_progress)
        self._bridge.updateError.connect(self._push_update_error)

        self._view.loadFinished.connect(self._on_loaded)
        self._view.setUrl(QUrl.fromLocalFile(str(UI_HTML_PATH)))

    def _push_progress(self, pct: int, msg: str) -> None:
        self._view.page().runJavaScript(
            f"window.__obliqueProgress && window.__obliqueProgress({int(pct)}, {json.dumps(msg)});"
        )

    def _push_done(self, payload_json: str) -> None:
        self._view.page().runJavaScript(
            f"window.__obliqueDone && window.__obliqueDone({payload_json});"
        )

    def _push_fail(self, err: str) -> None:
        self._view.page().runJavaScript(
            f"window.__obliqueFail && window.__obliqueFail({json.dumps(err)});"
        )

    def _push_drop(self, items_json: str) -> None:
        self._view.page().runJavaScript(
            f"window.__obliqueDrop && window.__obliqueDrop({items_json});"
        )

    def _push_update_check(self, info_json: str) -> None:
        self._view.page().runJavaScript(
            f"window.__obliqueUpdateCheck && window.__obliqueUpdateCheck({info_json});"
        )

    def _push_update_progress(self, pct: int, msg: str) -> None:
        self._view.page().runJavaScript(
            f"window.__obliqueUpdateProgress && window.__obliqueUpdateProgress({int(pct)}, {json.dumps(msg)});"
        )

    def _push_update_error(self, err: str) -> None:
        self._view.page().runJavaScript(
            f"window.__obliqueUpdateError && window.__obliqueUpdateError({json.dumps(err)});"
        )

    def _on_files_dropped_home(self, paths: list[Path]) -> None:
        """Accept files passed via CLI / Windows 'Open with Oblique Docs'."""
        self._pending_cli_files = paths
        if self._view.url().isValid():
            self._bridge.emit_dropped_files(paths)

    def _on_loaded(self, ok: bool) -> None:
        if ok and self._pending_cli_files:
            self._bridge.emit_dropped_files(self._pending_cli_files)
            self._pending_cli_files = []


def create_app(argv: list[str] | None = None):
    """Initialize QApplication for Oblique Docs."""
    import sys
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("Oblique Docs")
    app.setOrganizationName("ObliqueDocs")
    return app
