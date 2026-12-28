"""Working Merge PDF engine powered by pypdf."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from pypdf import PdfReader, PdfWriter

from oblique.core.paths import get_downloads_dir
from oblique.core.registry import BaseToolEngine, JobResult, registry


@dataclass
class PdfFileInfo:
    path: Path
    name: str
    pages: int
    size_bytes: int

    @property
    def size_label(self) -> str:
        return format_bytes(self.size_bytes)


def format_bytes(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.0f} KB"
    return f"{num_bytes / (1024 * 1024):.1f} MB"


def inspect_pdf(path: Path) -> PdfFileInfo:
    """Read page count and file size from a local PDF file."""
    reader = PdfReader(str(path))
    return PdfFileInfo(
        path=path,
        name=path.name,
        pages=len(reader.pages),
        size_bytes=path.stat().st_size,
    )


class MergePdfEngine(BaseToolEngine):
    """Combines two or more local PDF files in order into a single output PDF."""

    tool_id = "merge"

    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        page_plan = options.get("page_plan")
        if not page_plan and len(inputs) < 2:
            raise ValueError("Add at least two PDF files to merge.")
        if page_plan and len(inputs) < 1:
            raise ValueError("Add at least one PDF file to merge.")

        output_dir = Path(options.get("output_dir") or get_downloads_dir())
        output_name = str(options.get("output_name") or "Merged.pdf").strip()
        if not output_name.lower().endswith(".pdf"):
            output_name += ".pdf"

        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / output_name

        writer = PdfWriter()
        total_pages = 0
        total_files = len(inputs)

        if isinstance(page_plan, list) and page_plan:
            readers: dict[int, PdfReader] = {}
            plan_len = len(page_plan)
            for idx, entry in enumerate(page_plan):
                if not isinstance(entry, dict):
                    continue
                f_idx = int(entry.get("file_index", -1))
                p_idx = int(entry.get("page_index", -1))
                if f_idx < 0 or f_idx >= total_files:
                    continue
                if f_idx not in readers:
                    readers[f_idx] = PdfReader(str(inputs[f_idx]))
                reader = readers[f_idx]
                if 0 <= p_idx < len(reader.pages):
                    writer.add_page(reader.pages[p_idx])
                    total_pages += 1
                if on_progress:
                    pct = int(((idx + 1) / max(1, plan_len)) * 90)
                    on_progress(pct, f"Arranging page {idx + 1} of {plan_len}...")
            if total_pages == 0:
                raise ValueError("No valid pages selected to merge.")
        else:
            for index, pdf_path in enumerate(inputs, start=1):
                if on_progress:
                    pct = int(((index - 1) / total_files) * 90)
                    on_progress(pct, f"Reading {pdf_path.name}...")
                reader = PdfReader(str(pdf_path))
                for page in reader.pages:
                    writer.add_page(page)
                    total_pages += 1

        if on_progress:
            on_progress(95, f"Writing {output_name}...")

        with output_path.open("wb") as out_file:
            writer.write(out_file)

        if on_progress:
            on_progress(100, "Done")

        folder_label = output_dir.name or str(output_dir)
        return JobResult(
            title="Files merged",
            subtitle=f"{output_name} is saved in {folder_label}",
            summary=f"{total_pages} pages, ready to go",
            output_path=output_path,
            action_label="merged",
            metadata={"pages": total_pages, "files": total_files},
        )


registry.register_engine(MergePdfEngine())
