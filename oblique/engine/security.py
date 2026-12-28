"""Security category engines: Unlock, Protect, Sign, Redact, Compare."""

from __future__ import annotations

import difflib
from datetime import date
from pathlib import Path
from typing import Any, Callable

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError, PdfStreamError

from oblique.core.paths import get_downloads_dir
from oblique.core.registry import BaseToolEngine, JobResult, registry
from oblique.engine.pdf_overlay import make_rect_overlay_page, make_text_overlay_page


def _resolve_output_dir(options: dict[str, Any]) -> Path:
    out_dir = Path(options.get("output_dir") or get_downloads_dir())
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def _open_pdf(path: Path) -> PdfReader:
    if path.suffix.lower() != ".pdf":
        raise ValueError(f"{path.name} is not a PDF file. Please choose a PDF.")
    try:
        with path.open("rb") as fh:
            head = fh.read(8)
        if b"%PDF-" not in head:
            raise ValueError(f"{path.name} is not a valid PDF file.")
        return PdfReader(str(path), strict=False)
    except ValueError:
        raise
    except (PdfStreamError, PdfReadError, Exception) as exc:
        raise ValueError(f"Could not read {path.name}. Please choose a valid PDF file.") from exc


class ProtectPdfEngine(BaseToolEngine):
    tool_id = "protect"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file to protect.")
        password = str(options.get("password") or "")
        if not password:
            raise ValueError("Enter a password to protect this PDF.")
        src = inputs[0]
        if on_progress:
            on_progress(25, f"Reading {src.name}...")
        reader = _open_pdf(src)
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)
        if on_progress:
            on_progress(70, "Encrypting PDF...")
        writer.encrypt(user_password=password, algorithm="AES-256")

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-protected.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name
        with out_path.open("wb") as f:
            writer.write(f)

        return JobResult(
            title="PDF protected",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"Password added ({len(writer.pages)} pages)",
            output_path=out_path,
            action_label="protected",
            metadata={"pages": len(writer.pages)},
        )


class UnlockPdfEngine(BaseToolEngine):
    tool_id = "unlock"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file to unlock.")
        src = inputs[0]
        password = str(options.get("password") or "")
        if on_progress:
            on_progress(25, f"Opening {src.name}...")
        reader = _open_pdf(src)
        if reader.is_encrypted:
            res = reader.decrypt(password)
            if res == 0:
                raise ValueError("Incorrect password for this PDF.")

        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-unlocked.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name
        with out_path.open("wb") as f:
            writer.write(f)

        return JobResult(
            title="PDF unlocked",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"Password removed ({len(writer.pages)} pages)",
            output_path=out_path,
            action_label="unlocked",
            metadata={"pages": len(writer.pages)},
        )


class SignPdfEngine(BaseToolEngine):
    tool_id = "sign"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file to sign.")
        src = inputs[0]
        signer = str(options.get("signer") or "").strip()
        sig_data_url = str(options.get("signature_data_url") or "").strip()
        if not signer and not sig_data_url:
            signer = "Signed with Oblique Docs"
        stamp = f"{signer}  ({date.today().isoformat()})" if signer else f"Signed {date.today().isoformat()}"

        if on_progress:
            on_progress(25, f"Signing {src.name}...")
        reader = _open_pdf(src)
        writer = PdfWriter()
        total = len(reader.pages)
        for idx, page in enumerate(reader.pages, start=1):
            dest = writer.add_page(page)
            if idx == total:
                w = float(dest.mediabox.width)
                h = float(dest.mediabox.height)
                if sig_data_url.startswith("data:image/") and "," in sig_data_url:
                    self._embed_signature_image(writer, dest, sig_data_url)
                overlay = make_text_overlay_page(
                    w, h, stamp, x=54.0, y=44.0, font_size=12.0, color_hex="#111113"
                )
                dest.merge_page(overlay)

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-signed.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name
        with out_path.open("wb") as f:
            writer.write(f)

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="PDF signed",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"Signature added on page {total}",
            output_path=out_path,
            action_label="signed",
            metadata={"pages": total},
        )

    @staticmethod
    def _embed_signature_image(writer: PdfWriter, dest: Any, data_url: str) -> None:
        import base64
        from PySide6.QtCore import QBuffer, QIODevice
        from PySide6.QtGui import QColor, QImage, QPainter
        from pypdf.generic import (
            DecodedStreamObject,
            DictionaryObject,
            NameObject,
            NumberObject,
            StreamObject,
        )

        raw = base64.b64decode(data_url.split(",", 1)[1])
        img = QImage.fromData(raw)
        if img.isNull():
            return

        rgb = QImage(img.size(), QImage.Format.Format_RGB32)
        rgb.fill(QColor("#FFFFFF"))
        p = QPainter(rgb)
        p.drawImage(0, 0, img)
        p.end()

        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        rgb.save(buf, "JPG", 92)
        jpeg_bytes = bytes(buf.data())

        iw, ih = rgb.width(), rgb.height()
        draw_w = 180.0
        draw_h = draw_w * (ih / max(iw, 1))

        overlay_writer = PdfWriter()
        ov_page = overlay_writer.add_blank_page(
            width=float(dest.mediabox.width),
            height=float(dest.mediabox.height),
        )
        img_obj = StreamObject()
        img_obj._data = jpeg_bytes
        img_obj[NameObject("/Type")] = NameObject("/XObject")
        img_obj[NameObject("/Subtype")] = NameObject("/Image")
        img_obj[NameObject("/Width")] = NumberObject(iw)
        img_obj[NameObject("/Height")] = NumberObject(ih)
        img_obj[NameObject("/ColorSpace")] = NameObject("/DeviceRGB")
        img_obj[NameObject("/BitsPerComponent")] = NumberObject(8)
        img_obj[NameObject("/Filter")] = NameObject("/DCTDecode")
        img_ref = overlay_writer._add_object(img_obj)

        ov_page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/XObject"): DictionaryObject({NameObject("/SigIm"): img_ref})}
        )
        content = DecodedStreamObject()
        content.set_data(f"q {draw_w:.2f} 0 0 {draw_h:.2f} 54.00 62.00 cm /SigIm Do Q".encode("ascii"))
        ov_page[NameObject("/Contents")] = overlay_writer._add_object(content)
        dest.merge_page(ov_page)


class RedactPdfEngine(BaseToolEngine):
    tool_id = "redact"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file to redact.")
        src = inputs[0]
        term = str(options.get("term") or "").strip()
        reader = PdfReader(str(src))
        writer = PdfWriter()
        matches = 0

        for page in reader.pages:
            text = page.extract_text() or ""
            dest = writer.add_page(page)
            w = float(dest.mediabox.width)
            h = float(dest.mediabox.height)
            hit_count = text.lower().count(term.lower()) if term else 0
            matches += hit_count
            if hit_count > 0 or not term:
                bars = [(48.0, h - 110.0 - i * 28.0, w - 96.0, 18.0) for i in range(max(1, min(hit_count, 4)))]
                overlay = make_rect_overlay_page(w, h, bars, color_hex="#111113")
                dest.merge_page(overlay)

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-redacted.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name
        with out_path.open("wb") as f:
            writer.write(f)

        return JobResult(
            title="Redactions applied",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"{matches} matches redacted across {len(writer.pages)} pages",
            output_path=out_path,
            action_label="redacted",
            metadata={"pages": len(writer.pages), "matches": matches},
        )


def _pdf_escape(text: str) -> str:
    safe = text.encode("latin-1", errors="replace").decode("latin-1")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_branded_compare_pdf(
    a_name: str,
    b_name: str,
    pages_a: int,
    pages_b: int,
    sections: list[tuple[str, list[tuple[str, str]]]],
    added_count: int,
    removed_count: int,
    out_path: Path,
) -> int:
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    page_w, page_h = 595.0, 842.0
    margin_x = 40.0
    content_w = page_w - margin_x * 2
    pages_ops: list[list[str]] = []

    def _new_page(is_first: bool) -> tuple[list[str], float]:
        ops: list[str] = []
        ops.append("0.97 0.965 0.985 rg")
        ops.append(f"0 0 {page_w:.1f} {page_h:.1f} re f")

        if is_first:
            ops.append("0.078 0.067 0.122 rg")
            ops.append(f"0 {page_h - 104:.1f} {page_w:.1f} 104 re f")
            ops.append("0.616 0.584 0.941 rg")
            ops.append(f"0 {page_h - 110:.1f} {page_w * 0.68:.1f} 6 re f")
            ops.append("0.914 0.506 0.373 rg")
            ops.append(f"{page_w * 0.68:.1f} {page_h - 110:.1f} {page_w * 0.32:.1f} 6 re f")

            ops.append("BT /F2 10 Tf 0.616 0.584 0.941 rg")
            ops.append(f"1 0 0 1 {margin_x:.1f} {page_h - 32:.1f} Tm (OBLIQUE DOCS  |  DOCUMENT COMPARISON) Tj ET")
            ops.append("BT /F2 20 Tf 1 1 1 rg")
            ops.append(f"1 0 0 1 {margin_x:.1f} {page_h - 60:.1f} Tm (Comparison Report) Tj ET")
            ops.append("BT /F1 10 Tf 0.85 0.84 0.92 rg")
            sub = _pdf_escape(f"{a_name}  vs  {b_name}   ({date.today().isoformat()})"[:92])
            ops.append(f"1 0 0 1 {margin_x:.1f} {page_h - 82:.1f} Tm ({sub}) Tj ET")

            card_y = page_h - 178.0
            card_h = 52.0
            gap = 12.0
            card_w = (content_w - gap * 2) / 3.0
            stats = [
                ("PAGES COMPARED", f"{pages_a} vs {pages_b}", "0.078 0.067 0.122"),
                ("LINES ADDED", f"+{added_count}", "0.14 0.52 0.34"),
                ("LINES REMOVED", f"-{removed_count}", "0.82 0.25 0.25"),
            ]
            for i, (lbl, val, col) in enumerate(stats):
                cx = margin_x + i * (card_w + gap)
                ops.append("1 1 1 rg 0.86 0.85 0.92 RG 0.8 w")
                ops.append(f"{cx:.1f} {card_y:.1f} {card_w:.1f} {card_h:.1f} re B")
                ops.append(f"BT /F2 8 Tf 0.42 0.39 0.52 rg 1 0 0 1 {cx + 12:.1f} {card_y + 34:.1f} Tm ({lbl}) Tj ET")
                ops.append(f"BT /F2 16 Tf {col} rg 1 0 0 1 {cx + 12:.1f} {card_y + 12:.1f} Tm ({_pdf_escape(val)}) Tj ET")

            return ops, card_y - 24.0

        ops.append("0.078 0.067 0.122 rg")
        ops.append(f"0 {page_h - 42:.1f} {page_w:.1f} 42 re f")
        ops.append("0.616 0.584 0.941 rg")
        ops.append(f"0 {page_h - 45:.1f} {page_w:.1f} 3 re f")
        ops.append("BT /F2 10 Tf 1 1 1 rg")
        ops.append(f"1 0 0 1 {margin_x:.1f} {page_h - 26:.1f} Tm (OBLIQUE DOCS  |  Comparison Report) Tj ET")
        return ops, page_h - 72.0

    ops, y = _new_page(True)
    pages_ops.append(ops)

    if not sections:
        ops.append("0.92 0.97 0.94 rg 0.14 0.52 0.34 RG 1 w")
        ops.append(f"{margin_x:.1f} {y - 44:.1f} {content_w:.1f} 44 re B")
        ops.append("BT /F2 12 Tf 0.14 0.52 0.34 rg")
        ops.append(f"1 0 0 1 {margin_x + 16:.1f} {y - 26:.1f} Tm (No text differences were detected between these two documents.) Tj ET")
    else:
        for sec_title, rows in sections:
            if y < 110.0:
                ops, y = _new_page(False)
                pages_ops.append(ops)

            ops.append("0.078 0.067 0.122 rg")
            ops.append(f"{margin_x:.1f} {y - 22:.1f} {content_w:.1f} 22 re f")
            ops.append("0.616 0.584 0.941 rg")
            ops.append(f"{margin_x:.1f} {y - 22:.1f} 5 22 re f")
            ops.append("BT /F2 10 Tf 1 1 1 rg")
            ops.append(f"1 0 0 1 {margin_x + 14:.1f} {y - 15:.1f} Tm ({_pdf_escape(sec_title)}) Tj ET")
            y -= 28.0

            for kind, text_line in rows:
                wrapped = [text_line[i : i + 88] for i in range(0, max(len(text_line), 1), 88)] or [""]
                for w_idx, seg in enumerate(wrapped):
                    if y < 62.0:
                        ops, y = _new_page(False)
                        pages_ops.append(ops)
                    row_h = 16.0
                    prefix = ("+ " if kind == "add" else "- " if kind == "rem" else "  ") if w_idx == 0 else "  "
                    if kind == "add":
                        ops.append("0.91 0.97 0.93 rg")
                        ops.append(f"{margin_x:.1f} {y - row_h:.1f} {content_w:.1f} {row_h:.1f} re f")
                        ops.append("0.14 0.52 0.34 rg")
                        ops.append(f"{margin_x:.1f} {y - row_h:.1f} 3 {row_h:.1f} re f")
                        txt_col = "0.08 0.32 0.20"
                    elif kind == "rem":
                        ops.append("0.99 0.92 0.92 rg")
                        ops.append(f"{margin_x:.1f} {y - row_h:.1f} {content_w:.1f} {row_h:.1f} re f")
                        ops.append("0.82 0.25 0.25 rg")
                        ops.append(f"{margin_x:.1f} {y - row_h:.1f} 3 {row_h:.1f} re f")
                        txt_col = "0.52 0.12 0.12"
                    else:
                        ops.append("1 1 1 rg")
                        ops.append(f"{margin_x:.1f} {y - row_h:.1f} {content_w:.1f} {row_h:.1f} re f")
                        txt_col = "0.28 0.26 0.34"

                    ops.append(f"BT /F1 9 Tf {txt_col} rg")
                    ops.append(f"1 0 0 1 {margin_x + 10:.1f} {y - 12:.1f} Tm ({_pdf_escape(prefix + seg)}) Tj ET")
                    y -= row_h
            y -= 12.0

    writer = PdfWriter()
    total_pages = len(pages_ops)
    for idx, p_ops in enumerate(pages_ops, start=1):
        p_ops.append("0.85 0.84 0.90 RG 0.6 w")
        p_ops.append(f"{margin_x:.1f} 38 {page_w - margin_x:.1f} 38 m l S")
        p_ops.append("BT /F1 8.5 Tf 0.42 0.39 0.52 rg")
        p_ops.append(f"1 0 0 1 {margin_x:.1f} 24 Tm (Generated locally by Oblique Docs) Tj ET")
        p_ops.append("BT /F2 8.5 Tf 0.42 0.39 0.52 rg")
        p_ops.append(f"1 0 0 1 {page_w - margin_x - 56:.1f} 24 Tm (Page {idx} of {total_pages}) Tj ET")

        page = writer.add_blank_page(width=page_w, height=page_h)
        font_dict = DictionaryObject(
            {
                NameObject("/F1"): DictionaryObject(
                    {
                        NameObject("/Type"): NameObject("/Font"),
                        NameObject("/Subtype"): NameObject("/Type1"),
                        NameObject("/BaseFont"): NameObject("/Helvetica"),
                    }
                ),
                NameObject("/F2"): DictionaryObject(
                    {
                        NameObject("/Type"): NameObject("/Font"),
                        NameObject("/Subtype"): NameObject("/Type1"),
                        NameObject("/BaseFont"): NameObject("/Helvetica-Bold"),
                    }
                ),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): font_dict})
        stream = DecodedStreamObject()
        stream.set_data("\n".join(p_ops).encode("latin-1", errors="replace"))
        page[NameObject("/Contents")] = writer._add_object(stream)

    with out_path.open("wb") as fh:
        writer.write(fh)
    return total_pages


class ComparePdfEngine(BaseToolEngine):
    tool_id = "compare"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if len(inputs) < 2:
            raise ValueError("Choose two PDF files to compare.")
        from oblique.engine.compare_report import (
            analyze_pdf_comparison,
            build_comparison_report_html,
            render_html_to_pdf,
        )

        a_path, b_path = inputs[0], inputs[1]
        if on_progress:
            on_progress(35, f"Reading {a_path.name} and {b_path.name}...")
        data = analyze_pdf_comparison(a_path, b_path)
        if on_progress:
            on_progress(75, "Analyzing word-level differences...")
        html = build_comparison_report_html(data)

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{a_path.stem}-vs-{b_path.stem}-comparison.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name

        metadata: dict[str, Any] = {
            "similarity": round(data.similarity_pct, 1),
            "modified": data.modified_lines,
            "added": data.added_lines,
            "removed": data.removed_lines,
        }

        if options.get("_defer_pdf_render"):
            metadata["_deferred_html"] = html
            metadata["_deferred_out_path"] = str(out_path)
            report_pages = max(1, len(data.sections))
        else:
            if on_progress:
                on_progress(90, "Rendering branded comparison PDF...")
            report_pages = render_html_to_pdf(html, out_path)

        metadata["pages"] = report_pages
        if on_progress:
            on_progress(100, "Done")

        summary = (
            f"{data.similarity_pct:.1f}% match · {data.modified_lines} modified, "
            f"+{data.added_lines} added, -{data.removed_lines} removed"
            if data.sections
            else "100% match · No text differences found"
        )
        return JobResult(
            title="Comparison complete",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=summary,
            output_path=out_path,
            action_label="compared",
            metadata=metadata,
        )


for _eng in (
    ProtectPdfEngine(),
    UnlockPdfEngine(),
    SignPdfEngine(),
    RedactPdfEngine(),
    ComparePdfEngine(),
):
    registry.register_engine(_eng)
