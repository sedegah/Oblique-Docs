"""Advanced branded Comparison Report PDF generator using Oblique fonts, logo, and word-level diffs."""

from __future__ import annotations

import base64
import difflib
import hashlib
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PdfReadError, PdfStreamError

from oblique.engine.merge import format_bytes
from oblique.theme.tokens import ASSETS_DIR, LOGO_PATH, load_app_fonts


@dataclass
class DocStats:
    name: str
    pages: int
    size_bytes: int
    words: int
    chars: int
    sha256_short: str
    title: str
    author: str


@dataclass
class DiffRow:
    kind: str
    line_num: str
    html_content: str


@dataclass
class PageDiffSection:
    page_number: int
    status: str
    modified_count: int
    added_count: int
    removed_count: int
    rows: list[DiffRow] = field(default_factory=list)


@dataclass
class ComparisonData:
    doc_a: DocStats
    doc_b: DocStats
    similarity_pct: float
    unchanged_lines: int
    modified_lines: int
    added_lines: int
    removed_lines: int
    sections: list[PageDiffSection]
    generated_at: str


def _file_sha256_short(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()[:12].upper()


def _extract_docx_pages(path: Path) -> tuple[list[str], dict[str, str]]:
    if not zipfile.is_zipfile(path):
        raise ValueError(f"{path.name} is not a valid Word (.docx) document.")
    meta = {"title": "—", "author": "—"}
    pages: list[list[str]] = [[]]
    with zipfile.ZipFile(path, "r") as zf:
        if "docProps/core.xml" in zf.namelist():
            try:
                core = ET.fromstring(zf.read("docProps/core.xml"))
                for elem in core.iter():
                    tag = elem.tag.split("}")[-1].lower()
                    if tag == "title" and elem.text:
                        meta["title"] = elem.text.strip()[:48]
                    elif tag == "creator" and elem.text:
                        meta["author"] = elem.text.strip()[:48]
            except Exception:
                pass
        if "word/document.xml" not in zf.namelist():
            raise ValueError(f"{path.name} does not contain readable Word text.")
        root = ET.fromstring(zf.read("word/document.xml"))
        w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        for para in root.iter(f"{w_ns}p"):
            has_page_break = False
            for br in para.iter(f"{w_ns}br"):
                if br.attrib.get(f"{w_ns}type") == "page":
                    has_page_break = True
            texts = [t.text for t in para.iter(f"{w_ns}t") if t.text]
            line = "".join(texts).strip()
            if line:
                pages[-1].append(line)
            if has_page_break or len(pages[-1]) >= 40:
                if pages[-1]:
                    pages.append([])
    result_pages = ["\n".join(p) for p in pages if p]
    return (result_pages or [""]), meta


def _extract_document_pages(path: Path) -> tuple[list[str], dict[str, str]]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        with path.open("rb") as fh:
            head = fh.read(8)
        if b"%PDF-" not in head:
            raise ValueError(f"{path.name} is not a valid PDF file.")
        try:
            reader = PdfReader(str(path), strict=False)
        except (PdfStreamError, PdfReadError, Exception) as exc:
            raise ValueError(f"Could not read {path.name}. Please choose a valid PDF file.") from exc
        meta_raw = reader.metadata or {}
        meta = {
            "title": (str(meta_raw.get("/Title") or "").strip() or "—")[:48],
            "author": (str(meta_raw.get("/Author") or "").strip() or "—")[:48],
        }
        return [(p.extract_text() or "") for p in reader.pages], meta
    if suffix == ".docx":
        return _extract_docx_pages(path)
    if suffix == ".doc":
        from oblique.engine.convert import _convert_with_ms_office

        with tempfile.TemporaryDirectory() as tmp:
            tmp_pdf = Path(tmp) / f"{path.stem}.pdf"
            if not _convert_with_ms_office(path, tmp_pdf, "word-to-pdf"):
                raise ValueError(f"Could not read legacy Word file {path.name}. Save it as .docx or .pdf and try again.")
            return _extract_document_pages(tmp_pdf)
    raise ValueError(f"{path.name} is not supported for comparison. Please choose PDF or Word (.docx/.doc) files.")


def _extract_doc_stats(path: Path, page_count: int, meta: dict[str, str], all_text: str) -> DocStats:
    words = len(all_text.split())
    return DocStats(
        name=path.name,
        pages=page_count,
        size_bytes=path.stat().st_size,
        words=words,
        chars=len(all_text),
        sha256_short=_file_sha256_short(path),
        title=meta.get("title") or "—",
        author=meta.get("author") or "—",
    )


def _inline_word_diff_html(old_line: str, new_line: str) -> str:
    a_tokens = old_line.split()
    b_tokens = new_line.split()
    matcher = difflib.SequenceMatcher(None, a_tokens, b_tokens)
    parts: list[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            parts.append(escape(" ".join(a_tokens[i1:i2])))
        elif tag == "delete":
            seg = escape(" ".join(a_tokens[i1:i2]))
            parts.append(
                f'<span style="background-color:#FDE2E2;color:#991B1B;text-decoration:line-through;'
                f'font-weight:600;">&nbsp;{seg}&nbsp;</span>'
            )
        elif tag == "insert":
            seg = escape(" ".join(b_tokens[j1:j2]))
            parts.append(
                f'<span style="background-color:#D8F5E3;color:#065F46;font-weight:700;">'
                f'&nbsp;{seg}&nbsp;</span>'
            )
        elif tag == "replace":
            old_seg = escape(" ".join(a_tokens[i1:i2]))
            new_seg = escape(" ".join(b_tokens[j1:j2]))
            parts.append(
                f'<span style="background-color:#FDE2E2;color:#991B1B;text-decoration:line-through;'
                f'font-weight:600;">&nbsp;{old_seg}&nbsp;</span> '
                f'<span style="background-color:#D8F5E3;color:#065F46;font-weight:700;">'
                f'&nbsp;{new_seg}&nbsp;</span>'
            )
    return " ".join(parts)


def analyze_pdf_comparison(a_path: Path, b_path: Path) -> ComparisonData:
    a_page_texts, a_meta = _extract_document_pages(a_path)
    b_page_texts, b_meta = _extract_document_pages(b_path)

    full_a = "\n".join(a_page_texts)
    full_b = "\n".join(b_page_texts)
    doc_a = _extract_doc_stats(a_path, len(a_page_texts), a_meta, full_a)
    doc_b = _extract_doc_stats(b_path, len(b_page_texts), b_meta, full_b)

    similarity = difflib.SequenceMatcher(None, full_a.split(), full_b.split()).ratio() * 100.0

    max_pages = max(len(a_page_texts), len(b_page_texts))
    sections: list[PageDiffSection] = []
    total_unchanged = 0
    total_modified = 0
    total_added = 0
    total_removed = 0

    for idx in range(max_pages):
        a_lines = [ln.strip() for ln in (a_page_texts[idx].splitlines() if idx < len(a_page_texts) else []) if ln.strip()]
        b_lines = [ln.strip() for ln in (b_page_texts[idx].splitlines() if idx < len(b_page_texts) else []) if ln.strip()]

        sm = difflib.SequenceMatcher(None, a_lines, b_lines)
        rows: list[DiffRow] = []
        p_mod = 0
        p_add = 0
        p_rem = 0

        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                count = i2 - i1
                total_unchanged += count
                if rows and count > 0:
                    rows.append(DiffRow("ctx", f"L{j1 + 1}", escape(b_lines[j1])))
                elif count > 0 and (i2 < len(a_lines) or j2 < len(b_lines)):
                    rows.append(DiffRow("ctx", f"L{j2}", escape(b_lines[j2 - 1])))
            elif tag == "replace":
                old_block = a_lines[i1:i2]
                new_block = b_lines[j1:j2]
                paired = min(len(old_block), len(new_block))
                for k in range(paired):
                    p_mod += 1
                    total_modified += 1
                    rows.append(
                        DiffRow(
                            "mod",
                            f"L{j1 + k + 1}",
                            _inline_word_diff_html(old_block[k], new_block[k]),
                        )
                    )
                for k in range(paired, len(old_block)):
                    p_rem += 1
                    total_removed += 1
                    rows.append(DiffRow("rem", f"L{i1 + k + 1}", escape(old_block[k])))
                for k in range(paired, len(new_block)):
                    p_add += 1
                    total_added += 1
                    rows.append(DiffRow("add", f"L{j1 + k + 1}", escape(new_block[k])))
            elif tag == "delete":
                for k in range(i1, i2):
                    p_rem += 1
                    total_removed += 1
                    rows.append(DiffRow("rem", f"L{k + 1}", escape(a_lines[k])))
            elif tag == "insert":
                for k in range(j1, j2):
                    p_add += 1
                    total_added += 1
                    rows.append(DiffRow("add", f"L{k + 1}", escape(b_lines[k])))

        if p_mod or p_add or p_rem:
            if idx >= len(a_page_texts):
                status = "Added Page"
            elif idx >= len(b_page_texts):
                status = "Removed Page"
            else:
                status = "Modified"
            sections.append(
                PageDiffSection(
                    page_number=idx + 1,
                    status=status,
                    modified_count=p_mod,
                    added_count=p_add,
                    removed_count=p_rem,
                    rows=rows,
                )
            )

    return ComparisonData(
        doc_a=doc_a,
        doc_b=doc_b,
        similarity_pct=similarity,
        unchanged_lines=total_unchanged,
        modified_lines=total_modified,
        added_lines=total_added,
        removed_lines=total_removed,
        sections=sections,
        generated_at=datetime.now().strftime("%d %b %Y · %H:%M"),
    )


def build_comparison_report_html(data: ComparisonData) -> str:
    logo_b64 = ""
    if LOGO_PATH.exists():
        logo_b64 = base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")

    total_lines = max(1, data.unchanged_lines + data.modified_lines + data.added_lines + data.removed_lines)
    u_pct = round((data.unchanged_lines / total_lines) * 100)
    m_pct = round((data.modified_lines / total_lines) * 100)
    a_pct = round((data.added_lines / total_lines) * 100)
    r_pct = max(0, 100 - u_pct - m_pct - a_pct)

    logo_img = (
        f'<img src="data:image/png;base64,{logo_b64}" width="44" height="44" style="vertical-align:middle;" />'
        if logo_b64
        else ""
    )

    sections_html_parts: list[str] = []
    if not data.sections:
        sections_html_parts.append(
            '<table width="100%" cellspacing="0" cellpadding="14" style="background-color:#EAF8F0;'
            'border:1px solid #86EFAC;margin-top:12px;">'
            '<tr><td style="font-family:\'Instrument Sans\',\'Segoe UI\',sans-serif;font-size:10.5pt;'
            'color:#065F46;font-weight:700;">Identical Text Content — No textual differences were detected '
            'between these two documents.</td></tr></table>'
        )
    else:
        for sec in data.sections:
            badges = []
            if sec.modified_count:
                badges.append(f"{sec.modified_count} modified")
            if sec.added_count:
                badges.append(f"+{sec.added_count} added")
            if sec.removed_count:
                badges.append(f"-{sec.removed_count} removed")
            badge_str = " · ".join(badges)

            row_trs: list[str] = []
            for r in sec.rows:
                if r.kind == "mod":
                    bg, bar, tag_bg, tag_fg, tag_txt = "#FFFBF2", "#D97706", "#FEF3C7", "#92400E", "MODIFIED"
                elif r.kind == "add":
                    bg, bar, tag_bg, tag_fg, tag_txt = "#F0FDF4", "#16A34A", "#DCFCE7", "#166534", "ADDED"
                elif r.kind == "rem":
                    bg, bar, tag_bg, tag_fg, tag_txt = "#FEF2F2", "#DC2626", "#FEE2E2", "#991B1B", "REMOVED"
                else:
                    bg, bar, tag_bg, tag_fg, tag_txt = "#FFFFFF", "#DDD9EC", "#F3F2F8", "#6B6485", "CONTEXT"

                row_trs.append(
                    f'<tr style="background-color:{bg};">'
                    f'<td width="4" style="background-color:{bar};padding:0;"></td>'
                    f'<td width="82" style="padding:6px 6px 6px 8px;vertical-align:top;white-space:nowrap;">'
                    f'<span style="background-color:{tag_bg};color:{tag_fg};font-size:7pt;font-weight:700;white-space:nowrap;">'
                    f'&nbsp;{tag_txt}&nbsp;</span></td>'
                    f'<td width="34" style="padding:6px 4px;font-size:8pt;color:#6B6485;vertical-align:top;">'
                    f'{escape(r.line_num)}</td>'
                    f'<td style="padding:6px 10px 6px 6px;font-size:9.2pt;color:#14111F;line-height:1.45;">'
                    f'{r.html_content}</td>'
                    f'</tr>'
                )

            sections_html_parts.append(
                '<table width="100%" cellspacing="0" cellpadding="0" style="margin-top:16px;'
                'border:1px solid #DDD9EC;background-color:#FFFFFF;">'
                '<tr style="background-color:#14111F;">'
                '<td colspan="4" style="padding:9px 12px;">'
                '<table width="100%" cellspacing="0" cellpadding="0"><tr>'
                f'<td style="font-family:\'Bricolage Grotesque\',\'Segoe UI\',sans-serif;font-size:11pt;'
                f'font-weight:700;color:#FFFFFF;">Page {sec.page_number} &nbsp;'
                f'<span style="color:#9D95F0;font-size:9pt;">· {escape(sec.status)}</span></td>'
                f'<td align="right" style="font-family:\'Instrument Sans\',\'Segoe UI\',sans-serif;'
                f'font-size:8.5pt;color:#E9815F;font-weight:600;">{escape(badge_str)}</td>'
                '</tr></table></td></tr>'
                f'{"".join(row_trs)}'
                '</table>'
            )

    bar_cells = []
    if u_pct > 0:
        bar_cells.append(f'<td width="{u_pct}%" style="background-color:#9D95F0;height:8px;"></td>')
    if m_pct > 0:
        bar_cells.append(f'<td width="{m_pct}%" style="background-color:#F59E0B;height:8px;"></td>')
    if a_pct > 0:
        bar_cells.append(f'<td width="{a_pct}%" style="background-color:#16A34A;height:8px;"></td>')
    if r_pct > 0:
        bar_cells.append(f'<td width="{r_pct}%" style="background-color:#DC2626;height:8px;"></td>')

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
<style>
  body {{
    font-family: 'Instrument Sans', 'Segoe UI', sans-serif;
    color: #14111F;
    margin: 0;
    padding: 0;
    font-size: 9.5pt;
  }}
  h1, h2, h3 {{
    font-family: 'Bricolage Grotesque', 'Segoe UI', sans-serif;
    margin: 0;
  }}
</style>
</head>
<body>
  <table width="100%" cellspacing="0" cellpadding="0" style="background-color:#14111F;">
    <tr>
      <td style="padding:20px 24px 18px 24px;">
        <table width="100%" cellspacing="0" cellpadding="0">
          <tr>
            <td width="56" style="vertical-align:middle;">{logo_img}</td>
            <td style="vertical-align:middle;">
              <div style="font-family:'Bricolage Grotesque','Segoe UI',sans-serif;font-size:18pt;font-weight:800;color:#FFFFFF;letter-spacing:-0.5px;">
                oblique <span style="color:#9D95F0;">docs</span>
              </div>
              <div style="font-size:8.5pt;color:#C8C3DC;letter-spacing:1.2px;font-weight:600;margin-top:2px;">
                DOCUMENT COMPARISON REPORT
              </div>
            </td>
            <td align="right" style="vertical-align:middle;">
              <div style="font-size:8.5pt;color:#E9815F;font-weight:700;">OFFLINE AUDIT</div>
              <div style="font-size:8.5pt;color:#B8B2CF;margin-top:2px;">{escape(data.generated_at)}</div>
            </td>
          </tr>
        </table>
      </td>
    </tr>
    <tr>
      <td>
        <table width="100%" cellspacing="0" cellpadding="0">
          <tr>
            <td width="68%" style="background-color:#9D95F0;height:5px;"></td>
            <td width="32%" style="background-color:#E9815F;height:5px;"></td>
          </tr>
        </table>
      </td>
    </tr>
  </table>

  <div style="padding:18px 24px 20px 24px;">
    <table width="100%" cellspacing="0" cellpadding="0" style="margin-bottom:14px;">
      <tr>
        <td width="24%" style="background-color:#F7F6FB;border:1px solid #DDD9EC;padding:11px 12px;">
          <div style="font-size:7.5pt;color:#6B6485;font-weight:700;letter-spacing:0.6px;">SIMILARITY</div>
          <div style="font-family:'Bricolage Grotesque','Segoe UI',sans-serif;font-size:17pt;font-weight:800;color:#14111F;margin-top:3px;">
            {data.similarity_pct:.1f}%
          </div>
        </td>
        <td width="1.3%"></td>
        <td width="24%" style="background-color:#FFFBF2;border:1px solid #FDE68A;padding:11px 12px;">
          <div style="font-size:7.5pt;color:#92400E;font-weight:700;letter-spacing:0.6px;">MODIFIED LINES</div>
          <div style="font-family:'Bricolage Grotesque','Segoe UI',sans-serif;font-size:17pt;font-weight:800;color:#B45309;margin-top:3px;">
            {data.modified_lines}
          </div>
        </td>
        <td width="1.3%"></td>
        <td width="24%" style="background-color:#F0FDF4;border:1px solid #BBF7D0;padding:11px 12px;">
          <div style="font-size:7.5pt;color:#166534;font-weight:700;letter-spacing:0.6px;">ADDED LINES</div>
          <div style="font-family:'Bricolage Grotesque','Segoe UI',sans-serif;font-size:17pt;font-weight:800;color:#15803D;margin-top:3px;">
            +{data.added_lines}
          </div>
        </td>
        <td width="1.3%"></td>
        <td width="24%" style="background-color:#FEF2F2;border:1px solid #FECACA;padding:11px 12px;">
          <div style="font-size:7.5pt;color:#991B1B;font-weight:700;letter-spacing:0.6px;">REMOVED LINES</div>
          <div style="font-family:'Bricolage Grotesque','Segoe UI',sans-serif;font-size:17pt;font-weight:800;color:#B91C1C;margin-top:3px;">
            -{data.removed_lines}
          </div>
        </td>
      </tr>
    </table>

    <table width="100%" cellspacing="0" cellpadding="0" style="margin-bottom:4px;">
      <tr>{"".join(bar_cells)}</tr>
    </table>
    <div style="font-size:7.8pt;color:#6B6485;margin-bottom:16px;">
      <span style="background-color:#9D95F0;">&nbsp;&nbsp;</span> Unchanged ({u_pct}%) &nbsp;&nbsp;
      <span style="background-color:#F59E0B;">&nbsp;&nbsp;</span> Modified ({m_pct}%) &nbsp;&nbsp;
      <span style="background-color:#16A34A;">&nbsp;&nbsp;</span> Added ({a_pct}%) &nbsp;&nbsp;
      <span style="background-color:#DC2626;">&nbsp;&nbsp;</span> Removed ({r_pct}%)
    </div>

    <table width="100%" cellspacing="0" cellpadding="0" style="border:1px solid #DDD9EC;margin-bottom:10px;">
      <tr style="background-color:#F3F1FA;">
        <th align="left" width="22%" style="padding:8px 10px;font-size:8pt;color:#6B6485;border-bottom:1px solid #DDD9EC;">DOCUMENT PROFILE</th>
        <th align="left" width="39%" style="padding:8px 10px;font-size:8pt;color:#14111F;border-bottom:1px solid #DDD9EC;">ORIGINAL (A)</th>
        <th align="left" width="39%" style="padding:8px 10px;font-size:8pt;color:#14111F;border-bottom:1px solid #DDD9EC;">REVISED (B)</th>
      </tr>
      <tr>
        <td style="padding:7px 10px;font-size:8.5pt;color:#6B6485;font-weight:600;border-bottom:1px solid #EFEDF7;">Filename</td>
        <td style="padding:7px 10px;font-size:8.5pt;font-weight:700;border-bottom:1px solid #EFEDF7;">{escape(data.doc_a.name)}</td>
        <td style="padding:7px 10px;font-size:8.5pt;font-weight:700;border-bottom:1px solid #EFEDF7;">{escape(data.doc_b.name)}</td>
      </tr>
      <tr style="background-color:#FAFAFD;">
        <td style="padding:7px 10px;font-size:8.5pt;color:#6B6485;font-weight:600;border-bottom:1px solid #EFEDF7;">Pages &amp; Size</td>
        <td style="padding:7px 10px;font-size:8.5pt;border-bottom:1px solid #EFEDF7;">{data.doc_a.pages} pages · {format_bytes(data.doc_a.size_bytes)}</td>
        <td style="padding:7px 10px;font-size:8.5pt;border-bottom:1px solid #EFEDF7;">{data.doc_b.pages} pages · {format_bytes(data.doc_b.size_bytes)}</td>
      </tr>
      <tr>
        <td style="padding:7px 10px;font-size:8.5pt;color:#6B6485;font-weight:600;border-bottom:1px solid #EFEDF7;">Words / Characters</td>
        <td style="padding:7px 10px;font-size:8.5pt;border-bottom:1px solid #EFEDF7;">{data.doc_a.words:,} words · {data.doc_a.chars:,} chars</td>
        <td style="padding:7px 10px;font-size:8.5pt;border-bottom:1px solid #EFEDF7;">{data.doc_b.words:,} words · {data.doc_b.chars:,} chars</td>
      </tr>
      <tr style="background-color:#FAFAFD;">
        <td style="padding:7px 10px;font-size:8.5pt;color:#6B6485;font-weight:600;">SHA-256 Digest</td>
        <td style="padding:7px 10px;font-size:8.5pt;font-family:Consolas,monospace;color:#4B4563;">{data.doc_a.sha256_short}</td>
        <td style="padding:7px 10px;font-size:8.5pt;font-family:Consolas,monospace;color:#4B4563;">{data.doc_b.sha256_short}</td>
      </tr>
    </table>

    <div style="font-family:'Bricolage Grotesque','Segoe UI',sans-serif;font-size:12.5pt;font-weight:800;color:#14111F;margin-top:16px;margin-bottom:4px;">
      Detailed Section &amp; Word-Level Differences
    </div>
    <div style="font-size:8.5pt;color:#6B6485;margin-bottom:6px;">
      Inline word changes show <span style="background-color:#FDE2E2;color:#991B1B;text-decoration:line-through;font-weight:600;">&nbsp;removed text&nbsp;</span> and
      <span style="background-color:#D8F5E3;color:#065F46;font-weight:700;">&nbsp;added text&nbsp;</span> side by side within each modified line.
    </div>

    {"".join(sections_html_parts)}
  </div>
</body>
</html>
"""


def render_html_to_pdf(html: str, out_path: Path) -> int:
    """Render HTML using Oblique's embedded TrueType fonts and logo into a crisp vector PDF."""
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument

    load_app_fonts()
    writer = QPdfWriter(str(out_path))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(0, 0, 0, 12), QPageLayout.Unit.Millimeter)
    writer.setResolution(150)
    writer.setTitle("Oblique Docs — Document Comparison Report")
    writer.setCreator("Oblique Docs")

    doc = QTextDocument()
    doc.setHtml(html)
    doc.print_(writer)

    try:
        return len(PdfReader(str(out_path)).pages)
    except Exception:
        return 1
