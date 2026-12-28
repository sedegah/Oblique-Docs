"""Context-aware document analyzer for non-intrusive contextual suggestions."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader

from oblique.engine.merge import format_bytes


@dataclass(frozen=True)
class ContextualSuggestion:
    message: str
    action_label: str
    tool_id: str


@dataclass
class DocumentContext:
    paths: list[Path]
    page_count: int = 0
    size_label: str = ""
    is_encrypted: bool = False
    has_searchable_text: bool = True
    has_attachments: bool = False
    metadata: dict[str, str] = field(default_factory=dict)
    suggestions: list[ContextualSuggestion] = field(default_factory=list)


def analyze_documents(paths: list[Path]) -> DocumentContext:
    """Inspect one or more local files and return smart, non-intrusive suggestions."""
    ctx = DocumentContext(paths=paths)
    pdfs = [p for p in paths if p.suffix.lower() == ".pdf" and p.exists()]

    if len(pdfs) >= 2:
        ctx.suggestions.append(
            ContextualSuggestion(
                message=f"{len(pdfs)} PDFs ready to combine.",
                action_label="Merge PDF",
                tool_id="merge",
            )
        )
        if len(pdfs) == 2:
            ctx.suggestions.append(
                ContextualSuggestion(
                    message="Want to see what changed between these two files?",
                    action_label="Compare",
                    tool_id="compare",
                )
            )
        return ctx

    if len(pdfs) == 1:
        pdf = pdfs[0]
        ctx.size_label = format_bytes(pdf.stat().st_size)
        try:
            reader = PdfReader(str(pdf))
            ctx.is_encrypted = reader.is_encrypted
            if reader.is_encrypted:
                ctx.suggestions.append(
                    ContextualSuggestion(
                        message="This PDF is password-protected.",
                        action_label="Unlock",
                        tool_id="unlock",
                    )
                )
                return ctx

            ctx.page_count = len(reader.pages)
            sample_text = "".join(
                (reader.pages[i].extract_text() or "").strip()
                for i in range(min(3, ctx.page_count))
            )
            ctx.has_searchable_text = len(sample_text) > 10
            if not ctx.has_searchable_text and ctx.page_count > 0:
                ctx.suggestions.append(
                    ContextualSuggestion(
                        message="This document looks like a scan with no searchable text.",
                        action_label="Run OCR",
                        tool_id="ocr",
                    )
                )

            if pdf.stat().st_size > 2 * 1024 * 1024:
                ctx.suggestions.append(
                    ContextualSuggestion(
                        message=f"Large file ({ctx.size_label}). Make it easier to share.",
                        action_label="Compress",
                        tool_id="compress",
                    )
                )

            if reader.metadata:
                for k, v in reader.metadata.items():
                    if v:
                        ctx.metadata[str(k).lstrip("/")] = str(v)
        except Exception:
            ctx.suggestions.append(
                ContextualSuggestion(
                    message="This file may have structural issues.",
                    action_label="Repair",
                    tool_id="repair",
                )
            )

    return ctx
