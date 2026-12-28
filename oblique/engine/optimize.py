"""Optimize category engines: Compress, Repair, and fast native Windows offline OCR."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

from pypdf import PdfReader, PdfWriter

from oblique.core.paths import get_downloads_dir
from oblique.core.registry import BaseToolEngine, JobResult, registry
from oblique.engine.merge import format_bytes
from oblique.engine.pdf_overlay import make_invisible_ocr_overlay_page


def _resolve_output_dir(options: dict[str, Any]) -> Path:
    out_dir = Path(options.get("output_dir") or get_downloads_dir())
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


_WIN_OCR_PS = r"""
param([string]$InputJson, [string]$OutputJson)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    return $netTask.Result
}
[void][Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
[void][Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime]

$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) {
    $lang = ([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | Select-Object -First 1)
    if ($null -ne $lang) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang) }
}
if ($null -eq $engine) { throw "No Windows OCR language pack available." }

$files = Get-Content -Raw -Path $InputJson | ConvertFrom-Json
$results = @()
foreach ($imgPath in $files) {
    $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($imgPath)) ([Windows.Storage.StorageFile])
    $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $ocr = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $lines = @()
    foreach ($line in $ocr.Lines) {
        $words = @()
        foreach ($w in $line.Words) {
            $r = $w.BoundingRect
            $words += @{ t = $w.Text; x = [double]$r.X; y = [double]$r.Y; w = [double]$r.Width; h = [double]$r.Height }
        }
        $lines += @{ text = $line.Text; words = $words }
    }
    $results += @{ path = $imgPath; text = $ocr.Text; lines = $lines }
    $stream.Dispose()
}
$jsonOut = $results | ConvertTo-Json -Depth 6 -Compress
[System.IO.File]::WriteAllText($OutputJson, $jsonOut, [System.Text.Encoding]::UTF8)
"""


def _run_linux_tesseract_ocr(image_paths: list[Path]) -> list[dict[str, Any]]:
    tess = shutil.which("tesseract")
    if not tess or not image_paths:
        return []
    results: list[dict[str, Any]] = []
    for img_path in image_paths:
        proc = subprocess.run(
            [tess, str(img_path), "stdout", "--psm", "3", "tsv"],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            results.append({"path": str(img_path), "text": "", "lines": []})
            continue
        words: list[dict[str, Any]] = []
        tokens: list[str] = []
        for row in proc.stdout.splitlines()[1:]:
            cols = row.split("\t")
            if len(cols) >= 12 and cols[11].strip():
                txt = cols[11].strip()
                tokens.append(txt)
                try:
                    words.append(
                        {
                            "t": txt,
                            "x": float(cols[6]),
                            "y": float(cols[7]),
                            "w": float(cols[8]),
                            "h": float(cols[9]),
                        }
                    )
                except ValueError:
                    pass
        full_text = " ".join(tokens)
        results.append(
            {
                "path": str(img_path),
                "text": full_text,
                "lines": [{"text": full_text, "words": words}] if words else [],
            }
        )
    return results


def _run_windows_native_ocr(image_paths: list[Path]) -> list[dict[str, Any]]:
    """Run built-in offline OCR (Windows.Media.Ocr on Windows, Tesseract on Linux)."""
    if not image_paths:
        return []
    if sys.platform != "win32":
        return _run_linux_tesseract_ocr(image_paths)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        script_path = tmp_dir / "win_ocr.ps1"
        input_json = tmp_dir / "inputs.json"
        output_json = tmp_dir / "output.json"
        script_path.write_text(_WIN_OCR_PS, encoding="utf-8")
        input_json.write_text(json.dumps([str(p) for p in image_paths]), encoding="utf-8")

        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
                "-InputJson",
                str(input_json),
                "-OutputJson",
                str(output_json),
            ],
            capture_output=True,
            text=True,
            timeout=180,
            creationflags=creation_flags,
        )
        if proc.returncode != 0 or not output_json.exists():
            return []
        raw_text = output_json.read_text(encoding="utf-8-sig", errors="replace").strip()
        if not raw_text:
            return []
        parsed = json.loads(raw_text, strict=False)
        return parsed if isinstance(parsed, list) else [parsed]


class CompressPdfEngine(BaseToolEngine):
    tool_id = "compress"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose one or more files to compress.")

        import zipfile

        quality_raw = str(options.get("quality") or options.get("Quality") or "Balanced").lower()
        if "small" in quality_raw:
            jpeg_quality = 55
            max_dim = 1600
        elif "best" in quality_raw:
            jpeg_quality = 90
            max_dim = 3200
        else:
            jpeg_quality = 78
            max_dim = 2200

        out_dir = _resolve_output_dir(options)
        total_files = len(inputs)
        total_orig = 0
        total_new = 0
        total_pages = 0
        outputs: list[Path] = []

        for f_idx, src in enumerate(inputs, start=1):
            if not src.exists():
                raise ValueError(f"Could not find {src.name}.")
            orig_size = src.stat().st_size
            total_orig += orig_size
            suffix = src.suffix.lower()

            if on_progress:
                pct = int(((f_idx - 1) / total_files) * 90) + 5
                on_progress(pct, f"Compressing {src.name}...")

            if suffix == ".pdf":
                with src.open("rb") as fh:
                    head = fh.read(8)
                if b"%PDF-" not in head:
                    raise ValueError(f"{src.name} is not a valid PDF file.")
                reader = PdfReader(str(src), strict=False)
                writer = PdfWriter()
                for page in reader.pages:
                    dest = writer.add_page(page)
                    try:
                        dest.compress_content_streams()
                    except Exception:
                        pass
                if "small" in quality_raw:
                    writer.add_metadata({})
                total_pages += len(reader.pages)
                out_name = (
                    str(options.get("output_name") or f"{src.stem}-compressed.pdf")
                    if total_files == 1
                    else f"{src.stem}-compressed.pdf"
                )
                if not out_name.lower().endswith(".pdf"):
                    out_name += ".pdf"
                out_path = out_dir / out_name
                with out_path.open("wb") as f:
                    writer.write(f)
            elif suffix in (".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif"):
                from PySide6.QtCore import Qt
                from PySide6.QtGui import QColor, QImage, QPainter

                img = QImage(str(src))
                if img.isNull():
                    raise ValueError(f"Could not read image {src.name}.")
                if img.width() > max_dim or img.height() > max_dim:
                    img = img.scaled(
                        max_dim,
                        max_dim,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                rgb = QImage(img.size(), QImage.Format.Format_RGB32)
                rgb.fill(QColor("#FFFFFF"))
                p = QPainter(rgb)
                p.drawImage(0, 0, img)
                p.end()
                out_path = out_dir / f"{src.stem}-compressed.jpg"
                rgb.save(str(out_path), "JPG", jpeg_quality)
                total_pages += 1
            elif suffix in (".docx", ".pptx", ".xlsx") and zipfile.is_zipfile(src):
                from PySide6.QtCore import QBuffer, QIODevice
                from PySide6.QtGui import QImage

                out_path = out_dir / f"{src.stem}-compressed{suffix}"
                with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(
                    out_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
                ) as zout:
                    for item in zin.infolist():
                        data = zin.read(item.filename)
                        lower_name = item.filename.lower()
                        if lower_name.endswith((".jpg", ".jpeg", ".png")) and len(data) > 40_000:
                            img = QImage.fromData(data)
                            if not img.isNull():
                                buf = QBuffer()
                                buf.open(QIODevice.OpenModeFlag.WriteOnly)
                                fmt = "JPG" if lower_name.endswith((".jpg", ".jpeg")) else "PNG"
                                img.save(buf, fmt, jpeg_quality if fmt == "JPG" else 20)
                                cand = bytes(buf.data())
                                if 0 < len(cand) < len(data):
                                    data = cand
                        zout.writestr(item.filename, data)
            else:
                out_path = out_dir / f"{src.stem}-compressed.zip"
                with zipfile.ZipFile(
                    out_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
                ) as zout:
                    zout.write(src, arcname=src.name)

            total_new += out_path.stat().st_size
            outputs.append(out_path)

        if on_progress:
            on_progress(100, "Done")

        if total_files == 1:
            return JobResult(
                title="File compressed",
                subtitle=f"{outputs[0].name} is saved in {out_dir.name or out_dir}",
                summary=f"{format_bytes(total_orig)} → {format_bytes(total_new)}, ready to go",
                output_path=outputs[0],
                action_label="compressed",
                metadata={"pages": total_pages, "files": 1, "original_bytes": total_orig, "compressed_bytes": total_new},
            )
        return JobResult(
            title="Files compressed",
            subtitle=f"{total_files} compressed files saved in {out_dir.name or out_dir}",
            summary=f"{total_files} files: {format_bytes(total_orig)} → {format_bytes(total_new)}",
            output_path=outputs[0],
            action_label="compressed",
            metadata={"pages": total_pages, "files": total_files, "original_bytes": total_orig, "compressed_bytes": total_new},
        )


class RepairPdfEngine(BaseToolEngine):
    tool_id = "repair"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file to repair.")
        src = inputs[0]
        if on_progress:
            on_progress(30, "Recovering PDF structure...")
        reader = PdfReader(str(src), strict=False)
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-repaired.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name
        with out_path.open("wb") as f:
            writer.write(f)

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="File repaired",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"{len(writer.pages)} pages recovered",
            output_path=out_path,
            action_label="repaired",
            metadata={"pages": len(writer.pages)},
        )


class OcrPdfEngine(BaseToolEngine):
    """Offline OCR engine using Windows native OCR + invisible selectable PDF text layer."""

    tool_id = "ocr"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file to run OCR.")
        src = inputs[0]
        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-searchable.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name

        ocrmypdf = shutil.which("ocrmypdf")
        if ocrmypdf:
            if on_progress:
                on_progress(40, "Recognizing text...")
            try:
                subprocess.run(
                    [ocrmypdf, "--skip-text", str(src), str(out_path)],
                    check=True,
                    capture_output=True,
                    timeout=180,
                )
                pages = len(PdfReader(str(out_path)).pages)
                return JobResult(
                    title="OCR complete",
                    subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
                    summary=f"{pages} searchable pages ready",
                    output_path=out_path,
                    action_label="OCR applied",
                    metadata={"pages": pages},
                )
            except Exception:
                pass

        if sys.platform != "win32" and not shutil.which("tesseract"):
            raise ValueError(
                "Offline OCR on Linux requires Tesseract. Install it with: sudo apt install tesseract-ocr"
            )

        reader = PdfReader(str(src))
        total_pages = len(reader.pages)
        render_w, render_h = 1240, 1754

        if on_progress:
            on_progress(15, f"Preparing {total_pages} page(s) for text recognition...")

        from oblique.ui.pdf_render import iter_pdf_page_images

        recognized_words_total = 0
        pre_rendered = [Path(p) for p in (options.get("_pre_rendered_images") or []) if Path(p).exists()]
        pre_dir = options.get("_pre_rendered_dir")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            if pre_rendered:
                img_paths = pre_rendered
            else:
                img_paths = []
                for idx, img in iter_pdf_page_images(src, width=render_w, height=render_h):
                    p = tmp_dir / f"page_{idx:04d}.png"
                    img.save(str(p), "PNG")
                    img_paths.append(p)

            if on_progress:
                on_progress(45, "Recognizing text offline...")

            ocr_results = _run_windows_native_ocr(img_paths)

            if on_progress:
                on_progress(80, "Embedding searchable text layer...")

            writer = PdfWriter()
            for idx, page in enumerate(reader.pages):
                dest = writer.add_page(page)
                if idx < len(ocr_results):
                    page_ocr = ocr_results[idx]
                    word_tuples: list[tuple[str, float, float, float, float]] = []
                    for line in page_ocr.get("lines") or []:
                        for w in line.get("words") or []:
                            word_tuples.append(
                                (str(w["t"]), float(w["x"]), float(w["y"]), float(w["w"]), float(w["h"]))
                            )
                    if word_tuples:
                        recognized_words_total += len(word_tuples)
                        pw = float(dest.mediabox.width)
                        ph = float(dest.mediabox.height)
                        overlay = make_invisible_ocr_overlay_page(
                            pw, ph, word_tuples, float(render_w), float(render_h)
                        )
                        dest.merge_page(overlay)

            with out_path.open("wb") as f:
                writer.write(f)

        if pre_dir:
            shutil.rmtree(pre_dir, ignore_errors=True)

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="OCR complete",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"{total_pages} searchable pages ({recognized_words_total} words recognized)",
            output_path=out_path,
            action_label="OCR applied",
            metadata={"pages": total_pages, "words": recognized_words_total},
        )


for _eng in (CompressPdfEngine(), RepairPdfEngine(), OcrPdfEngine()):
    registry.register_engine(_eng)
