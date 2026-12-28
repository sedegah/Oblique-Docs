"""Organize category engines: Split, Remove pages, Extract pages, Reorder pages, Scan to PDF."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Callable

from pypdf import PdfReader, PdfWriter

from oblique.core.paths import get_downloads_dir
from oblique.core.registry import BaseToolEngine, JobResult, registry
from oblique.engine.pdf_overlay import parse_page_selection


def _resolve_output_dir(options: dict[str, Any]) -> Path:
    out_dir = Path(options.get("output_dir") or get_downloads_dir())
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir


class SplitPdfEngine(BaseToolEngine):
    tool_id = "split"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file to split.")
        src = inputs[0]
        reader = PdfReader(str(src))
        total = len(reader.pages)
        out_dir = _resolve_output_dir(options)
        target_dir = out_dir / f"{src.stem}-split"
        target_dir.mkdir(parents=True, exist_ok=True)

        first_out: Path | None = None
        for idx, page in enumerate(reader.pages, start=1):
            if on_progress:
                on_progress(int((idx / max(total, 1)) * 95), f"Writing page {idx} of {total}...")
            writer = PdfWriter()
            writer.add_page(page)
            page_path = target_dir / f"{src.stem}-page-{idx}.pdf"
            with page_path.open("wb") as f:
                writer.write(f)
            if first_out is None:
                first_out = page_path

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="File split",
            subtitle=f"{total} files saved in {target_dir.name}",
            summary=f"{total} separate pages, ready to go",
            output_path=first_out or target_dir,
            action_label="split",
            metadata={"pages": total, "output_dir": str(target_dir)},
        )


class RemovePagesEngine(BaseToolEngine):
    tool_id = "remove-pages"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file first.")
        src = inputs[0]
        reader = PdfReader(str(src))
        total = len(reader.pages)
        remove_spec = str(options.get("pages") or "").strip()
        to_remove = set(parse_page_selection(remove_spec, total)) if remove_spec else set()

        kept = [i for i in range(total) if i not in to_remove]
        if not kept:
            raise ValueError("Cannot remove every page from the PDF.")

        writer = PdfWriter()
        for i in kept:
            writer.add_page(reader.pages[i])

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-trimmed.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name
        with out_path.open("wb") as f:
            writer.write(f)

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="Pages removed",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"{len(kept)} pages kept, {len(to_remove)} removed",
            output_path=out_path,
            action_label="trimmed",
            metadata={"pages": len(kept)},
        )


class ExtractPagesEngine(BaseToolEngine):
    tool_id = "extract-pages"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file first.")
        src = inputs[0]
        reader = PdfReader(str(src))
        total = len(reader.pages)
        spec = str(options.get("pages") or "1")
        chosen = parse_page_selection(spec, total)
        if not chosen:
            raise ValueError("No valid pages selected to extract.")

        writer = PdfWriter()
        for i in chosen:
            writer.add_page(reader.pages[i])

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-extracted.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name
        with out_path.open("wb") as f:
            writer.write(f)

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="Pages extracted",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"{len(chosen)} {'page' if len(chosen) == 1 else 'pages'}, ready to go",
            output_path=out_path,
            action_label="extracted",
            metadata={"pages": len(chosen)},
        )


class ReorderPagesEngine(BaseToolEngine):
    tool_id = "reorder-pages"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Choose a PDF file first.")
        src = inputs[0]
        reader = PdfReader(str(src))
        total = len(reader.pages)

        order: list[int] = options.get("order") or list(range(total))
        rotations: dict[int, int] = options.get("rotations") or {}

        writer = PdfWriter()
        for idx in order:
            if 0 <= idx < total:
                page = reader.pages[idx]
                rot = rotations.get(idx, 0) % 360
                if rot:
                    page.rotate(rot)
                writer.add_page(page)

        out_dir = _resolve_output_dir(options)
        out_name = str(options.get("output_name") or f"{src.stem}-organized.pdf")
        if not out_name.lower().endswith(".pdf"):
            out_name += ".pdf"
        out_path = out_dir / out_name
        with out_path.open("wb") as f:
            writer.write(f)

        if on_progress:
            on_progress(100, "Done")

        return JobResult(
            title="Pages organized",
            subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
            summary=f"{len(writer.pages)} pages, ready to go",
            output_path=out_path,
            action_label="organized",
            metadata={"pages": len(writer.pages)},
        )


class ScanToPdfEngine(BaseToolEngine):
    tool_id = "scan-to-pdf"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        if not inputs:
            raise ValueError("Add scanned image or PDF files first.")
        from oblique.engine.convert import JpgToPdfEngine

        if all(p.suffix.lower() == ".pdf" for p in inputs):
            out_dir = _resolve_output_dir(options)
            out_name = str(options.get("output_name") or "Scan.pdf")
            if not out_name.lower().endswith(".pdf"):
                out_name += ".pdf"
            out_path = out_dir / out_name
            if len(inputs) == 1:
                shutil.copy2(inputs[0], out_path)
                pages = len(PdfReader(str(out_path)).pages)
            else:
                writer = PdfWriter()
                for p in inputs:
                    for page in PdfReader(str(p)).pages:
                        writer.add_page(page)
                with out_path.open("wb") as f:
                    writer.write(f)
                pages = len(writer.pages)
            return JobResult(
                title="Scan saved as PDF",
                subtitle=f"{out_name} is saved in {out_dir.name or out_dir}",
                summary=f"{pages} pages, ready to go",
                output_path=out_path,
                action_label="scanned",
                metadata={"pages": pages},
            )
        return JpgToPdfEngine().run(inputs, options, on_progress)


for _eng in (
    SplitPdfEngine(),
    RemovePagesEngine(),
    ExtractPagesEngine(),
    ReorderPagesEngine(),
    ScanToPdfEngine(),
):
    registry.register_engine(_eng)
