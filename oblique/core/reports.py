"""Structured Processing Reports for completed document operations."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from oblique.core.paths import get_downloads_dir
from oblique.engine.merge import format_bytes


@dataclass
class ProcessingReport:
    tool_name: str
    input_names: list[str]
    input_bytes: int
    output_path: Path | None
    output_bytes: int
    pages: int
    duration_seconds: float
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    notes: list[str] = field(default_factory=list)

    @property
    def size_change_label(self) -> str:
        if self.input_bytes <= 0 or self.output_bytes <= 0:
            return ""
        diff = self.output_bytes - self.input_bytes
        pct = (diff / self.input_bytes) * 100.0
        if diff < 0:
            return f"{abs(pct):.0f}% smaller"
        if diff > 0:
            return f"{pct:.0f}% larger"
        return "Same size"

    def to_summary_lines(self) -> list[str]:
        lines = [
            f"Operation: {self.tool_name}",
            f"Completed: {self.timestamp} ({self.duration_seconds:.2f}s)",
            f"Inputs: {', '.join(self.input_names) if self.input_names else '—'} ({format_bytes(self.input_bytes)})",
        ]
        if self.output_path:
            delta = f" ({self.size_change_label})" if self.size_change_label else ""
            lines.append(
                f"Output: {self.output_path.name} ({format_bytes(self.output_bytes)}{delta})"
            )
        if self.pages:
            lines.append(f"Pages: {self.pages}")
        lines.extend(self.notes)
        return lines

    def export_text(self, output_dir: Path | None = None) -> Path:
        out_dir = output_dir or get_downloads_dir()
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = self.output_path.stem if self.output_path else self.tool_name.lower().replace(" ", "-")
        report_path = out_dir / f"{stem}-report.txt"
        header = "Oblique Docs — Processing Report\n" + "=" * 34 + "\n\n"
        report_path.write_text(header + "\n".join(self.to_summary_lines()) + "\n", encoding="utf-8")
        return report_path
