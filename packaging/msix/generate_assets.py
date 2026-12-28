"""Generate Windows MSIX visual tile and store PNG assets from logo.png."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter


def _make_asset(logo: QImage, width: int, height: int, out_path: Path, bg: str | None = None) -> None:
    canvas = QImage(width, height, QImage.Format.Format_ARGB32)
    if bg:
        canvas.fill(QColor(bg))
    else:
        canvas.fill(Qt.GlobalColor.transparent)

    pad = int(min(width, height) * 0.14)
    target_size = min(width, height) - pad * 2
    scaled = logo.scaled(
        target_size,
        target_size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    x = (width - scaled.width()) // 2
    y = (height - scaled.height()) // 2
    painter.drawImage(x, y, scaled)
    painter.end()
    canvas.save(str(out_path), "PNG")


def main() -> None:
    _app = QGuiApplication([])
    root = Path(__file__).resolve().parents[2]
    logo_path = root / "oblique" / "assets" / "logo.png"
    out_dir = Path(__file__).resolve().parent / "Assets"
    out_dir.mkdir(parents=True, exist_ok=True)

    logo = QImage(str(logo_path))
    if logo.isNull():
        raise FileNotFoundError(f"Could not load {logo_path}")

    _make_asset(logo, 44, 44, out_dir / "Square44x44Logo.png")
    _make_asset(logo, 50, 50, out_dir / "StoreLogo.png")
    _make_asset(logo, 150, 150, out_dir / "Square150x150Logo.png")
    _make_asset(logo, 310, 150, out_dir / "Wide310x150Logo.png", bg="#14111f")
    _make_asset(logo, 620, 300, out_dir / "SplashScreen.png", bg="#14111f")
    print(f"Generated MSIX assets in {out_dir}")


if __name__ == "__main__":
    main()
