"""QWebChannel desktop bridge connecting Oblique_Docs_redesign.html to all 30 real Python PDF engines."""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from PySide6.QtCore import QBuffer, QIODevice, QObject, QThread, Signal, Slot
from PySide6.QtWidgets import QApplication, QFileDialog, QWidget
from pypdf import PdfReader

from oblique import __version__
import oblique.engine
from oblique.core.database import db
from oblique.core.paths import get_downloads_dir
from oblique.core.registry import JobResult, registry
from oblique.core.updater import check_for_updates, download_update, launch_update_installer
from oblique.engine.worker import ToolJobWorker


class _UpdateCheckWorker(QThread):
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, feed_url: str, parent=None) -> None:
        super().__init__(parent)
        self._feed_url = feed_url

    def run(self) -> None:
        try:
            info = check_for_updates(self._feed_url)
            self.done.emit(
                json.dumps(
                    {
                        "available": info.available,
                        "currentVersion": info.current_version,
                        "latestVersion": info.latest_version,
                        "notes": info.notes,
                        "downloadUrl": info.download_url,
                        "sha256": info.sha256,
                        "filename": info.filename,
                    }
                )
            )
        except Exception as exc:
            self.failed.emit(str(exc))


class _UpdateDownloadWorker(QThread):
    progress = Signal(int, str)
    ready = Signal(str)
    failed = Signal(str)

    def __init__(self, url: str, sha256: str, filename: str, parent=None) -> None:
        super().__init__(parent)
        self._url = url
        self._sha256 = sha256
        self._filename = filename

    def run(self) -> None:
        try:
            path = download_update(
                self._url,
                expected_sha256=self._sha256,
                filename=self._filename,
                on_progress=lambda pct, msg: self.progress.emit(pct, msg),
            )
            self.ready.emit(str(path))
        except Exception as exc:
            self.failed.emit(str(exc))

TOOL_NAME_TO_ID: dict[str, str] = {
    "Merge": "merge",
    "Split": "split",
    "Remove pages": "remove-pages",
    "Extract pages": "extract-pages",
    "Reorder pages": "reorder-pages",
    "Scan to PDF": "scan-to-pdf",
    "Compress": "compress",
    "Repair": "repair",
    "OCR": "ocr",
    "JPG to PDF": "jpg-to-pdf",
    "Word to PDF": "word-to-pdf",
    "PowerPoint to PDF": "ppt-to-pdf",
    "Excel to PDF": "excel-to-pdf",
    "HTML to PDF": "html-to-pdf",
    "PDF to JPG": "pdf-to-jpg",
    "PDF to Word": "pdf-to-word",
    "PDF to PowerPoint": "pdf-to-ppt",
    "PDF to Excel": "pdf-to-excel",
    "PDF to PDF/A": "pdf-to-pdfa",
    "Rotate": "rotate",
    "Page numbers": "page-numbers",
    "Watermark": "watermark",
    "Crop": "crop",
    "Edit text and images": "edit-pdf",
    "Forms": "forms",
    "Unlock": "unlock",
    "Protect": "protect",
    "Sign": "sign",
    "Redact": "redact",
    "Compare": "compare",
}


class DesktopBridge(QObject):
    """Exposed to JavaScript as `window.desktop` via QWebChannel."""

    progressChanged = Signal(int, str)
    jobCompleted = Signal(str)
    jobFailed = Signal(str)
    filesDropped = Signal(str)
    updateChecked = Signal(str)
    updateProgress = Signal(int, str)
    updateError = Signal(str)

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self._window = window
        self._worker: ToolJobWorker | None = None
        self._update_check_worker: _UpdateCheckWorker | None = None
        self._update_dl_worker: _UpdateDownloadWorker | None = None
        self._active_tool_name: str = ""
        self._active_inputs: list[Path] = []
        self._last_output: Path | None = None
        self._thumb_cache: dict[str, list[str]] = {}

    @Slot(str, int, result=str)
    def getPageThumbnails(self, path_str: str, max_pages: int = 24) -> str:
        """Render and cache real PDF page thumbnails as base64 JPEG data URIs."""
        if not path_str:
            return "[]"
        if path_str in self._thumb_cache:
            cached = self._thumb_cache[path_str]
            if len(cached) >= max_pages or getattr(self, "_thumb_complete", {}).get(path_str):
                return json.dumps(cached[:max_pages])

        p = Path(path_str)
        if not p.exists():
            return "[]"

        thumbs: list[str] = []
        suffix = p.suffix.lower()

        if suffix == ".pdf":
            from oblique.ui.pdf_render import iter_pdf_page_images

            for _idx, img in iter_pdf_page_images(p, width=420, height=560, max_pages=max_pages):
                buf = QBuffer()
                buf.open(QIODevice.OpenModeFlag.WriteOnly)
                img.save(buf, "PNG")
                b64 = base64.b64encode(bytes(buf.data())).decode("ascii")
                thumbs.append(f"data:image/png;base64,{b64}")
        elif suffix in (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif"):
            from PySide6.QtCore import Qt
            from PySide6.QtGui import QImage

            img = QImage(str(p))
            if not img.isNull():
                scaled = img.scaled(
                    420,
                    560,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                buf = QBuffer()
                buf.open(QIODevice.OpenModeFlag.WriteOnly)
                scaled.save(buf, "PNG")
                b64 = base64.b64encode(bytes(buf.data())).decode("ascii")
                thumbs.append(f"data:image/png;base64,{b64}")

        self._thumb_cache[path_str] = thumbs
        if not hasattr(self, "_thumb_complete"):
            self._thumb_complete: dict[str, bool] = {}
        if len(thumbs) < max_pages:
            self._thumb_complete[path_str] = True
        return json.dumps(thumbs)

    @Slot(str, result=str)
    def getPagePreview(self, path_str: str) -> str:
        """Render a crisp HiDPI lossless PNG preview of page 1 for doc-stage tools."""
        if not path_str:
            return ""
        p = Path(path_str)
        if not p.exists() or p.suffix.lower() != ".pdf":
            return ""
        from oblique.ui.pdf_render import render_pdf_page_image

        img = render_pdf_page_image(p, page_index=0, width=1100, height=1466)
        if img is None or img.isNull():
            return ""
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        b64 = base64.b64encode(bytes(buf.data())).decode("ascii")
        return f"data:image/png;base64,{b64}"

    @Slot(result=str)
    def getDefaultSaveFolder(self) -> str:
        return str(get_downloads_dir())

    @Slot(str, result=str)
    def pickFiles(self, tool_name: str) -> str:
        """Open native Windows file dialog and return JSON list of {path, name, pages}."""
        filter_str = "PDF Files (*.pdf);;All Files (*.*)"
        if tool_name == "Compress":
            filter_str = (
                "All Supported Files (*.pdf *.jpg *.jpeg *.png *.webp *.bmp *.docx *.pptx *.xlsx);;"
                "PDF Files (*.pdf);;Images (*.jpg *.jpeg *.png *.webp *.bmp);;"
                "Office Documents (*.docx *.pptx *.xlsx);;All Files (*.*)"
            )
        elif tool_name in ("JPG to PDF", "Scan to PDF"):
            filter_str = "Images & PDFs (*.jpg *.jpeg *.png *.bmp *.pdf);;All Files (*.*)"
        elif tool_name == "Compare":
            filter_str = "PDF & Word Documents (*.pdf *.docx *.doc);;PDF Files (*.pdf);;Word Documents (*.docx *.doc);;All Files (*.*)"
        elif tool_name == "Word to PDF":
            filter_str = "Word Documents (*.docx *.doc);;All Files (*.*)"
        elif tool_name == "PowerPoint to PDF":
            filter_str = "PowerPoint (*.pptx *.ppt);;All Files (*.*)"
        elif tool_name == "Excel to PDF":
            filter_str = "Excel Spreadsheets (*.xlsx *.xls);;All Files (*.*)"
        elif tool_name == "HTML to PDF":
            filter_str = "HTML Files (*.html *.htm);;All Files (*.*)"

        paths, _ = QFileDialog.getOpenFileNames(
            self._window,
            "Choose files",
            str(get_downloads_dir()),
            filter_str,
        )
        return json.dumps(self._describe_paths([Path(p) for p in paths]))

    def _describe_paths(self, paths: list[Path]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for p in paths:
            if not p.exists():
                continue
            page_count = 0
            if p.suffix.lower() == ".pdf":
                try:
                    with p.open("rb") as fh:
                        head = fh.read(5)
                    if head == b"%PDF-":
                        reader = PdfReader(str(p), strict=False)
                        if not reader.is_encrypted:
                            page_count = len(reader.pages)
                except Exception:
                    page_count = 0
            items.append({"path": str(p), "name": p.name, "pages": page_count})
        return items

    def emit_dropped_files(self, paths: list[Path]) -> None:
        described = self._describe_paths(paths)
        if described:
            self.filesDropped.emit(json.dumps(described))

    @Slot(str, str, str)
    def runTool(self, tool_name: str, file_paths_json: str, options_json: str) -> None:
        """Execute a real local PDF engine in a background QThread."""
        tool_id = TOOL_NAME_TO_ID.get(tool_name)
        engine = registry.get_engine(tool_id) if tool_id else None
        if engine is None:
            self.jobFailed.emit(f"Tool '{tool_name}' is not available.")
            return

        try:
            raw_paths = json.loads(file_paths_json) if file_paths_json else []
            opts = json.loads(options_json) if options_json else {}
        except Exception as exc:
            self.jobFailed.emit(str(exc))
            return

        inputs = [Path(p) for p in raw_paths if p and Path(p).exists()]
        if not inputs:
            self.jobFailed.emit("Please choose a real file from your computer first.")
            return

        non_pdf_tools = {"compress", "compare", "jpg-to-pdf", "scan-to-pdf", "word-to-pdf", "ppt-to-pdf", "excel-to-pdf", "html-to-pdf"}
        if tool_id not in non_pdf_tools:
            bad = [p.name for p in inputs if p.suffix.lower() != ".pdf"]
            if bad:
                self.jobFailed.emit(f"Please choose a PDF file for {tool_name} ({bad[0]} is not a PDF).")
                return

        out_dir = str(opts.get("output_dir") or "").strip()
        if not out_dir or out_dir.lower() == "documents":
            opts["output_dir"] = str(get_downloads_dir())

        self._normalize_options(tool_id or "", opts)

        if tool_id in ("ocr", "pdf-to-jpg") and inputs:
            from oblique.ui.pdf_render import iter_pdf_page_images

            tmp_dir = Path(tempfile.mkdtemp(prefix="oblique_render_"))
            pre_by_file: dict[str, list[str]] = {}
            for f_idx, pdf_in in enumerate(inputs):
                if pdf_in.suffix.lower() != ".pdf":
                    continue
                imgs: list[str] = []
                for idx, img in iter_pdf_page_images(pdf_in, width=1240, height=1754):
                    p = tmp_dir / f"f{f_idx:03d}_page_{idx:04d}.png"
                    img.save(str(p), "PNG")
                    imgs.append(str(p))
                pre_by_file[str(pdf_in)] = imgs
            opts["_pre_rendered_by_file"] = pre_by_file
            opts["_pre_rendered_images"] = pre_by_file.get(str(inputs[0]), [])
            opts["_pre_rendered_dir"] = str(tmp_dir)

        if tool_id == "compare":
            opts["_defer_pdf_render"] = True

        self._active_tool_name = tool_name
        self._active_inputs = inputs
        self._worker = ToolJobWorker(engine=engine, inputs=inputs, options=opts, parent=self)
        self._worker.progress.connect(self.progressChanged.emit)
        self._worker.completed.connect(self._on_completed)
        self._worker.failed.connect(self.jobFailed.emit)
        self._worker.start()

    @Slot()
    def cancelJob(self) -> None:
        if self._worker and self._worker.isRunning():
            self._worker.requestInterruption()

    def _normalize_options(self, tool_id: str, opts: dict[str, Any]) -> None:
        if "Output name" in opts:
            opts["output_name"] = opts["Output name"]
        if "Quality" in opts:
            q = str(opts["Quality"]).lower()
            opts["quality"] = "Smallest" if "small" in q else "Balanced"
        if "Pages" in opts and not opts.get("pages"):
            opts["pages"] = opts["Pages"]
        if "Watermark text" in opts:
            opts["text"] = opts["Watermark text"]
        if "Opacity" in opts:
            try:
                opts["opacity"] = float(str(opts["Opacity"]).replace("%", "").strip()) / 100.0
            except ValueError:
                pass
        if "Your name" in opts:
            opts["signer"] = opts["Your name"] or "Signed with Oblique Docs"
        if "New password" in opts:
            opts["password"] = opts["New password"]
        if "Current password" in opts:
            opts["password"] = opts["Current password"]
        if "Margin to trim" in opts:
            m_map = {"Small": 18.0, "Medium": 36.0, "Large": 54.0}
            opts["margin_pt"] = m_map.get(str(opts["Margin to trim"]), 36.0)
        if "Size" in opts:
            opts["font_size"] = opts["Size"]
        if tool_id == "rotate" and not opts.get("angle"):
            opts["angle"] = 90

    def _on_completed(self, result: JobResult) -> None:
        deferred_html = result.metadata.pop("_deferred_html", None)
        deferred_out = result.metadata.pop("_deferred_out_path", None)
        if deferred_html and deferred_out:
            from oblique.engine.compare_report import render_html_to_pdf

            pages = render_html_to_pdf(deferred_html, Path(deferred_out))
            result.metadata["pages"] = pages

        self._last_output = result.output_path
        tool_id = TOOL_NAME_TO_ID.get(self._active_tool_name, self._active_tool_name)
        db.record_job(
            tool_id=tool_id,
            tool_name=self._active_tool_name,
            inputs=self._active_inputs,
            output_path=result.output_path,
            action_label=result.action_label,
            pages=int(result.metadata.get("pages", 0)),
        )
        payload = {
            "title": result.title,
            "subtitle": result.subtitle,
            "summary": result.summary,
            "outputPath": str(result.output_path) if result.output_path else "",
            "outputName": result.output_path.name if result.output_path else "",
        }
        self.jobCompleted.emit(json.dumps(payload))

    @Slot(str)
    def openOutputFile(self, path_str: str) -> None:
        try:
            p = Path(path_str) if path_str else self._last_output
            if p and p.exists():
                if sys.platform == "win32":
                    os.startfile(str(p))
                else:
                    subprocess.Popen(["xdg-open", str(p)])
        except Exception:
            pass

    @Slot(str)
    def showInFolder(self, path_str: str) -> None:
        try:
            p = Path(path_str) if path_str else self._last_output
            if p and p.exists():
                if sys.platform == "win32":
                    subprocess.Popen(["explorer", "/select,", str(p)])
                else:
                    target = p if p.is_dir() else p.parent
                    subprocess.Popen(["xdg-open", str(target)])
        except Exception:
            pass

    @Slot(result=bool)
    def hasCompletedTutorial(self) -> bool:
        state_file = Path.home() / ".oblique_docs" / "state.json"
        if state_file.exists():
            try:
                data = json.loads(state_file.read_text(encoding="utf-8"))
                if data.get("tutorial_completed"):
                    return True
            except Exception:
                pass
        try:
            if db.recent_jobs(limit=1):
                self.markTutorialCompleted()
                return True
        except Exception:
            pass
        return False

    @Slot()
    def markTutorialCompleted(self) -> None:
        state_dir = Path.home() / ".oblique_docs"
        state_dir.mkdir(parents=True, exist_ok=True)
        state_file = state_dir / "state.json"
        data: dict[str, Any] = {}
        if state_file.exists():
            try:
                data = json.loads(state_file.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        data["tutorial_completed"] = True
        state_file.write_text(json.dumps(data, indent=2), encoding="utf-8")

    @Slot(result=str)
    def getAppVersion(self) -> str:
        return __version__

    @Slot(str)
    def checkForUpdates(self, feed_url: str) -> None:
        if self._update_check_worker and self._update_check_worker.isRunning():
            return
        self._update_check_worker = _UpdateCheckWorker(feed_url, parent=self)
        self._update_check_worker.done.connect(self.updateChecked.emit)
        self._update_check_worker.failed.connect(self.updateError.emit)
        self._update_check_worker.start()

    @Slot(str, str, str)
    def downloadAndInstallUpdate(self, download_url: str, sha256: str, filename: str) -> None:
        if self._update_dl_worker and self._update_dl_worker.isRunning():
            return
        self._update_dl_worker = _UpdateDownloadWorker(download_url, sha256, filename, parent=self)
        self._update_dl_worker.progress.connect(self.updateProgress.emit)
        self._update_dl_worker.ready.connect(self._on_update_ready)
        self._update_dl_worker.failed.connect(self.updateError.emit)
        self._update_dl_worker.start()

    def _on_update_ready(self, installer_path_str: str) -> None:
        try:
            launch_update_installer(Path(installer_path_str))
            self.updateProgress.emit(100, "Installing update and restarting...")
            app = QApplication.instance()
            if app is not None:
                app.quit()
        except Exception as exc:
            self.updateError.emit(str(exc))

    @Slot()
    def minimize(self) -> None:
        self._window.showMinimized()

    @Slot()
    def maximize(self) -> None:
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()

    @Slot()
    def close(self) -> None:
        self._window.close()
