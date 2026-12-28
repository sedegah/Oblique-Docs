"""Oblique Docs dark design system tokens, exact TTF font loader, and studio-grade QSS."""

from __future__ import annotations

import sys
from pathlib import Path
from PySide6.QtGui import QFontDatabase


def _resolve_assets_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "oblique" / "assets"
    return Path(__file__).resolve().parent.parent / "assets"


ASSETS_DIR = _resolve_assets_dir()
LOGO_PATH = ASSETS_DIR / "logo.png"
FONTS_DIR = ASSETS_DIR / "fonts"

DARK_COLORS = {
    "paper": "#121216",
    "surface": "#1B1B22",
    "surface_elevated": "#23232C",
    "secondary": "#282833",
    "secondary_hover": "#333241",
    "border": "#2A2935",
    "hairline": "#2D2C39",
    "input_border": "#3E3D4E",
    "page_border": "#3A3948",
    "page_bg": "#FFFFFF",
    "page_line": "#C9C7BF",
    "ink": "#F2F1F7",
    "ink_on_accent": "#111113",
    "muted": "#9E9CB0",
    "violet": "#8A80FF",
    "violet_hover": "#9B93FF",
    "violet_soft": "#28254A",
    "dark_btn_bg": "#111113",
    "dark_btn_fg": "#F2F1F7",
}

LIGHT_COLORS = {
    "paper": "#E4E3EA",
    "surface": "#EFEEF3",
    "surface_elevated": "#F6F5FA",
    "secondary": "#D5D3DF",
    "secondary_hover": "#C7C4D4",
    "border": "#D5D3DF",
    "hairline": "#DCDAE5",
    "input_border": "#A9A7B6",
    "page_border": "#BDBBC8",
    "page_bg": "#FFFFFF",
    "page_line": "#C9C7BF",
    "ink": "#111113",
    "ink_on_accent": "#111113",
    "muted": "#4F4E59",
    "violet": "#8A80FF",
    "violet_hover": "#7B70F5",
    "violet_soft": "#E9E7FF",
    "dark_btn_bg": "#111113",
    "dark_btn_fg": "#EFEEF3",
}

DARK_CATEGORY_COLORS: dict[str, tuple[str, str]] = {
    "organize": ("#FF9E88", "#FF8A70"),
    "optimize": ("#9DE098", "#8FD18A"),
    "convert-to": ("#FFE082", "#FFD45C"),
    "convert-from": ("#85CEFF", "#6FC3FF"),
    "edit": ("#F7B2DF", "#F29BD4"),
    "security": ("#8EECE0", "#7FE0D0"),
}

LIGHT_CATEGORY_COLORS: dict[str, tuple[str, str]] = {
    "organize": ("#9E3019", "#FF8A70"),
    "optimize": ("#245F23", "#8FD18A"),
    "convert-to": ("#6B4E00", "#FFD45C"),
    "convert-from": ("#11578A", "#6FC3FF"),
    "edit": ("#8A2868", "#F29BD4"),
    "security": ("#0C5E52", "#7FE0D0"),
}

COLORS = dict(DARK_COLORS)
CATEGORY_COLORS: dict[str, tuple[str, str]] = dict(DARK_CATEGORY_COLORS)


def set_theme_palette(mode: str) -> None:
    """Switch active palette between 'dark' and 'light' in place."""
    if mode.strip().lower() == "light":
        COLORS.update(LIGHT_COLORS)
        CATEGORY_COLORS.update(LIGHT_CATEGORY_COLORS)
    else:
        COLORS.update(DARK_COLORS)
        CATEGORY_COLORS.update(DARK_CATEGORY_COLORS)

FONTS = {
    "display": "Bricolage Grotesque",
    "body": "Instrument Sans",
}


def load_app_fonts() -> list[str]:
    """Load exact Bricolage Grotesque and Instrument Sans TTF fonts into Qt."""
    loaded: list[str] = []
    if not FONTS_DIR.exists():
        return loaded
    for ext in ("*.ttf", "*.otf"):
        for font_file in sorted(FONTS_DIR.glob(ext)):
            font_id = QFontDatabase.addApplicationFont(str(font_file))
            if font_id != -1:
                loaded.extend(QFontDatabase.applicationFontFamilies(font_id))
    return loaded


def build_stylesheet() -> str:
    """Return the global dark Qt stylesheet preserving the Oblique Docs geometry & fonts."""
    c = COLORS
    display = FONTS["display"]
    body = FONTS["body"]
    return f"""
    * {{
        font-family: "{body}", sans-serif;
    }}

    QMainWindow, QWidget#AppRoot {{
        background-color: {c["paper"]};
        color: {c["ink"]};
        font-family: "{body}", sans-serif;
        font-size: 14px;
    }}

    QWidget#Sidebar {{
        background-color: {c["paper"]};
        border-right: 1px solid {c["border"]};
    }}

    QLabel#BrandTitle {{
        font-family: "{display}", sans-serif;
        font-size: 18px;
        font-weight: 700;
        color: {c["ink"]};
    }}

    QLabel#SidebarFooter {{
        color: {c["muted"]};
        font-size: 12px;
        padding: 4px 6px;
    }}

    QLabel#GreetingLabel {{
        color: {c["muted"]};
        font-size: 15px;
        font-weight: 500;
    }}

    QLabel#PageTitle {{
        font-family: "{display}", sans-serif;
        font-size: 38px;
        font-weight: 800;
        color: {c["ink"]};
    }}

    QLabel#PageSubtitle {{
        color: {c["muted"]};
        font-size: 14px;
    }}

    QLabel#CategoryHeading {{
        font-family: "{display}", sans-serif;
        font-size: 19px;
        font-weight: 700;
    }}

    QLabel#InspectorHeading {{
        font-family: "{display}", sans-serif;
        font-size: 22px;
        font-weight: 700;
        color: {c["ink"]};
    }}

    QLabel#DoneHeading {{
        font-family: "{display}", sans-serif;
        font-size: 30px;
        font-weight: 800;
        color: {c["ink"]};
    }}

    QLabel#ConvertSlash {{
        font-family: "{display}", sans-serif;
        font-size: 56px;
        font-weight: 800;
        color: {c["violet"]};
    }}

    QLabel#MutedText {{
        color: {c["muted"]};
        font-size: 13px;
    }}

    QLabel#FieldLabel {{
        color: {c["ink"]};
        font-size: 13px;
        font-weight: 600;
    }}

    QLineEdit#SearchInput {{
        min-height: 50px;
        background-color: {c["surface"]};
        color: {c["ink"]};
        border: 1px solid {c["input_border"]};
        border-top-left-radius: 4px;
        border-top-right-radius: 16px;
        border-bottom-right-radius: 4px;
        border-bottom-left-radius: 16px;
        padding: 0 18px;
        font-size: 14px;
    }}
    QLineEdit#SearchInput:focus {{
        border: 2px solid {c["violet"]};
        background-color: {c["surface_elevated"]};
    }}

    QLineEdit#FieldInput, QComboBox#FieldInput {{
        min-height: 42px;
        background-color: {c["paper"]};
        color: {c["ink"]};
        border: 1px solid {c["input_border"]};
        border-radius: 4px;
        padding: 0 12px;
        font-size: 14px;
    }}
    QLineEdit#FieldInput:focus, QComboBox#FieldInput:focus {{
        border: 2px solid {c["violet"]};
        background-color: {c["surface_elevated"]};
    }}

    QFrame#ObliquePanel {{
        background-color: {c["surface"]};
        border: 1px solid {c["hairline"]};
        border-top-left-radius: 4px;
        border-top-right-radius: 18px;
        border-bottom-right-radius: 4px;
        border-bottom-left-radius: 18px;
    }}

    QFrame#MergeFileRow {{
        background-color: {c["secondary"]};
        border: 1px solid {c["hairline"]};
        border-top-left-radius: 4px;
        border-top-right-radius: 16px;
        border-bottom-right-radius: 4px;
        border-bottom-left-radius: 16px;
    }}

    QFrame#TabStrip {{
        background-color: {c["paper"]};
        border-bottom: 1px solid {c["border"]};
    }}

    QPushButton#IconChip {{
        background-color: {c["surface_elevated"]};
        color: {c["ink"]};
        border: 1px solid {c["hairline"]};
        border-top-left-radius: 4px;
        border-top-right-radius: 10px;
        border-bottom-right-radius: 4px;
        border-bottom-left-radius: 10px;
        min-width: 30px;
        max-width: 30px;
        min-height: 30px;
        max-height: 30px;
        font-weight: 600;
    }}
    QPushButton#IconChip:hover {{
        background-color: {c["violet"]};
        color: {c["ink_on_accent"]};
        border-color: {c["violet"]};
    }}

    QPushButton#ChooseFilesBtn {{
        min-height: 44px;
        padding: 0 26px;
        border: none;
        background-color: {c["dark_btn_bg"]};
        color: {c["dark_btn_fg"]};
        font-weight: 600;
        font-size: 14px;
    }}
    QPushButton#ChooseFilesBtn:hover {{
        background-color: #26262E;
    }}

    QCheckBox {{
        spacing: 8px;
        color: {c["ink"]};
        font-size: 13px;
    }}

    QScrollArea {{
        border: none;
        background-color: transparent;
    }}
    QScrollArea > QWidget > QWidget {{
        background-color: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 4px 0;
    }}
    QScrollBar::handle:vertical {{
        background: {c["input_border"]};
        border-radius: 4px;
        min-height: 30px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    """
