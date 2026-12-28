"""Edit category engines: Rotate, Page numbers, Watermark, Crop, Edit text/images, Forms."""

from __future__ import annotations

import base64
import math
from pathlib import Path
from typing import Any, Callable

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError, PdfStreamError

from oblique.core.paths import get_downloads_dir
from oblique.core.registry import BaseToolEngine, JobResult, registry
from oblique.engine.pdf_overlay import make_text_overlay_page, parse_page_selection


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


def _embed_image_on_page(dest: Any, img_bytes: bytes, x: float, y: float, max_w: float = 180.0) -> None:
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QColor, QImage, QPainter
    from pypdf.generic import (
        DecodedStreamObject,
        DictionaryObject,
        NameObject,
        NumberObject,
        StreamObject,
    )

    img = QImage.fromData(img_bytes)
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
    draw_w = min(max_w, float(iw))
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
        {NameObject("/XObject"): DictionaryObject({NameObject("/EdIm"): img_ref})}
    )
    content = DecodedStreamObject()
    content.set_data(f"q {draw_w:.2f} 0 0 {draw_h:.2f} {x:.2f} {y:.2f} cm /EdIm Do Q".encode("ascii"))
    ov_page[NameObject("/Contents")] = overlay_writer._add_object(content)
    dest.merge_page(ov_page)


class RotatePdfEngine(BaseToolEngine):
    tool_id = "rotate"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file to rotate.")
        src = inputs[0]
        if on_progress:
            on_progress(20, f"Reading {src.name}...")
        reader = _open_pdf(src)
        total = len(reader.pages)
        page_rotations = options.get("page_rotations")
        angle = int(options.get("angle", 90)) % 360
        indices = set(parse_page_selection(str(options.get("pages") or "All"), total))

        writer = PdfWriter()
        rotated_count = 0
        for idx, page in enumerate(reader.pages):
            if on_progress:
                on_progress(20 + int(((idx + 1) / max(total, 1)) * 70), f"Rotating page {idx + 1} of {total}...")
            rot = 0
            if isinstance(page_rotations, dict) and page_rotations:
                rot = int(page_rotations.get(str(idx + 1), page_rotations.get(idx + 1, 0))) % 360
            elif idx in indices and angle:
                rot = angle
            if rot:
                page.rotate(rot)
                rotated_count += 1
            writer.add_page(page)

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-rotated.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name
        with out_path.open("wb") as f:
            writer.write(f)

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="Pages rotated",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"{rotated_count} {'page' if rotated_count == 1 else 'pages'} rotated",
            output_path=out_path,
            action_label="rotated",
            metadata={"pages": len(writer.pages)},
        )


class PageNumbersEngine(BaseToolEngine):
    tool_id = "page-numbers"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file to number.")
        src = inputs[0]
        if on_progress:
            on_progress(20, f"Numbering {src.name}...")
        reader = _open_pdf(src)
        total = len(reader.pages)
        position = str(options.get("position") or options.get("Position") or "Bottom centre").strip().lower()
        try:
            start_at = max(1, int(str(options.get("start_at") or options.get("Start at") or "1").strip()))
        except ValueError:
            start_at = 1
        fmt = str(options.get("format") or "{n}")
        writer = PdfWriter()

        for idx, page in enumerate(reader.pages):
            if on_progress:
                on_progress(20 + int(((idx + 1) / max(total, 1)) * 70), f"Numbering page {idx + 1} of {total}...")
            dest = writer.add_page(page)
            w = float(dest.mediabox.width)
            h = float(dest.mediabox.height)
            num = start_at + idx
            label = fmt.format(n=num, total=start_at + total - 1)
            est_w = len(label) * 6.5

            if "top" in position:
                y = h - 30.0
            else:
                y = 24.0

            if "right" in position:
                x = max(24.0, w - 36.0 - est_w)
            elif "left" in position:
                x = 36.0
            else:
                x = max(24.0, (w - est_w) / 2.0)

            overlay = make_text_overlay_page(
                w, h, label, x=x, y=y, font_size=11.0, color_hex="#4F4E59"
            )
            dest.merge_page(overlay)

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-numbered.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name
        with out_path.open("wb") as f:
            writer.write(f)

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="Page numbers added",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"{total} pages numbered starting at {start_at}",
            output_path=out_path,
            action_label="numbered",
            metadata={"pages": total},
        )


class WatermarkEngine(BaseToolEngine):
    tool_id = "watermark"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file to watermark.")

        src = inputs[0]
        text = str(options.get("text") or "DRAFT").strip() or "DRAFT"
        color = str(options.get("color") or "#14111F")
        opacity = float(options.get("opacity", 0.25))
        angle_deg = 24.0
        rad = math.radians(angle_deg)

        if on_progress:
            on_progress(20, f"Watermarking {src.name}...")
        reader = _open_pdf(src)
        total = len(reader.pages)
        writer = PdfWriter()

        for idx, page in enumerate(reader.pages, start=1):
            if on_progress:
                on_progress(20 + int((idx / max(total, 1)) * 70), f"Watermarking page {idx} of {total}...")
            dest = writer.add_page(page)
            w = float(dest.mediabox.width)
            h = float(dest.mediabox.height)

            max_span = w * 0.78
            font_size = min(48.0, max(18.0, max_span / max(len(text) * 0.56, 1.0)))
            est_w = len(text) * font_size * 0.56
            est_h = font_size * 0.72

            cx = w / 2.0
            cy = h / 2.0
            x = cx - (est_w / 2.0) * math.cos(rad) + (est_h / 2.0) * math.sin(rad)
            y = cy - (est_w / 2.0) * math.sin(rad) - (est_h / 2.0) * math.cos(rad)

            overlay = make_text_overlay_page(
                w,
                h,
                text,
                x=x,
                y=y,
                font_size=font_size,
                color_hex=color,
                angle_deg=angle_deg,
                opacity=opacity,
            )
            dest.merge_page(overlay)

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-watermarked.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name
        with out_path.open("wb") as f:
            writer.write(f)

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="Watermark added",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"{len(writer.pages)} pages watermarked",
            output_path=out_path,
            action_label="watermarked",
            metadata={"pages": len(writer.pages)},
        )


class CropPdfEngine(BaseToolEngine):
    tool_id = "crop"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file to crop.")
        src = inputs[0]
        margin = float(options.get("margin_pt", 36.0))
        apply_all = options.get("Apply to all pages", True)
        if isinstance(apply_all, str):
            apply_all = apply_all.lower() not in ("false", "0", "no")

        if on_progress:
            on_progress(20, f"Cropping {src.name}...")
        reader = _open_pdf(src)
        total = len(reader.pages)
        writer = PdfWriter()
        cropped = 0
        for idx, page in enumerate(reader.pages):
            if on_progress:
                on_progress(20 + int(((idx + 1) / max(total, 1)) * 70), f"Cropping page {idx + 1} of {total}...")
            if apply_all or idx == 0:
                box = page.mediabox
                new_llx = float(box.left) + margin
                new_lly = float(box.bottom) + margin
                new_urx = max(new_llx + 72.0, float(box.right) - margin)
                new_ury = max(new_lly + 72.0, float(box.top) - margin)
                page.cropbox.lower_left = (new_llx, new_lly)
                page.cropbox.upper_right = (new_urx, new_ury)
                page.trimbox.lower_left = (new_llx, new_lly)
                page.trimbox.upper_right = (new_urx, new_ury)
                cropped += 1
            writer.add_page(page)

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-cropped.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name
        with out_path.open("wb") as f:
            writer.write(f)

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="Margins cropped",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"{cropped} {'page' if cropped == 1 else 'pages'} trimmed by {int(margin)} pt",
            output_path=out_path,
            action_label="cropped",
            metadata={"pages": len(writer.pages)},
        )


class EditPdfEngine(BaseToolEngine):
    tool_id = "edit-pdf"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file to edit.")
        src = inputs[0]
        text = str(options.get("text") or "").strip()
        image_data_url = str(options.get("image_data_url") or "").strip()
        if not text and not image_data_url:
            text = "Edited with Oblique Docs"

        size_raw = str(options.get("font_size") or "16").replace("pt", "").strip()
        try:
            font_size = float(size_raw)
        except ValueError:
            font_size = 16.0
        color = str(options.get("color") or "#111113")
        placement = str(options.get("placement") or "Top").strip().lower()
        try:
            page_num = max(1, int(str(options.get("page") or "1").strip()))
        except ValueError:
            page_num = 1

        if on_progress:
            on_progress(25, f"Editing {src.name}...")
        reader = _open_pdf(src)
        total = len(reader.pages)
        target_page = min(page_num, total)
        writer = PdfWriter()
        for idx, page in enumerate(reader.pages, start=1):
            dest = writer.add_page(page)
            if idx == target_page:
                w = float(dest.mediabox.width)
                h = float(dest.mediabox.height)
                if "bottom" in placement:
                    y_pos = 72.0
                elif "centre" in placement or "center" in placement:
                    y_pos = h / 2.0
                else:
                    y_pos = h - 72.0

                if image_data_url.startswith("data:image/") and "," in image_data_url:
                    raw_img = base64.b64decode(image_data_url.split(",", 1)[1])
                    img_y = max(36.0, y_pos - 90.0) if "top" in placement else y_pos
                    _embed_image_on_page(dest, raw_img, x=54.0, y=img_y, max_w=min(220.0, w - 108.0))

                if text:
                    lines = [ln for ln in text.splitlines() if ln.strip()] or [text]
                    cur_y = y_pos
                    for line in lines[:12]:
                        overlay = make_text_overlay_page(
                            w, h, line[:110], x=54.0, y=cur_y, font_size=font_size, color_hex=color
                        )
                        dest.merge_page(overlay)
                        cur_y -= font_size * 1.4

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-edited.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name
        with out_path.open("wb") as f:
            writer.write(f)

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="Changes saved",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"Updated page {target_page} of {total}, ready to go",
            output_path=out_path,
            action_label="edited",
            metadata={"pages": total},
        )


class FormsPdfEngine(BaseToolEngine):
    tool_id = "forms"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF form to fill.")
        src = inputs[0]
        field_values: dict[str, str] = dict(options.get("fields") or {})
        form_name = str(options.get("form_name") or "").strip()
        form_date = str(options.get("form_date") or "").strip()
        form_note = str(options.get("form_note") or "").strip()
        lock_answers = bool(options.get("Lock answers after saving", False))

        if on_progress:
            on_progress(25, f"Filling {src.name}...")
        reader = _open_pdf(src)
        writer = PdfWriter()
        writer.append(reader)

        existing_fields = reader.get_fields() or {}
        if existing_fields and (field_values or form_name or form_date):
            mapped = dict(field_values)
            for fname in existing_fields:
                low = fname.lower()
                if form_name and "name" in low and fname not in mapped:
                    mapped[fname] = form_name
                if form_date and "date" in low and fname not in mapped:
                    mapped[fname] = form_date
            if mapped:
                for page in writer.pages:
                    try:
                        writer.update_page_form_field_values(page, mapped, auto_regenerate=False)
                    except Exception:
                        pass

        stamp_parts = []
        if form_name:
            stamp_parts.append(f"Name: {form_name}")
        if form_date:
            stamp_parts.append(f"Date: {form_date}")
        if form_note:
            stamp_parts.append(form_note)
        if not existing_fields and stamp_parts and writer.pages:
            dest = writer.pages[-1]
            w = float(dest.mediabox.width)
            h = float(dest.mediabox.height)
            overlay = make_text_overlay_page(
                w, h, "    ".join(stamp_parts), x=54.0, y=48.0, font_size=12.0, color_hex="#111113"
            )
            dest.merge_page(overlay)

        if lock_answers:
            for page in writer.pages:
                annots = page.get("/Annots")
                if annots:
                    for annot_ref in annots:
                        try:
                            annot = annot_ref.get_object()
                            annot["/Ff"] = int(annot.get("/Ff", 0)) | 1
                        except Exception:
                            pass

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-filled.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name
        with out_path.open("wb") as f:
            writer.write(f)

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="Form saved",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"{len(writer.pages)} pages saved",
            output_path=out_path,
            action_label="filled",
            metadata={"pages": len(writer.pages)},
        )


for _eng in (
    RotatePdfEngine(),
    PageNumbersEngine(),
    WatermarkEngine(),
    CropPdfEngine(),
    EditPdfEngine(),
    FormsPdfEngine(),
):
    registry.register_engine(_eng)
