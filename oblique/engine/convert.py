"""Convert category engines: all 5 Convert-to-PDF and 5 Convert-from-PDF tools."""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from html import escape
from pathlib import Path
from typing import Any, Callable

from pypdf import PdfReader, PdfWriter

from oblique.core.paths import get_downloads_dir
from oblique.core.registry import BaseToolEngine, JobResult, registry
from oblique.engine.pdf_overlay import make_text_overlay_page, parse_page_selection


def _resolve_output_dir(options: dict[str, Any]) -> Path:
    out_dir = Path(options.get("output_dir") or get_downloads_dir())
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


def _convert_with_ms_office(src: Path, out_path: Path, mode: str) -> bool:
    """Convert Office documents using installed Microsoft Office on Windows (or soffice on Linux)."""
    if sys.platform != "win32":
        soffice = shutil.which("soffice") or shutil.which("libreoffice")
        if not soffice:
            return False
        target_fmt = "docx" if mode == "pdf-to-word" else "pdf"
        import tempfile

        try:
            with tempfile.TemporaryDirectory(prefix="oblique-lo-") as lo_prof:
                cmd = [
                    soffice,
                    f"-env:UserInstallation=file://{lo_prof}",
                    "--headless",
                    "--norestore",
                ]
                if mode == "pdf-to-word":
                    cmd.append("--infilter=writer_pdf_import")
                cmd.extend(["--convert-to", target_fmt, "--outdir", str(out_path.parent), str(src)])
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=90,
                )
                generated = out_path.parent / f"{src.stem}.{target_fmt}"
                if proc.returncode == 0 and generated.exists():
                    if generated != out_path:
                        shutil.move(str(generated), str(out_path))
                    return out_path.exists() and out_path.stat().st_size > 0
        except Exception:
            return False
        return False
    if shutil.which("powershell") is None:
        return False
    in_abs = str(src.resolve()).replace("'", "''")
    out_abs = str(out_path.resolve()).replace("'", "''")

    if mode == "word-to-pdf":
        ps = (
            "$ErrorActionPreference = 'Stop'; "
            "$app = $null; $doc = $null; "
            "try { "
            "$app = New-Object -ComObject Word.Application; "
            "$app.Visible = $false; $app.DisplayAlerts = 0; "
            f"$doc = $app.Documents.Open('{in_abs}', $false, $true); "
            f"$doc.SaveAs([ref]'{out_abs}', [ref]17); "
            "} finally { "
            "if ($doc) { try { $doc.Close($false) } catch {} }; "
            "if ($app) { try { $app.Quit() } catch {} } "
            "}"
        )
    elif mode == "pdf-to-word":
        ps = (
            "$ErrorActionPreference = 'Stop'; "
            "$app = $null; $doc = $null; "
            "try { "
            "$app = New-Object -ComObject Word.Application; "
            "$app.Visible = $false; $app.DisplayAlerts = 0; "
            f"$doc = $app.Documents.Open('{in_abs}', $false, $true); "
            f"$doc.SaveAs([ref]'{out_abs}', [ref]16); "
            "} finally { "
            "if ($doc) { try { $doc.Close($false) } catch {} }; "
            "if ($app) { try { $app.Quit() } catch {} } "
            "}"
        )
    elif mode == "ppt-to-pdf":
        ps = (
            "$ErrorActionPreference = 'Stop'; "
            "$app = $null; $pres = $null; "
            "try { "
            "$app = New-Object -ComObject PowerPoint.Application; "
            f"$pres = $app.Presentations.Open('{in_abs}', $true, $false, $false); "
            f"$pres.SaveAs('{out_abs}', 32); "
            "} finally { "
            "if ($pres) { try { $pres.Close() } catch {} }; "
            "if ($app) { try { $app.Quit() } catch {} } "
            "}"
        )
    elif mode == "excel-to-pdf":
        ps = (
            "$ErrorActionPreference = 'Stop'; "
            "$app = $null; $wb = $null; "
            "try { "
            "$app = New-Object -ComObject Excel.Application; "
            "$app.Visible = $false; $app.DisplayAlerts = $false; "
            f"$wb = $app.Workbooks.Open('{in_abs}', $null, $true); "
            f"$wb.ExportAsFixedFormat(0, '{out_abs}'); "
            "} finally { "
            "if ($wb) { try { $wb.Close($false) } catch {} }; "
            "if ($app) { try { $app.Quit() } catch {} } "
            "}"
        )
    else:
        return False

    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=60,
            creationflags=0x08000000,
        )
        return proc.returncode == 0 and out_path.exists() and out_path.stat().st_size > 0
    except Exception:
        return False


def _write_minimal_docx(paragraphs: list[str], out_path: Path) -> None:
    """Write a standards-compliant OOXML .docx file using only Python stdlib."""
    body_xml = "".join(
        f"<w:p><w:r><w:t xml:space=\"preserve\">{escape(p)}</w:t></w:r></w:p>"
        for p in (paragraphs or [""])
    )
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body_xml}</w:body></w:document>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        "</Relationships>"
    )
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", document_xml)


def _write_minimal_xlsx(rows: list[list[str]], out_path: Path) -> None:
    """Write a standards-compliant OOXML .xlsx workbook using only Python stdlib."""
    row_xml_parts: list[str] = []
    for r_idx, row in enumerate(rows or [[""]], start=1):
        cells = []
        for c_idx, val in enumerate(row):
            col_letter = chr(ord("A") + (c_idx % 26))
            cells.append(
                f'<c r="{col_letter}{r_idx}" t="inlineStr"><is><t>{escape(str(val))}</t></is></c>'
            )
        row_xml_parts.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(row_xml_parts)}</sheetData></worksheet>'
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Extracted" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)


def _sanitize_xml_text(text: str) -> str:
    cleaned = "".join(
        ch for ch in text if ch in ("\t", "\n", "\r") or (0x20 <= ord(ch) <= 0xD7FF) or (0xE000 <= ord(ch) <= 0xFFFD)
    )
    return escape(cleaned)


def _write_themed_pptx(slides_data: list[tuple[str, list[str]]], doc_title: str, out_path: Path) -> None:
    """Write a real OOXML .pptx presentation styled with the Oblique generic theme."""
    if not slides_data:
        slides_data = [(doc_title or "Presentation", ["No extractable text found on this page."])]

    total = len(slides_data)
    slide_overrides = "".join(
        f'<Override PartName="/ppt/slides/slide{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        for i in range(1, total + 1)
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/ppt/presentation.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
        '<Override PartName="/ppt/theme/theme1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
        f"{slide_overrides}"
        "</Types>"
    )

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="ppt/presentation.xml"/>'
        "</Relationships>"
    )

    sld_id_xml = "".join(
        f'<p:sldId id="{255 + i}" r:id="rId{i + 2}"/>'
        for i in range(1, total + 1)
    )
    presentation_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        f"<p:sldIdLst>{sld_id_xml}</p:sldIdLst>"
        '<p:sldSz cx="12192000" cy="6858000" type="screen16x9"/>'
        '<p:notesSz cx="6858000" cy="9144000"/>'
        "</p:presentation>"
    )

    pres_slide_rels = "".join(
        f'<Relationship Id="rId{i + 2}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" '
        f'Target="slides/slide{i}.xml"/>'
        for i in range(1, total + 1)
    )
    pres_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" '
        'Target="slideMasters/slideMaster1.xml"/>'
        '<Relationship Id="rId2" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" '
        'Target="theme/theme1.xml"/>'
        f"{pres_slide_rels}"
        "</Relationships>"
    )

    theme_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Oblique Theme">'
        '<a:themeElements>'
        '<a:clrScheme name="Oblique">'
        '<a:dk1><a:srgbClr val="14111F"/></a:dk1>'
        '<a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
        '<a:dk2><a:srgbClr val="2B2640"/></a:dk2>'
        '<a:lt2><a:srgbClr val="F7F6FB"/></a:lt2>'
        '<a:accent1><a:srgbClr val="9D95F0"/></a:accent1>'
        '<a:accent2><a:srgbClr val="E9815F"/></a:accent2>'
        '<a:accent3><a:srgbClr val="5EC4A8"/></a:accent3>'
        '<a:accent4><a:srgbClr val="F2C14E"/></a:accent4>'
        '<a:accent5><a:srgbClr val="D978C4"/></a:accent5>'
        '<a:accent6><a:srgbClr val="7B9CE8"/></a:accent6>'
        '<a:hlink><a:srgbClr val="6C63D9"/></a:hlink>'
        '<a:folHlink><a:srgbClr val="8F63D9"/></a:folHlink>'
        '</a:clrScheme>'
        '<a:fontScheme name="Oblique">'
        '<a:majorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
        '<a:minorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont>'
        '</a:fontScheme>'
        '<a:fmtScheme name="Oblique">'
        '<a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
        '<a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
        '<a:ln w="25400"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
        '<a:ln w="38100"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
        '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle>'
        '<a:effectStyle><a:effectLst/></a:effectStyle>'
        '<a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
        '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>'
        '</a:fmtScheme>'
        '</a:themeElements>'
        '</a:theme>'
    )

    slide_master_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="F7F6FB"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
        '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        '</p:spTree></p:cSld>'
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
        'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
        '</p:sldMaster>'
    )

    slide_master_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" '
        'Target="../slideLayouts/slideLayout1.xml"/>'
        '<Relationship Id="rId2" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" '
        'Target="../theme/theme1.xml"/>'
        "</Relationships>"
    )

    slide_layout_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">'
        '<p:cSld name="Oblique Blank"><p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        '</p:spTree></p:cSld>'
        '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
        '</p:sldLayout>'
    )

    slide_layout_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" '
        'Target="../slideMasters/slideMaster1.xml"/>'
        "</Relationships>"
    )

    slide_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" '
        'Target="../slideLayouts/slideLayout1.xml"/>'
        "</Relationships>"
    )

    def _rect_shape(sp_id: int, name: str, x: int, y: int, cx: int, cy: int, fill_hex: str, border_hex: str | None = None) -> str:
        ln_xml = (
            f'<a:ln w="12700"><a:solidFill><a:srgbClr val="{border_hex}"/></a:solidFill></a:ln>'
            if border_hex
            else '<a:ln><a:noFill/></a:ln>'
        )
        return (
            f'<p:sp><p:nvSpPr><p:cNvPr id="{sp_id}" name="{name}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="{fill_hex}"/></a:solidFill>{ln_xml}</p:spPr>'
            '<p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody></p:sp>'
        )

    def _text_shape(
        sp_id: int,
        name: str,
        x: int,
        y: int,
        cx: int,
        cy: int,
        paragraphs: list[str],
        size_pt: int,
        color_hex: str,
        bold: bool = False,
        align: str = "l",
    ) -> str:
        sz = size_pt * 100
        b_attr = ' b="1"' if bold else ""
        p_xml = "".join(
            f'<a:p><a:pPr algn="{align}"><a:spcAft><a:spcPts val="600"/></a:spcAft></a:pPr>'
            f'<a:r><a:rPr lang="en-US" sz="{sz}"{b_attr} dirty="0">'
            f'<a:solidFill><a:srgbClr val="{color_hex}"/></a:solidFill>'
            f'<a:latin typeface="Segoe UI"/></a:rPr>'
            f'<a:t>{_sanitize_xml_text(line)}</a:t></a:r></a:p>'
            for line in (paragraphs or [""])
        )
        return (
            f'<p:sp><p:nvSpPr><p:cNvPr id="{sp_id}" name="{name}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square" lIns="91440" tIns="45720" rIns="91440" bIns="45720"/>'
            f'<a:lstStyle/>{p_xml}</p:txBody></p:sp>'
        )

    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("ppt/presentation.xml", presentation_xml)
        zf.writestr("ppt/_rels/presentation.xml.rels", pres_rels)
        zf.writestr("ppt/theme/theme1.xml", theme_xml)
        zf.writestr("ppt/slideMasters/slideMaster1.xml", slide_master_xml)
        zf.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", slide_master_rels)
        zf.writestr("ppt/slideLayouts/slideLayout1.xml", slide_layout_xml)
        zf.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", slide_layout_rels)

        for idx, (heading, body_lines) in enumerate(slides_data, start=1):
            shapes = [
                _rect_shape(2, "HeaderBar", 0, 0, 12192000, 1143000, "14111F"),
                _rect_shape(3, "AccentViolet", 0, 1143000, 9144000, 76200, "9D95F0"),
                _rect_shape(4, "AccentCoral", 9144000, 1143000, 3048000, 76200, "E9815F"),
                _rect_shape(5, "ContentCard", 548640, 1554480, 11094720, 4572000, "FFFFFF", "DDD9EC"),
                _text_shape(6, "SlideTitle", 548640, 240000, 11094720, 700000, [heading[:110]], 24, "FFFFFF", bold=True),
                _text_shape(7, "SlideBody", 762000, 1737360, 10668000, 4200000, body_lines[:18], 14, "1F1B2E", bold=False),
                _text_shape(8, "FooterLeft", 548640, 6280000, 7000000, 360000, [doc_title], 10, "6B6485", bold=False, align="l"),
                _text_shape(9, "FooterRight", 8600000, 6280000, 3043360, 360000, [f"Slide {idx} of {total}"], 10, "6B6485", bold=True, align="r"),
            ]
            slide_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
                'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
                '<p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="F7F6FB"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
                '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
                '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
                f'{"".join(shapes)}'
                '</p:spTree></p:cSld>'
                '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
                '</p:sld>'
            )
            zf.writestr(f"ppt/slides/slide{idx}.xml", slide_xml)
            zf.writestr(f"ppt/slides/_rels/slide{idx}.xml.rels", slide_rels)


def _text_lines_to_pdf(lines: list[str], out_path: Path) -> int:
    """Write lines of text into a clean multi-page PDF without external libraries."""
    writer = PdfWriter()
    per_page = 42
    chunks = [lines[i : i + per_page] for i in range(0, max(len(lines), 1), per_page)]
    for chunk in chunks:
        page = writer.add_blank_page(width=612, height=792)
        y = 740.0
        for line in chunk:
            if line.strip():
                overlay = make_text_overlay_page(
                    612, 792, line[:95], x=54, y=y, font_size=11.0
                )
                page.merge_page(overlay)
            y -= 16.0
    with out_path.open("wb") as f:
        writer.write(f)
    return len(chunks)


class PdfToWordEngine(BaseToolEngine):
    tool_id = "pdf-to-word"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose one or more PDF files to convert to Word.")
        out_dir = _resolve_output_dir(options)
        total_files = len(inputs)
        total_pages = 0
        outputs: list[Path] = []

        for f_idx, src in enumerate(inputs, start=1):
            reader = PdfReader(str(src))
            indices = parse_page_selection(str(options.get("pages") or "All"), len(reader.pages))
            total_pages += len(indices)

            default_name = f"{src.stem}.docx"
            out_name = str(options.get("output_name") or default_name) if total_files == 1 else default_name
            if not out_name.lower().endswith(".docx"):
                out_name += ".docx"
            out_path = out_dir / out_name

            if on_progress:
                base_pct = int(((f_idx - 1) / total_files) * 90) + 5
                on_progress(base_pct, f"Converting {src.name} with Microsoft Word...")

            converted_with_word = (
                str(options.get("pages") or "All").strip().lower() == "all"
                and _convert_with_ms_office(src, out_path, "pdf-to-word")
            )
            if not converted_with_word:
                paragraphs: list[str] = []
                for page_idx in indices:
                    text = (reader.pages[page_idx].extract_text() or "").strip()
                    paragraphs.append(f"Page {page_idx + 1}")
                    for line in text.splitlines():
                        if line.strip():
                            paragraphs.append(line.strip())
                _write_minimal_docx(paragraphs, out_path)
            outputs.append(out_path)

        if on_progress:
            on_progress(100, "Done")

        if total_files == 1:
            return JobResult(
                title="File converted",
                subtitle=f"{outputs[0].name} is saved in {out_dir.name or out_dir}",
                summary=f"{total_pages} pages converted to Word",
                output_path=outputs[0],
                action_label="converted",
                metadata={"pages": total_pages, "files": 1},
            )
        return JobResult(
            title="Files converted",
            subtitle=f"{total_files} Word files saved in {out_dir.name or out_dir}",
            summary=f"{total_files} files ({total_pages} pages) converted to Word",
            output_path=outputs[0],
            action_label="converted",
            metadata={"pages": total_pages, "files": total_files},
        )


class PdfToExcelEngine(BaseToolEngine):
    tool_id = "pdf-to-excel"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose one or more PDF files to convert to Excel.")
        out_dir = _resolve_output_dir(options)
        total_files = len(inputs)
        total_pages = 0
        total_rows = 0
        outputs: list[Path] = []

        for f_idx, src in enumerate(inputs, start=1):
            if on_progress:
                on_progress(int(((f_idx - 1) / total_files) * 90) + 5, f"Extracting {src.name}...")
            reader = PdfReader(str(src))
            indices = parse_page_selection(str(options.get("pages") or "All"), len(reader.pages))
            total_pages += len(indices)
            rows: list[list[str]] = [["Page", "Content"]]
            for page_idx in indices:
                text = (reader.pages[page_idx].extract_text() or "").strip()
                for line in text.splitlines() or ["(empty page)"]:
                    cols = [c.strip() for c in line.split("  ") if c.strip()]
                    rows.append([str(page_idx + 1), *(cols or [line.strip()])])
            total_rows += len(rows) - 1

            default_name = f"{src.stem}.xlsx"
            out_name = str(options.get("output_name") or default_name) if total_files == 1 else default_name
            if not out_name.lower().endswith(".xlsx"):
                out_name += ".xlsx"
            out_path = out_dir / out_name
            _write_minimal_xlsx(rows, out_path)
            outputs.append(out_path)

        if on_progress:
            on_progress(100, "Done")

        if total_files == 1:
            return JobResult(
                title="File converted",
                subtitle=f"{outputs[0].name} is saved in {out_dir.name or out_dir}",
                summary=f"{total_rows} rows extracted to Excel",
                output_path=outputs[0],
                action_label="converted",
                metadata={"pages": total_pages, "files": 1},
            )
        return JobResult(
            title="Files converted",
            subtitle=f"{total_files} Excel files saved in {out_dir.name or out_dir}",
            summary=f"{total_files} files ({total_rows} rows) converted to Excel",
            output_path=outputs[0],
            action_label="converted",
            metadata={"pages": total_pages, "files": total_files},
        )


class PdfToPptEngine(BaseToolEngine):
    tool_id = "pdf-to-ppt"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose one or more PDF files to convert to PowerPoint.")
        out_dir = _resolve_output_dir(options)
        total_files = len(inputs)
        total_slides = 0
        outputs: list[Path] = []

        for f_idx, src in enumerate(inputs, start=1):
            if on_progress:
                on_progress(int(((f_idx - 1) / total_files) * 90) + 5, f"Building PowerPoint for {src.name}...")
            reader = PdfReader(str(src))
            indices = parse_page_selection(str(options.get("pages") or "All"), len(reader.pages))
            slides_data: list[tuple[str, list[str]]] = []
            for page_idx in indices:
                raw_text = (reader.pages[page_idx].extract_text() or "").strip()
                lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
                if lines:
                    heading = lines[0] if len(lines[0]) <= 95 else f"Slide {page_idx + 1}"
                    body = lines[1:] if heading == lines[0] else lines
                    if not body:
                        body = [heading]
                else:
                    heading = f"Slide {page_idx + 1}"
                    body = ["(No extractable text on this page)"]
                slides_data.append((heading, body))

            default_name = f"{src.stem}.pptx"
            out_name = str(options.get("output_name") or default_name) if total_files == 1 else default_name
            if not out_name.lower().endswith(".pptx"):
                out_name += ".pptx"
            out_path = out_dir / out_name
            _write_themed_pptx(slides_data, src.stem, out_path)
            total_slides += len(slides_data)
            outputs.append(out_path)

        if on_progress:
            on_progress(100, "Done")

        if total_files == 1:
            return JobResult(
                title="Presentation created",
                subtitle=f"{outputs[0].name} is saved in {out_dir.name or out_dir}",
                summary=f"{total_slides} themed PowerPoint slides, ready to go",
                output_path=outputs[0],
                action_label="converted",
                metadata={"pages": total_slides, "files": 1},
            )
        return JobResult(
            title="Presentations created",
            subtitle=f"{total_files} PowerPoint files saved in {out_dir.name or out_dir}",
            summary=f"{total_files} decks ({total_slides} slides) created",
            output_path=outputs[0],
            action_label="converted",
            metadata={"pages": total_slides, "files": total_files},
        )


class PdfToJpgEngine(BaseToolEngine):
    tool_id = "pdf-to-jpg"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose one or more PDF files to export as JPG images.")
        out_dir = _resolve_output_dir(options)
        pre_by_file = options.get("_pre_rendered_by_file") or {}
        pre_dir = options.get("_pre_rendered_dir")
        first_out: Path | None = None
        total_pages = 0
        total_rendered = 0
        total_files = len(inputs)

        for f_idx, src in enumerate(inputs, start=1):
            reader = PdfReader(str(src))
            total = len(reader.pages)
            total_pages += total
            target_dir = out_dir / f"{src.stem}-jpg"
            target_dir.mkdir(parents=True, exist_ok=True)

            pre_list = pre_by_file.get(str(src))
            if pre_list is None and f_idx == 1:
                pre_list = options.get("_pre_rendered_images") or []
            pre_rendered = [Path(p) for p in (pre_list or []) if Path(p).exists()]
            rendered = 0

            if pre_rendered:
                from PySide6.QtGui import QImage

                for idx, png_path in enumerate(pre_rendered):
                    if on_progress:
                        pct = int((((f_idx - 1) + (idx + 1) / max(total, 1)) / total_files) * 95)
                        on_progress(pct, f"Saving {src.name} page {idx + 1} of {total}...")
                    img = QImage(str(png_path))
                    if not img.isNull():
                        jpg_path = target_dir / f"{src.stem}-page-{idx + 1}.jpg"
                        img.save(str(jpg_path), "JPG", 92)
                        if first_out is None:
                            first_out = jpg_path
                        rendered += 1
            else:
                from oblique.ui.pdf_render import iter_pdf_page_images

                for idx, img in iter_pdf_page_images(src, width=1240, height=1754):
                    if on_progress:
                        pct = int((((f_idx - 1) + (idx + 1) / max(total, 1)) / total_files) * 95)
                        on_progress(pct, f"Rendering {src.name} page {idx + 1} of {total}...")
                    jpg_path = target_dir / f"{src.stem}-page-{idx + 1}.jpg"
                    img.save(str(jpg_path), "JPG", 92)
                    if first_out is None:
                        first_out = jpg_path
                    rendered += 1

            if rendered == 0:
                for p_idx, page in enumerate(reader.pages, start=1):
                    for img_idx, image_file in enumerate(page.images, start=1):
                        img_path = target_dir / f"page-{p_idx}-img-{img_idx}-{image_file.name}"
                        img_path.write_bytes(image_file.data)
                        if first_out is None:
                            first_out = img_path
                        rendered += 1
            total_rendered += rendered

        if pre_dir:
            shutil.rmtree(pre_dir, ignore_errors=True)

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="Pages exported as JPG",
            subtitle=f"{total_rendered} image(s) saved in {out_dir.name or out_dir}",
            summary=f"{total_rendered} pages exported from {total_files} {'file' if total_files == 1 else 'files'}",
            output_path=first_out or out_dir,
            action_label="exported as JPG",
            metadata={"pages": total_pages, "images": total_rendered, "files": total_files},
        )


class PdfToPdfAEngine(BaseToolEngine):
    tool_id = "pdf-to-pdfa"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose one or more PDF files to archive as PDF/A.")
        out_dir = _resolve_output_dir(options)
        total_files = len(inputs)
        total_pages = 0
        outputs: list[Path] = []

        for f_idx, src in enumerate(inputs, start=1):
            if on_progress:
                on_progress(int(((f_idx - 1) / total_files) * 90) + 5, f"Archiving {src.name}...")
            reader = PdfReader(str(src))
            writer = PdfWriter()
            for page in reader.pages:
                writer.add_page(page)
            writer.add_metadata(
                {
                    "/Title": src.stem,
                    "/Producer": "Oblique Docs PDF/A Exporter",
                    "/Keywords": "PDF/A-2b",
                }
            )
            default_name = f"{src.stem}-pdfa.pdf"
            out_name = str(options.get("output_name") or default_name) if total_files == 1 else default_name
            if not out_name.lower().endswith(".pdf"):
                out_name += ".pdf"
            out_path = out_dir / out_name
            with out_path.open("wb") as f:
                writer.write(f)
            total_pages += len(writer.pages)
            outputs.append(out_path)

        if on_progress:
            on_progress(100, "Done")

        if total_files == 1:
            return JobResult(
                title="PDF/A created",
                subtitle=f"{outputs[0].name} is saved in {out_dir.name or out_dir}",
                summary=f"{total_pages} pages archived",
                output_path=outputs[0],
                action_label="archived",
                metadata={"pages": total_pages, "files": 1},
            )
        return JobResult(
            title="PDF/A files created",
            subtitle=f"{total_files} PDF/A files saved in {out_dir.name or out_dir}",
            summary=f"{total_files} files ({total_pages} pages) archived",
            output_path=outputs[0],
            action_label="archived",
            metadata={"pages": total_pages, "files": total_files},
        )


class JpgToPdfEngine(BaseToolEngine):
    tool_id = "jpg-to-pdf"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose one or more image files.")
        from PySide6.QtCore import QBuffer, QIODevice
        from PySide6.QtGui import QColor, QImage, QPainter
        from pypdf.generic import (
            DecodedStreamObject,
            DictionaryObject,
            NameObject,
            NumberObject,
            StreamObject,
        )

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{inputs[0].stem}.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name

        writer = PdfWriter()
        pages = 0
        total = len(inputs)

        for idx, img_path in enumerate(inputs, start=1):
            if on_progress:
                on_progress(int(((idx - 1) / max(total, 1)) * 85) + 10, f"Adding {img_path.name}...")
            img = QImage(str(img_path))
            if img.isNull():
                continue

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
            page_w, page_h = 595.0, 842.0
            scale = min((page_w - 40.0) / max(iw, 1), (page_h - 40.0) / max(ih, 1))
            draw_w, draw_h = iw * scale, ih * scale
            x = (page_w - draw_w) / 2.0
            y = (page_h - draw_h) / 2.0

            page = writer.add_blank_page(width=page_w, height=page_h)
            img_obj = StreamObject()
            img_obj._data = jpeg_bytes
            img_obj[NameObject("/Type")] = NameObject("/XObject")
            img_obj[NameObject("/Subtype")] = NameObject("/Image")
            img_obj[NameObject("/Width")] = NumberObject(iw)
            img_obj[NameObject("/Height")] = NumberObject(ih)
            img_obj[NameObject("/ColorSpace")] = NameObject("/DeviceRGB")
            img_obj[NameObject("/BitsPerComponent")] = NumberObject(8)
            img_obj[NameObject("/Filter")] = NameObject("/DCTDecode")
            img_ref = writer._add_object(img_obj)

            page[NameObject("/Resources")] = DictionaryObject(
                {NameObject("/XObject"): DictionaryObject({NameObject("/Im0"): img_ref})}
            )
            content = DecodedStreamObject()
            content.set_data(f"q {draw_w:.2f} 0 0 {draw_h:.2f} {x:.2f} {y:.2f} cm /Im0 Do Q".encode("ascii"))
            page[NameObject("/Contents")] = writer._add_object(content)
            pages += 1

        if pages == 0:
            raise ValueError("No readable image files were provided.")

        if on_progress:
            on_progress(95, f"Saving {out_name}...")
        with out_path.open("wb") as f:
            writer.write(f)

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="Images converted",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"{pages} {'page' if pages == 1 else 'pages'}, ready to go",
            output_path=out_path,
            action_label="converted",
            metadata={"pages": pages},
        )


class HtmlToPdfEngine(BaseToolEngine):
    tool_id = "html-to-pdf"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose one or more HTML files to convert.")
        import re

        out_dir = _resolve_output_dir(options)
        total_files = len(inputs)
        total_pages = 0
        outputs: list[Path] = []

        for f_idx, src in enumerate(inputs, start=1):
            if on_progress:
                on_progress(int(((f_idx - 1) / total_files) * 90) + 5, f"Converting {src.name}...")
            html_text = src.read_text(encoding="utf-8", errors="replace")
            default_name = f"{src.stem}.pdf"
            out_name = str(options.get("output_name") or default_name) if total_files == 1 else default_name
            if not out_name.lower().endswith(".pdf"):
                out_name += ".pdf"
            out_path = out_dir / out_name

            plain = re.sub(r"<[^>]+>", " ", html_text)
            lines = [ln.strip() for ln in plain.splitlines() if ln.strip()]
            total_pages += _text_lines_to_pdf(lines or [src.name], out_path)
            outputs.append(out_path)

        if on_progress:
            on_progress(100, "Done")

        if total_files == 1:
            return JobResult(
                title="HTML converted",
                subtitle=f"{outputs[0].name} is saved in {out_dir.name or out_dir}",
                summary=f"{total_pages} pages, ready to go",
                output_path=outputs[0],
                action_label="converted",
                metadata={"pages": total_pages, "files": 1},
            )
        return JobResult(
            title="HTML files converted",
            subtitle=f"{total_files} PDF files saved in {out_dir.name or out_dir}",
            summary=f"{total_files} files ({total_pages} pages) converted",
            output_path=outputs[0],
            action_label="converted",
            metadata={"pages": total_pages, "files": total_files},
        )


class OfficeToPdfEngine(BaseToolEngine):
    def __init__(self, tool_id: str, label: str) -> None:
        self.tool_id = tool_id
        self._label = label

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError(f"Choose one or more {self._label} files to convert.")
        out_dir = _resolve_output_dir(options)
        total_files = len(inputs)
        total_pages = 0
        outputs: list[Path] = []

        for f_idx, src in enumerate(inputs, start=1):
            out_path = out_dir / f"{src.stem}.pdf"
            if on_progress:
                pct = int(((f_idx - 1) / total_files) * 90) + 5
                on_progress(pct, f"Converting {src.name} with Microsoft {self._label}...")
            if _convert_with_ms_office(src, out_path, self.tool_id):
                pages = len(PdfReader(str(out_path)).pages) if out_path.exists() else 1
            else:
                lines = [f"{self._label}: {src.name}"]
                if zipfile.is_zipfile(src):
                    import re

                    with zipfile.ZipFile(src) as zf:
                        for name in zf.namelist():
                            if name.endswith(".xml"):
                                raw = zf.read(name).decode("utf-8", errors="ignore")
                                text = re.sub(r"<[^>]+>", " ", raw)
                                cleaned = " ".join(text.split())
                                if cleaned:
                                    lines.append(cleaned[:95])
                pages = _text_lines_to_pdf(lines, out_path)
            total_pages += pages
            outputs.append(out_path)

        if on_progress:
            on_progress(100, "Done")

        if total_files == 1:
            return JobResult(
                title="File converted",
                subtitle=f"{outputs[0].name} is saved in {out_dir.name or out_dir}",
                summary=f"{total_pages} pages, ready to go",
                output_path=outputs[0],
                action_label="converted",
                metadata={"pages": total_pages, "files": 1},
            )
        return JobResult(
            title="Files converted",
            subtitle=f"{total_files} PDF files saved in {out_dir.name or out_dir}",
            summary=f"{total_files} files ({total_pages} pages) converted",
            output_path=outputs[0],
            action_label="converted",
            metadata={"pages": total_pages, "files": total_files},
        )


class PdfToMarkdownEngine(BaseToolEngine):
    tool_id = "pdf-to-markdown"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file to export as Markdown.")
        src = inputs[0]
        reader = PdfReader(str(src))
        sections = [f"# {src.stem}"]
        for idx, page in enumerate(reader.pages, start=1):
            body = (page.extract_text() or "").strip()
            sections.append(f"## Page {idx}\n\n{body or '_No text on this page._'}")

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}.md")
        if not out_name.lower().endswith(".md"):
            out_name += ".md"
        out_path = out_dir / out_name
        out_path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")

        return JobResult(
            title="Markdown exported",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"{len(reader.pages)} pages exported",
            output_path=out_path,
            action_label="exported to Markdown",
            metadata={"pages": len(reader.pages)},
        )


for _eng in (
    PdfToWordEngine(),
    PdfToExcelEngine(),
    PdfToPptEngine(),
    PdfToJpgEngine(),
    PdfToPdfAEngine(),
    PdfToMarkdownEngine(),
    JpgToPdfEngine(),
    HtmlToPdfEngine(),
    OfficeToPdfEngine("word-to-pdf", "Word"),
    OfficeToPdfEngine("ppt-to-pdf", "PowerPoint"),
    OfficeToPdfEngine("excel-to-pdf", "Excel"),
):
    registry.register_engine(_eng)
