"""Reusable Document Profiles for one-click multi-step presets."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from oblique.core.inspector import scrub_metadata
from oblique.core.paths import get_downloads_dir
from oblique.core.registry import JobResult, registry


@dataclass(frozen=True)
class DocumentProfile:
    id: str
    name: str
    description: str


DOCUMENT_PROFILES: tuple[DocumentProfile, ...] = (
    DocumentProfile("email", "Email-ready", "Compress for smaller size and strip hidden metadata"),
    DocumentProfile("archive", "Long-term archive", "Convert to PDF/A format for archival storage"),
    DocumentProfile("clean", "Clean & private", "Remove hidden metadata and keep original layout"),
)


def apply_profile(profile_id: str, pdf_path: Path, output_dir: Path | None = None) -> JobResult:
    """Apply a named Document Profile to a local PDF and save to output_dir (Downloads)."""
    out_dir = output_dir or get_downloads_dir()
    out_dir.mkdir(parents=True, exist_ok=True)

    if profile_id == "email":
        eng = registry.get_engine("compress")
        assert eng is not None
        return eng.run([pdf_path], {"quality": "Smallest", "output_dir": str(out_dir)})

    if profile_id == "archive":
        eng = registry.get_engine("pdf-to-pdfa")
        assert eng is not None
        return eng.run([pdf_path], {"output_dir": str(out_dir)})

    if profile_id == "clean":
        out_path = scrub_metadata(pdf_path, out_dir)
        return JobResult(
            title="Profile applied: Clean & private",
            subtitle=f"{out_path.name} is saved in {out_dir.name or out_dir}",
            summary="Hidden metadata removed",
            output_path=out_path,
            action_label="cleaned",
        )

    raise ValueError(f"Unknown document profile: {profile_id}")
