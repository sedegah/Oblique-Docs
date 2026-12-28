"""Deep PDF Document Inspector and one-click metadata scrubber."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from oblique.core.paths import get_downloads_dir
from oblique.engine.merge import format_bytes


@dataclass
class InspectionReport:
    path: Path
    file_name: str
    size_bytes: int
    size_label: str
    page_count: int = 0
    is_encrypted: bool = False
    has_searchable_text: bool = False
    page_size_label: str = ""
    metadata: dict[str, str] = field(default_factory=dict)
    attachments: list[str] = field(default_factory=list)
    fonts: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    accessibility_checks: list[tuple[str, bool]] = field(default_factory=list)


def inspect_document(path: Path) -> InspectionReport:
    """Inspect a PDF file for metadata, fonts, attachments, encryption, and searchable text."""
    size = path.stat().st_size
    report = InspectionReport(
        path=path,
        file_name=path.name,
        size_bytes=size,
        size_label=format_bytes(size),
    )

    reader = PdfReader(str(path))
    report.is_encrypted = reader.is_encrypted
    if reader.is_encrypted:
        report.warnings.append("This document is password-protected.")
        return report

    report.page_count = len(reader.pages)

    if report.page_count > 0:
        box = reader.pages[0].mediabox
        w_in = float(box.width) / 72.0
        h_in = float(box.height) / 72.0
        report.page_size_label = f"{w_in:.1f} × {h_in:.1f} in"

    if reader.metadata:
        for k, v in reader.metadata.items():
            if v is not None and str(v).strip():
                report.metadata[str(k).lstrip("/")] = str(v).strip()

    try:
        if reader.attachments:
            report.attachments = sorted(reader.attachments.keys())
    except Exception:
        pass

    text_chars = 0
    found_fonts: set[str] = set()
    for i in range(min(5, report.page_count)):
        page = reader.pages[i]
        text_chars += len((page.extract_text() or "").strip())
        try:
            res = page.get("/Resources")
            if res and "/Font" in res:
                fonts_dict = res["/Font"].get_object()
                for f_obj in fonts_dict.values():
                    f_dict = f_obj.get_object()
                    base = f_dict.get("/BaseFont")
                    if base:
                        found_fonts.add(str(base).lstrip("/"))
        except Exception:
            pass

    report.has_searchable_text = text_chars > 10
    report.fonts = sorted(found_fonts)

    if report.page_count > 0 and not report.has_searchable_text:
        report.warnings.append("No searchable text detected (may be a scan).")
    if report.metadata:
        report.warnings.append(f"Contains {len(report.metadata)} metadata fields.")
    if report.attachments:
        report.warnings.append(f"Contains {len(report.attachments)} embedded attachment(s).")

    root_obj = reader.trailer.get("/Root")
    root_dict = root_obj.get_object() if root_obj is not None else {}
    has_title = bool(report.metadata.get("Title"))
    has_lang = "/Lang" in root_dict if hasattr(root_dict, "__contains__") else False
    has_tags = "/StructTreeRoot" in root_dict if hasattr(root_dict, "__contains__") else False
    report.accessibility_checks = [
        ("Document title is set", has_title),
        ("Document language is specified", has_lang),
        ("Searchable text layer present", report.has_searchable_text),
        ("Tagged PDF structure present", has_tags),
    ]

    return report


def scrub_metadata(path: Path, output_dir: Path | None = None) -> Path:
    """Create a clean copy of the PDF with all document metadata stripped."""
    out_dir = output_dir or get_downloads_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{path.stem}-clean.pdf"

    reader = PdfReader(str(path))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.add_metadata({})
    with out_path.open("wb") as f:
        writer.write(f)
    return out_path
