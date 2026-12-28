"""Shared high-DPI PDF page renderer using PySide6.QtPdf (batch-optimized, single document open)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QImage, QPainter

try:
    from PySide6.QtPdf import QPdfDocument
except Exception:
    QPdfDocument = None


def _composite_white(raw: QImage) -> QImage:
    white = QImage(raw.size(), QImage.Format.Format_RGB32)
    white.fill(QColor("#FFFFFF"))
    painter = QPainter(white)
    painter.drawImage(0, 0, raw)
    painter.end()
    return white


def _fit_page_size(doc: Any, page_index: int, max_w: int, max_h: int) -> QSize:
    pt = doc.pagePointSize(page_index)
    pw, ph = float(pt.width()), float(pt.height())
    if pw <= 0 or ph <= 0:
        return QSize(max_w, max_h)
    scale = min(max_w / pw, max_h / ph)
    return QSize(max(1, int(round(pw * scale))), max(1, int(round(ph * scale))))


def render_pdf_page_image(
    path: Path,
    page_index: int = 0,
    width: int = 440,
    height: int = 586,
) -> QImage | None:
    """Render a single PDF page onto a crisp white QImage preserving exact aspect ratio."""
    if QPdfDocument is None or not path.exists() or path.suffix.lower() != ".pdf":
        return None
    try:
        doc = QPdfDocument()
        status = doc.load(str(path))
        if status != QPdfDocument.Error.None_ or page_index >= doc.pageCount():
            doc.close()
            return None
        target = _fit_page_size(doc, page_index, width, height)
        raw = doc.render(page_index, target)
        doc.close()
        if raw.isNull():
            return None
        return _composite_white(raw)
    except Exception:
        return None


def iter_pdf_page_images(
    path: Path,
    width: int = 1240,
    height: int = 1754,
    max_pages: int | None = None,
) -> Iterator[tuple[int, QImage]]:
    """Open a PDF once and yield (page_index, QImage) pairs preserving exact aspect ratio."""
    if QPdfDocument is None or not path.exists() or path.suffix.lower() != ".pdf":
        return
    doc = QPdfDocument()
    try:
        status = doc.load(str(path))
        if status != QPdfDocument.Error.None_:
            return
        count = doc.pageCount() if max_pages is None else min(doc.pageCount(), max_pages)
        for idx in range(count):
            target = _fit_page_size(doc, idx, width, height)
            raw = doc.render(idx, target)
            if not raw.isNull():
                yield idx, _composite_white(raw)
    finally:
        doc.close()
