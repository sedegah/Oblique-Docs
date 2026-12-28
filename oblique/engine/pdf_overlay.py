"""Pure-Python PDF overlay generator for stamps, page numbers, watermarks, signatures, and redaction bars."""

from __future__ import annotations

import io
import math
from typing import Iterable

from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
)


def _escape_pdf_text(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .encode("latin-1", "replace")
        .decode("latin-1")
    )


def _hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.strip().lstrip("#")
    if len(h) != 6:
        return (0.067, 0.067, 0.075)
    try:
        return (
            int(h[0:2], 16) / 255.0,
            int(h[2:4], 16) / 255.0,
            int(h[4:6], 16) / 255.0,
        )
    except ValueError:
        return (0.067, 0.067, 0.075)


def make_text_overlay_page(
    width: float,
    height: float,
    text: str,
    x: float,
    y: float,
    font_size: float = 12.0,
    color_hex: str = "#111113",
    angle_deg: float = 0.0,
    opacity: float = 1.0,
):
    """Build a single transparent PDF page containing positioned text."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=width, height=height)

    font_dict = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica-Bold" if font_size >= 18 else "/Helvetica"),
        }
    )
    font_ref = writer._add_object(font_dict)

    resources = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref}),
        }
    )
    if opacity < 1.0:
        gs = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/ExtGState"),
                NameObject("/ca"): NumberObject(opacity),
                NameObject("/CA"): NumberObject(opacity),
            }
        )
        gs_ref = writer._add_object(gs)
        resources[NameObject("/ExtGState")] = DictionaryObject({NameObject("/GS1"): gs_ref})

    page[NameObject("/Resources")] = resources

    r, g, b = _hex_to_rgb(color_hex)
    escaped = _escape_pdf_text(text)

    rad = math.radians(angle_deg)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)

    ops = ["q"]
    if opacity < 1.0:
        ops.append("/GS1 gs")
    ops.append(f"{r:.3f} {g:.3f} {b:.3f} rg")
    ops.append("BT")
    ops.append(f"/F1 {font_size:.1f} Tf")
    ops.append(f"{cos_a:.4f} {sin_a:.4f} {-sin_a:.4f} {cos_a:.4f} {x:.2f} {y:.2f} Tm")
    ops.append(f"({escaped}) Tj")
    ops.append("ET")
    ops.append("Q")

    stream = DecodedStreamObject()
    stream.set_data("\n".join(ops).encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)

    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    return PdfReader(buf).pages[0]


def make_rect_overlay_page(
    width: float,
    height: float,
    rects: Iterable[tuple[float, float, float, float]],
    color_hex: str = "#111113",
):
    """Build a single transparent PDF page with filled rectangles (e.g. redaction bars)."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=width, height=height)
    r, g, b = _hex_to_rgb(color_hex)

    ops = ["q", f"{r:.3f} {g:.3f} {b:.3f} rg"]
    for rx, ry, rw, rh in rects:
        ops.append(f"{rx:.2f} {ry:.2f} {rw:.2f} {rh:.2f} re f")
    ops.append("Q")

    stream = DecodedStreamObject()
    stream.set_data("\n".join(ops).encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)

    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    return PdfReader(buf).pages[0]


def make_invisible_ocr_overlay_page(
    width: float,
    height: float,
    words: Iterable[tuple[str, float, float, float, float]],
    img_width: float,
    img_height: float,
):
    """Build a transparent PDF overlay with invisible selectable text (3 Tr) at OCR coordinates."""
    writer = PdfWriter()
    page = writer.add_blank_page(width=width, height=height)

    font_dict = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font_dict)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
    )

    sx = width / max(img_width, 1.0)
    sy = height / max(img_height, 1.0)

    ops = ["q", "3 Tr"]
    for text, bx, by, _bw, bh in words:
        cleaned = _escape_pdf_text(text.strip())
        if not cleaned:
            continue
        pdf_x = bx * sx
        pdf_h = max(6.0, bh * sy)
        pdf_y = max(2.0, height - (by + bh) * sy)
        ops.append("BT")
        ops.append(f"/F1 {pdf_h:.1f} Tf")
        ops.append(f"1 0 0 1 {pdf_x:.2f} {pdf_y:.2f} Tm")
        ops.append(f"({cleaned}) Tj")
        ops.append("ET")
    ops.append("Q")

    stream = DecodedStreamObject()
    stream.set_data("\n".join(ops).encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)

    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    return PdfReader(buf).pages[0]


def parse_page_selection(spec: str, total_pages: int) -> list[int]:
    """Parse 1-based page specs like '1, 3-5' or 'All' into 0-based indices."""
    s = spec.strip().lower()
    if not s or s == "all":
        return list(range(total_pages))

    indices: list[int] = []
    for part in s.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_s, end_s = part.split("-", 1)
            start = max(1, int(start_s.strip()))
            end = min(total_pages, int(end_s.strip()))
            for p in range(start, end + 1):
                if (p - 1) not in indices:
                    indices.append(p - 1)
        else:
            p = int(part)
            if 1 <= p <= total_pages and (p - 1) not in indices:
                indices.append(p - 1)
    return indices
