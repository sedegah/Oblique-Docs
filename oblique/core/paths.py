"""Cross-platform user Downloads folder resolution (Windows Known Folder aware)."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path


def get_downloads_dir() -> Path:
    """Return the user's Downloads/Oblique folder, creating it if needed."""
    base: Path | None = None
    if sys.platform == "win32":
        try:
            class GUID(ctypes.Structure):
                _fields_ = [
                    ("Data1", ctypes.c_ulong),
                    ("Data2", ctypes.c_ushort),
                    ("Data3", ctypes.c_ushort),
                    ("Data4", ctypes.c_ubyte * 8),
                ]

            guid = GUID(
                0x374DE290,
                0x123F,
                0x4565,
                (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B),
            )
            path_ptr = ctypes.c_wchar_p()
            hr = ctypes.windll.shell32.SHGetKnownFolderPath(
                ctypes.byref(guid), 0, None, ctypes.byref(path_ptr)
            )
            if hr == 0 and path_ptr.value:
                base = Path(path_ptr.value)
                ctypes.windll.ole32.CoTaskMemFree(path_ptr)
        except Exception:
            base = None

    if base is None:
        base = Path.home() / "Downloads"

    target = base / "Oblique"
    target.mkdir(parents=True, exist_ok=True)
    return target
