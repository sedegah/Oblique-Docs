"""Tool registry, rich tool metadata, and modular processing engine contracts (100% local, zero AI)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable


NAV_ITEMS: list[tuple[str, str]] = [
    ("home", "Home"),
    ("organize", "Organize"),
    ("optimize", "Optimize"),
    ("convert", "Convert"),
    ("edit", "Edit"),
    ("security", "Protect"),
]


@dataclass(frozen=True)
class IntentionGroup:
    """High-level user intention shown on the Home screen (progressive disclosure)."""

    id: str
    title: str
    summary: str
    nav_section: str
    color_key: str
    icon: str
    category_ids: tuple[str, ...]


INTENTION_GROUPS: tuple[IntentionGroup, ...] = (
    IntentionGroup(
        id="organize",
        title="Organize",
        summary="Merge, split, reorder and extract pages.",
        nav_section="organize",
        color_key="organize",
        icon="merge",
        category_ids=("organize",),
    ),
    IntentionGroup(
        id="optimize",
        title="Optimize",
        summary="Compress, repair and OCR documents.",
        nav_section="optimize",
        color_key="optimize",
        icon="compress",
        category_ids=("optimize",),
    ),
    IntentionGroup(
        id="convert",
        title="Convert",
        summary="Convert documents, spreadsheets and images.",
        nav_section="convert",
        color_key="convert-from",
        icon="document",
        category_ids=("convert-to", "convert-from"),
    ),
    IntentionGroup(
        id="edit",
        title="Edit",
        summary="Modify, watermark, number and customize PDFs.",
        nav_section="edit",
        color_key="edit",
        icon="pen",
        category_ids=("edit",),
    ),
    IntentionGroup(
        id="security",
        title="Protect",
        summary="Secure, sign, redact, compare and inspect documents.",
        nav_section="security",
        color_key="security",
        icon="lock",
        category_ids=("security",),
    ),
)


@dataclass(frozen=True)
class ToolSpec:
    id: str
    name: str
    description: str
    nav_section: str
    category_id: str
    icon: str
    implemented: bool = True
    supports_batch: bool = False
    chainable: bool = True
    experience_level: str = "standard"
    accepted_extensions: tuple[str, ...] = (".pdf",)


@dataclass(frozen=True)
class ToolCategory:
    id: str
    title: str
    nav_section: str
    tools: tuple[ToolSpec, ...]


@dataclass
class JobResult:
    title: str
    subtitle: str
    summary: str
    output_path: Path | None = None
    action_label: str = "processed"
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseToolEngine(ABC):
    """Contract implemented by every PDF processing engine."""

    tool_id: str

    @abstractmethod
    def run(
        self,
        inputs: list[Path],
        options: dict[str, Any],
        on_progress: Callable[[int, str], None] | None = None,
    ) -> JobResult:
        """Execute the tool synchronously (called inside a worker thread)."""


TOOL_CATEGORIES: tuple[ToolCategory, ...] = (
    ToolCategory(
        id="organize",
        title="Organize",
        nav_section="organize",
        tools=(
            ToolSpec("merge", "Merge", "Join files into one", "organize", "organize", "merge", supports_batch=True),
            ToolSpec("split", "Split", "Break a file apart", "organize", "organize", "split", chainable=False),
            ToolSpec("remove-pages", "Remove pages", "Delete pages you don’t need", "organize", "organize", "remove"),
            ToolSpec("extract-pages", "Extract pages", "Save chosen pages", "organize", "organize", "extract"),
            ToolSpec("reorder-pages", "Reorder pages", "Arrange pages in order", "organize", "organize", "grid"),
            ToolSpec("scan-to-pdf", "Scan to PDF", "Turn scans into a PDF", "organize", "organize", "scan", supports_batch=True, accepted_extensions=(".pdf", ".png", ".jpg", ".jpeg")),
        ),
    ),
    ToolCategory(
        id="optimize",
        title="Optimize",
        nav_section="optimize",
        tools=(
            ToolSpec("compress", "Compress", "Make the file smaller", "optimize", "optimize", "compress", supports_batch=True),
            ToolSpec("repair", "Repair", "Fix a damaged file", "optimize", "optimize", "repair", experience_level="advanced"),
            ToolSpec("ocr", "OCR", "Make scans searchable", "optimize", "optimize", "ocr", supports_batch=True, experience_level="advanced"),
        ),
    ),
    ToolCategory(
        id="convert-to",
        title="Convert to PDF",
        nav_section="convert",
        tools=(
            ToolSpec("jpg-to-pdf", "JPG to PDF", "Photos and images", "convert", "convert-to", "document", supports_batch=True, accepted_extensions=(".jpg", ".jpeg", ".png", ".bmp")),
            ToolSpec("word-to-pdf", "Word to PDF", "Word documents", "convert", "convert-to", "document", accepted_extensions=(".docx", ".doc")),
            ToolSpec("ppt-to-pdf", "PowerPoint to PDF", "Slide decks", "convert", "convert-to", "document", accepted_extensions=(".pptx", ".ppt")),
            ToolSpec("excel-to-pdf", "Excel to PDF", "Spreadsheets", "convert", "convert-to", "document", accepted_extensions=(".xlsx", ".xls")),
            ToolSpec("html-to-pdf", "HTML to PDF", "Web pages", "convert", "convert-to", "document", accepted_extensions=(".html", ".htm")),
        ),
    ),
    ToolCategory(
        id="convert-from",
        title="Convert from PDF",
        nav_section="convert",
        tools=(
            ToolSpec("pdf-to-jpg", "PDF to JPG", "Pages as images", "convert", "convert-from", "document", chainable=False),
            ToolSpec("pdf-to-word", "PDF to Word", "Editable document", "convert", "convert-from", "document", chainable=False),
            ToolSpec("pdf-to-ppt", "PDF to PowerPoint", "Editable slides", "convert", "convert-from", "document", chainable=False),
            ToolSpec("pdf-to-excel", "PDF to Excel", "Tables as a spreadsheet", "convert", "convert-from", "document", chainable=False),
            ToolSpec("pdf-to-pdfa", "PDF to PDF/A", "For long-term storage", "convert", "convert-from", "document", experience_level="advanced"),
            ToolSpec("pdf-to-markdown", "PDF to Markdown", "Export as plain text markup", "convert", "convert-from", "document", chainable=False),
        ),
    ),
    ToolCategory(
        id="edit",
        title="Edit",
        nav_section="edit",
        tools=(
            ToolSpec("rotate", "Rotate", "Turn pages upright", "edit", "edit", "rotate", supports_batch=True),
            ToolSpec("page-numbers", "Page numbers", "Number every page", "edit", "edit", "grid", supports_batch=True),
            ToolSpec("watermark", "Watermark", "Stamp text or a logo", "edit", "edit", "sparkle", supports_batch=True),
            ToolSpec("crop", "Crop", "Trim the margins", "edit", "edit", "crop", experience_level="advanced"),
            ToolSpec("edit-pdf", "Edit text and images", "Change what’s on the page", "edit", "edit", "pen"),
            ToolSpec("forms", "Forms", "Fill in fields", "edit", "edit", "document"),
        ),
    ),
    ToolCategory(
        id="security",
        title="Protect",
        nav_section="security",
        tools=(
            ToolSpec("unlock", "Unlock", "Remove a known password", "security", "security", "unlock"),
            ToolSpec("protect", "Protect", "Add a password", "security", "security", "lock", supports_batch=True),
            ToolSpec("sign", "Sign", "Add your signature", "security", "security", "pen"),
            ToolSpec("redact", "Redact", "Remove private details", "security", "security", "remove", experience_level="advanced"),
            ToolSpec("compare", "Compare", "See what changed between two PDFs", "security", "security", "split", supports_batch=True, chainable=False),
            ToolSpec("inspect", "Document Inspector", "Check metadata, fonts and privacy", "security", "security", "ocr", chainable=False),
        ),
    ),
)


class ToolRegistry:
    """Central registry of all local PDF tools, metadata, and processing engines."""

    def __init__(self, categories: tuple[ToolCategory, ...] = TOOL_CATEGORIES) -> None:
        self._categories = categories
        self._tools: dict[str, ToolSpec] = {
            tool.id: tool for cat in categories for tool in cat.tools
        }
        self._engines: dict[str, BaseToolEngine] = {}

    @property
    def categories(self) -> tuple[ToolCategory, ...]:
        return self._categories

    @property
    def intentions(self) -> tuple[IntentionGroup, ...]:
        return INTENTION_GROUPS

    def categories_for_intention(self, intention_id: str) -> list[ToolCategory]:
        group = next((g for g in INTENTION_GROUPS if g.id == intention_id), None)
        if not group:
            return []
        return [c for c in self._categories if c.id in group.category_ids]

    def tool_count_for_intention(self, intention_id: str) -> int:
        return sum(len(c.tools) for c in self.categories_for_intention(intention_id))

    def all_tools(self) -> list[ToolSpec]:
        return list(self._tools.values())

    def get_tool(self, tool_id: str) -> ToolSpec | None:
        return self._tools.get(tool_id)

    def search(self, query: str) -> list[tuple[ToolCategory, list[ToolSpec]]]:
        q = query.strip().lower()
        results: list[tuple[ToolCategory, list[ToolSpec]]] = []
        for cat in self._categories:
            matched = [
                t
                for t in cat.tools
                if not q
                or q in t.name.lower()
                or q in t.description.lower()
                or q in cat.title.lower()
            ]
            if matched:
                results.append((cat, matched))
        return results

    def register_engine(self, engine: BaseToolEngine) -> None:
        self._engines[engine.tool_id] = engine

    def get_engine(self, tool_id: str) -> BaseToolEngine | None:
        return self._engines.get(tool_id)


registry = ToolRegistry()
