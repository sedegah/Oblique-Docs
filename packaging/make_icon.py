"""Generate a multi-resolution Windows .ico file from oblique/assets/logo.png."""

from __future__ import annotations

import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage

SIZES = (16, 24, 32, 48, 64, 128, 256)


def generate_ico(png_path: Path, ico_path: Path) -> None:
    src = QImage(str(png_path))
    if src.isNull():
        raise FileNotFoundError(f"Cannot load source image: {png_path}")

    png_blobs: list[tuple[int, bytes]] = []
    for size in SIZES:
        scaled = src.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        scaled.save(buf, "PNG")
        png_blobs.append((size, bytes(buf.data())))

    header = struct.pack("<HHH", 0, 1, len(png_blobs))
    offset = 6 + 16 * len(png_blobs)
    entries = bytearray()
    payload = bytearray()

    for size, data in png_blobs:
        dim = 0 if size >= 256 else size
        entries.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset))
        payload.extend(data)
        offset += len(data)

    ico_path.write_bytes(header + bytes(entries) + bytes(payload))
    print(f"Generated {ico_path} ({len(png_blobs)} sizes, {ico_path.stat().st_size} bytes)")


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    generate_ico(root / "oblique" / "assets" / "logo.png", root / "oblique" / "assets" / "logo.ico")
