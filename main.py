"""Entry point for Oblique Docs desktop application."""

from __future__ import annotations

import logging  
import os
import sys
from pathlib import Path

from oblique.app import ObliqueMainWindow, create_app

logging.getLogger("pypdf").setLevel(logging.ERROR)


def main() -> int:
    if "--smoke-test" in sys.argv:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = create_app(sys.argv)
        window = ObliqueMainWindow()
        window.close()
        app.processEvents()
        return 0

    app = create_app(sys.argv)
    window = ObliqueMainWindow()

    cli_files = [
        Path(arg)
        for arg in sys.argv[1:]
        if not arg.startswith("-") and Path(arg).exists()
    ]
    if cli_files:
        window._on_files_dropped_home(cli_files)

    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
