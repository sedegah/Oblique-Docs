"""End-to-end tests for Oblique Docs (all local engines, Inspector, Compare, Undo/Redo, Reports, Fonts, UI)."""

from __future__ import annotations

import os
import zipfile
from pathlib import Path

from pypdf import PdfReader, PdfWriter

import oblique.engine
from oblique.core.database import ObliqueDatabase
from oblique.core.history import SessionRecovery, TabSnapshot, UndoStack
from oblique.core.inspector import inspect_document, scrub_metadata
from oblique.core.registry import registry
from oblique.core.reports import ProcessingReport
from oblique.engine.merge import inspect_pdf
from oblique.engine.pdf_overlay import make_text_overlay_page


def _create_sample_pdf(path: Path, num_pages: int, text: str = "Oblique Docs Sample") -> Path:
    writer = PdfWriter()
    for i in range(1, num_pages + 1):
        page = writer.add_blank_page(width=612, height=792)
        overlay = make_text_overlay_page(612, 792, f"{text} Page {i}", x=54, y=720)
        page.merge_page(overlay)
    writer.add_metadata({"/Author": "Test Author", "/Title": "Sample Doc"})
    with path.open("wb") as f:
        writer.write(f)
    return path


def test_registry_has_all_local_tools_and_zero_ai():
    tools = registry.all_tools()
    tool_ids = {t.id for t in tools}
    assert "summarize" not in tool_ids
    assert "translate" not in tool_ids
    assert len(registry.intentions) == 5
    missing = [t.id for t in tools if t.id != "inspect" and registry.get_engine(t.id) is None]
    assert missing == [], f"Missing engines: {missing}"


def test_inspector_and_metadata_scrubbing(tmp_path: Path):
    pdf = _create_sample_pdf(tmp_path / "meta.pdf", 2, "Confidential text")
    rep = inspect_document(pdf)
    assert rep.page_count == 2
    assert rep.has_searchable_text is True
    assert rep.metadata.get("Author") == "Test Author"
    assert len(rep.accessibility_checks) == 4

    clean_path = scrub_metadata(pdf, tmp_path)
    assert clean_path.exists()
    clean_rep = inspect_document(clean_path)
    assert "Author" not in clean_rep.metadata


def test_document_profiles_and_watch_folder(tmp_path: Path):
    from oblique.core.profiles import apply_profile
    from oblique.core.watch_folder import WatchFolderService

    pdf = _create_sample_pdf(tmp_path / "profile_src.pdf", 2, "Profile test")
    for pid in ("email", "archive", "clean"):
        res = apply_profile(pid, pdf, tmp_path)
        assert res.output_path is not None and res.output_path.exists()

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from oblique.app import create_app

    create_app([])
    watch_dir = tmp_path / "inbox"
    watch_dir.mkdir()
    svc = WatchFolderService()
    svc.set_output_dir(tmp_path)
    svc.start(watch_dir)
    assert svc.watched_dir == watch_dir
    svc.stop()
    assert svc.watched_dir is None


def test_undo_redo_and_session_recovery(tmp_path: Path):
    stack = UndoStack([0, 1, 2])
    assert not stack.can_undo
    stack.push([0, 2])
    stack.push([2, 0])
    assert stack.can_undo
    assert stack.undo() == [0, 2]
    assert stack.undo() == [0, 1, 2]
    assert stack.redo() == [0, 2]

    pdf = _create_sample_pdf(tmp_path / "tab1.pdf", 2)
    rec = SessionRecovery(tmp_path / "session.json")
    rec.save([TabSnapshot(file_path=str(pdf), page_order=[1, 0], rotations={"0": 90})], active_index=0)
    tabs, active = rec.load()
    assert len(tabs) == 1
    assert active == 0
    assert tabs[0].page_order == [1, 0]


def test_processing_report_export(tmp_path: Path):
    out_pdf = _create_sample_pdf(tmp_path / "compressed.pdf", 2)
    report = ProcessingReport(
        tool_name="Compress",
        input_names=["big.pdf"],
        input_bytes=10_000,
        output_path=out_pdf,
        output_bytes=4_000,
        pages=2,
        duration_seconds=0.42,
    )
    assert "60% smaller" in report.size_change_label
    txt = report.export_text(tmp_path)
    assert txt.exists()
    assert "Compress" in txt.read_text(encoding="utf-8")


def test_merge_with_custom_page_plan(tmp_path: Path):
    from oblique.core.paths import get_downloads_dir

    assert get_downloads_dir().name == "Oblique"
    a = _create_sample_pdf(tmp_path / "docA.pdf", 2, "Alpha")
    b = _create_sample_pdf(tmp_path / "docB.pdf", 2, "Beta")
    eng = registry.get_engine("merge")
    assert eng is not None
    res = eng.run(
        [a, b],
        {
            "output_dir": str(tmp_path),
            "output_name": "Interleaved.pdf",
            "page_plan": [
                {"file_index": 0, "page_index": 0},
                {"file_index": 1, "page_index": 1},
                {"file_index": 0, "page_index": 1},
            ],
        },
    )
    assert res.output_path is not None and res.output_path.exists()
    reader = PdfReader(str(res.output_path))
    assert len(reader.pages) == 3
    assert "Alpha Page 1" in (reader.pages[0].extract_text() or "")
    assert "Beta Page 2" in (reader.pages[1].extract_text() or "")
    assert "Alpha Page 2" in (reader.pages[2].extract_text() or "")


def test_batch_conversion_multiple_files(tmp_path: Path):
    p1 = _create_sample_pdf(tmp_path / "one.pdf", 1, "First")
    p2 = _create_sample_pdf(tmp_path / "two.pdf", 1, "Second")
    out_dir = tmp_path / "out"
    res = registry.get_engine("pdf-to-excel").run([p1, p2], {"output_dir": str(out_dir)})
    assert res.metadata.get("files") == 2
    assert (out_dir / "one.xlsx").exists()
    assert (out_dir / "two.xlsx").exists()

    h1 = tmp_path / "a.html"
    h2 = tmp_path / "b.html"
    h1.write_text("<h1>Hello A</h1>", encoding="utf-8")
    h2.write_text("<h1>Hello B</h1>", encoding="utf-8")
    res2 = registry.get_engine("html-to-pdf").run([h1, h2], {"output_dir": str(out_dir)})
    assert res2.metadata.get("files") == 2
    assert (out_dir / "a.pdf").exists()
    assert (out_dir / "b.pdf").exists()

    import xml.etree.ElementTree as ET

    res3 = registry.get_engine("pdf-to-ppt").run([p1, p2], {"output_dir": str(out_dir)})
    assert res3.metadata.get("files") == 2
    pptx1 = out_dir / "one.pptx"
    pptx2 = out_dir / "two.pptx"
    assert pptx1.exists() and pptx2.exists()
    with zipfile.ZipFile(pptx1) as zf:
        names = set(zf.namelist())
        assert "ppt/presentation.xml" in names
        assert "ppt/theme/theme1.xml" in names
        assert "ppt/slides/slide1.xml" in names
        for name in names:
            if name.endswith(".xml") or name.endswith(".rels"):
                ET.fromstring(zf.read(name))


def test_multi_format_batch_compress(tmp_path: Path):
    from PySide6.QtGui import QColor, QImage

    pdf = _create_sample_pdf(tmp_path / "doc.pdf", 2, "Compress test")
    img_path = tmp_path / "photo.png"
    img = QImage(400, 300, QImage.Format.Format_RGB32)
    img.fill(QColor("#9D95F0"))
    img.save(str(img_path), "PNG")

    txt_path = tmp_path / "notes.txt"
    txt_path.write_text("Oblique Docs " * 500, encoding="utf-8")

    out_dir = tmp_path / "compressed_out"
    res = registry.get_engine("compress").run(
        [pdf, img_path, txt_path],
        {"output_dir": str(out_dir), "quality": "Smallest"},
    )
    assert res.metadata.get("files") == 3
    assert (out_dir / "doc-compressed.pdf").exists()
    assert (out_dir / "photo-compressed.jpg").exists()
    assert (out_dir / "notes-compressed.zip").exists()


def test_compare_branded_pdf_output(tmp_path: Path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from oblique.app import create_app
    from oblique.core.updater import is_newer_version

    create_app([])
    assert is_newer_version("0.2.0", "0.1.0") is True
    assert is_newer_version("0.1.0", "0.1.0") is False
    assert is_newer_version("1.0.0", "0.9.9") is True

    a = _create_sample_pdf(tmp_path / "v1.pdf", 2, "Contract Original")
    b = _create_sample_pdf(tmp_path / "v2.pdf", 2, "Contract Revised")
    res = registry.get_engine("compare").run([a, b], {"output_dir": str(tmp_path)})
    assert res.output_path is not None and res.output_path.exists()
    assert res.output_path.suffix.lower() == ".pdf"
    reader = PdfReader(str(res.output_path))
    assert len(reader.pages) >= 1
    assert res.metadata.get("modified", 0) >= 1

    from oblique.engine.convert import _write_minimal_docx

    w1 = tmp_path / "draft1.docx"
    w2 = tmp_path / "draft2.docx"
    _write_minimal_docx(["Payment due in 30 days", "Client: Northwind"], w1)
    _write_minimal_docx(["Payment due in 14 days", "Client: Northwind"], w2)
    res_w = registry.get_engine("compare").run([w1, w2], {"output_dir": str(tmp_path)})
    assert res_w.output_path is not None and res_w.output_path.exists()
    assert res_w.metadata.get("modified", 0) == 1


def test_sqlite_job_database(tmp_path: Path):
    test_db = ObliqueDatabase(tmp_path / "test.db")
    job_id = test_db.record_job(
        tool_id="merge",
        tool_name="Merge",
        inputs=[tmp_path / "a.pdf", tmp_path / "b.pdf"],
        output_path=tmp_path / "out.pdf",
        action_label="merged",
        pages=5,
    )
    assert job_id >= 1
    assert test_db.recent_jobs()[0].output_name == "out.pdf"


def test_all_local_engines_end_to_end(tmp_path: Path):
    pdf1 = _create_sample_pdf(tmp_path / "a.pdf", 2, "Account number 12345")
    pdf2 = _create_sample_pdf(tmp_path / "b.pdf", 3, "Account number 99999")

    merged = registry.get_engine("merge").run([pdf1, pdf2], {"output_dir": tmp_path, "output_name": "merged.pdf"})
    assert inspect_pdf(merged.output_path).pages == 5

    assert registry.get_engine("split").run([merged.output_path], {"output_dir": tmp_path}).metadata["pages"] == 5
    assert inspect_pdf(registry.get_engine("extract-pages").run([merged.output_path], {"output_dir": tmp_path, "pages": "1, 4-5"}).output_path).pages == 3
    assert inspect_pdf(registry.get_engine("remove-pages").run([merged.output_path], {"output_dir": tmp_path, "pages": "2, 3"}).output_path).pages == 3
    assert inspect_pdf(registry.get_engine("reorder-pages").run([merged.output_path], {"output_dir": tmp_path, "order": [4, 0, 2], "rotations": {0: 90}}).output_path).pages == 3
    assert registry.get_engine("scan-to-pdf").run([pdf1], {"output_dir": tmp_path}).output_path.exists()

    assert registry.get_engine("compress").run([pdf1], {"output_dir": tmp_path}).output_path.exists()
    assert registry.get_engine("repair").run([pdf1], {"output_dir": tmp_path}).output_path.exists()
    assert registry.get_engine("ocr").run([pdf1], {"output_dir": tmp_path}).output_path.exists()

    docx_res = registry.get_engine("pdf-to-word").run([pdf1], {"output_dir": tmp_path})
    xlsx_res = registry.get_engine("pdf-to-excel").run([pdf1], {"output_dir": tmp_path})
    assert zipfile.is_zipfile(docx_res.output_path)
    assert zipfile.is_zipfile(xlsx_res.output_path)
    assert registry.get_engine("pdf-to-ppt").run([pdf1], {"output_dir": tmp_path}).output_path.exists()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from oblique.app import create_app
    create_app([])
    jpg_res = registry.get_engine("pdf-to-jpg").run([pdf1], {"output_dir": tmp_path})
    assert jpg_res.output_path.exists() and jpg_res.output_path.suffix.lower() == ".jpg"
    assert registry.get_engine("pdf-to-pdfa").run([pdf1], {"output_dir": tmp_path}).output_path.exists()
    assert registry.get_engine("pdf-to-markdown").run([pdf1], {"output_dir": tmp_path}).output_path.exists()

    html_file = tmp_path / "sample.html"
    html_file.write_text("<h1>Oblique Docs</h1>", encoding="utf-8")
    assert registry.get_engine("html-to-pdf").run([html_file], {"output_dir": tmp_path}).output_path.exists()
    assert registry.get_engine("word-to-pdf").run([docx_res.output_path], {"output_dir": tmp_path}).output_path.exists()
    assert registry.get_engine("excel-to-pdf").run([xlsx_res.output_path], {"output_dir": tmp_path}).output_path.exists()
    assert registry.get_engine("ppt-to-pdf").run([docx_res.output_path], {"output_dir": tmp_path}).output_path.exists()

    for edit_id in ("rotate", "page-numbers", "watermark", "crop", "edit-pdf", "forms"):
        assert registry.get_engine(edit_id).run([pdf1], {"output_dir": tmp_path}).output_path.exists()

    prot = registry.get_engine("protect").run([pdf1], {"output_dir": tmp_path, "password": "secret"})
    assert PdfReader(str(prot.output_path)).is_encrypted
    unlk = registry.get_engine("unlock").run([prot.output_path], {"output_dir": tmp_path, "password": "secret"})
    assert not PdfReader(str(unlk.output_path)).is_encrypted
    assert registry.get_engine("sign").run([pdf1], {"output_dir": tmp_path}).output_path.exists()
    assert registry.get_engine("redact").run([pdf1], {"output_dir": tmp_path, "term": "Account number"}).metadata["matches"] >= 2
    assert registry.get_engine("compare").run([pdf1, pdf2], {"output_dir": tmp_path}).output_path.exists()


def test_real_scanned_image_pdf_ocr(tmp_path: Path):
    """Create a pure image-only PDF (zero text layer), run Windows native OCR, verify text is searchable."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QColor, QFont, QImage, QPainter
    from oblique.app import create_app
    from oblique.theme.tokens import load_app_fonts

    create_app([])
    load_app_fonts()
    img = QImage(1000, 300, QImage.Format.Format_RGB32)
    img.fill(QColor("#FFFFFF"))
    painter = QPainter(img)
    painter.setPen(QColor("#111113"))
    painter.setFont(QFont("Instrument Sans", 42, QFont.Weight.Bold))
    painter.drawText(60, 170, "Oblique Docs OCR Test")
    painter.end()

    scan_png = tmp_path / "scan.png"
    img.save(str(scan_png), "PNG")

    img_pdf = registry.get_engine("jpg-to-pdf").run([scan_png], {"output_dir": tmp_path, "output_name": "scan.pdf"}).output_path
    assert (PdfReader(str(img_pdf)).pages[0].extract_text() or "").strip() == ""

    ocr_res = registry.get_engine("ocr").run([img_pdf], {"output_dir": tmp_path})
    assert ocr_res.output_path.exists()
    extracted = (PdfReader(str(ocr_res.output_path)).pages[0].extract_text() or "").lower()
    assert "oblique" in extracted and "ocr" in extracted


def test_exact_redesign_ui_and_desktop_bridge():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from oblique.app import UI_HTML_PATH, ObliqueMainWindow, create_app
    from oblique.bridge import TOOL_NAME_TO_ID

    assert UI_HTML_PATH.exists(), "Bundled Oblique_Docs_redesign.html missing"
    assert len(TOOL_NAME_TO_ID) == 30
    for tool_name, tool_id in TOOL_NAME_TO_ID.items():
        assert registry.get_engine(tool_id) is not None, f"Missing engine for {tool_name} ({tool_id})"

    app = create_app([])
    window = ObliqueMainWindow()
    assert window.windowTitle() == "Oblique Docs"
    window.close()
    app.processEvents()
