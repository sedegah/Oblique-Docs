"""In-app auto-updater supporting GitHub Releases and custom JSON update manifests."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from oblique import __version__
from oblique.core.paths import get_downloads_dir
from oblique.theme.tokens import ASSETS_DIR


def get_default_update_feed() -> str:
    env_url = os.environ.get("OBLIQUE_UPDATE_URL", "").strip()
    if env_url:
        return env_url
    cfg = ASSETS_DIR / "update_config.json"
    if cfg.exists():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            url = str(data.get("update_feed_url") or "").strip()
            if url:
                return url
        except Exception:
            pass
    return ""


DEFAULT_UPDATE_FEED = get_default_update_feed()


@dataclass
class UpdateInfo:
    available: bool
    current_version: str
    latest_version: str
    notes: str
    download_url: str
    sha256: str = ""
    filename: str = ""


def parse_version(ver: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", ver or "")]
    return tuple(nums) if nums else (0,)


def is_newer_version(latest: str, current: str = __version__) -> bool:
    a = parse_version(latest)
    b = parse_version(current)
    max_len = max(len(a), len(b))
    a_pad = a + (0,) * (max_len - len(a))
    b_pad = b + (0,) * (max_len - len(b))
    return a_pad > b_pad


def check_for_updates(feed_url: str) -> UpdateInfo:
    url = (feed_url or DEFAULT_UPDATE_FEED).strip()
    if not url:
        raise ValueError("Set an update feed URL first (e.g. your GitHub Releases API or latest.json URL).")

    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"ObliqueDocs/{__version__}",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.URLError as exc:
        raise ValueError("Could not reach the update server. Check your internet connection or update URL.") from exc
    except Exception as exc:
        raise ValueError("Update server returned an unreadable response.") from exc

    if isinstance(payload, dict) and "tag_name" in payload and "assets" in payload:
        latest_ver = str(payload.get("tag_name") or "").lstrip("vV").strip()
        notes = str(payload.get("body") or "").strip()
        download_url = ""
        filename = ""
        assets = payload.get("assets") or []
        preferred_exts = (".exe", ".msix") if sys.platform == "win32" else (".deb", ".appimage")
        for ext in preferred_exts:
            for asset in assets:
                name = str(asset.get("name") or "")
                if name.lower().endswith(ext):
                    download_url = str(asset.get("browser_download_url") or "")
                    filename = name
                    break
            if download_url:
                break
        sha256 = ""
    elif isinstance(payload, dict):
        latest_ver = str(payload.get("version") or "").lstrip("vV").strip()
        notes = str(payload.get("notes") or "").strip()
        download_url = str(payload.get("installer_url") or payload.get("download_url") or "").strip()
        sha256 = str(payload.get("sha256") or "").strip().lower()
        filename = Path(download_url.split("?")[0]).name if download_url else ""
    else:
        raise ValueError("Invalid update manifest format.")

    if not latest_ver:
        raise ValueError("Update manifest is missing a version number.")

    return UpdateInfo(
        available=is_newer_version(latest_ver, __version__) and bool(download_url),
        current_version=__version__,
        latest_version=latest_ver,
        notes=notes[:600],
        download_url=download_url,
        sha256=sha256,
        filename=filename or f"ObliqueDocs-Setup-{latest_ver}.exe",
    )


def download_update(
    download_url: str,
    expected_sha256: str = "",
    filename: str = "",
    on_progress: Callable[[int, str], None] | None = None,
) -> Path:
    if not download_url:
        raise ValueError("No installer download URL provided.")

    updates_dir = get_downloads_dir() / "Updates"
    updates_dir.mkdir(parents=True, exist_ok=True)
    out_name = filename or Path(download_url.split("?")[0]).name or "ObliqueDocs-Update.exe"
    dest = updates_dir / out_name

    req = urllib.request.Request(download_url, headers={"User-Agent": f"ObliqueDocs/{__version__}"})
    hasher = hashlib.sha256()

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            with dest.open("wb") as fh:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    fh.write(chunk)
                    hasher.update(chunk)
                    downloaded += len(chunk)
                    if on_progress and total > 0:
                        pct = min(98, int((downloaded / total) * 98))
                        on_progress(pct, f"Downloading update ({pct}%)...")
    except Exception as exc:
        if dest.exists():
            try:
                dest.unlink()
            except Exception:
                pass
        raise ValueError("Download failed. Please check your connection and try again.") from exc

    if expected_sha256:
        actual = hasher.hexdigest().lower()
        if actual != expected_sha256.lower():
            try:
                dest.unlink()
            except Exception:
                pass
            raise ValueError("Downloaded update failed integrity verification (checksum mismatch).")

    if on_progress:
        on_progress(100, "Update ready to install")
    return dest


def launch_update_installer(installer_path: Path) -> None:
    if not installer_path.exists():
        raise ValueError("Downloaded update installer could not be found.")
    if sys.platform == "win32" and installer_path.suffix.lower() == ".exe":
        subprocess.Popen(
            [
                str(installer_path),
                "/SILENT",
                "/CLOSEAPPLICATIONS",
                "/RESTARTAPPLICATIONS",
            ],
            close_fds=True,
        )
    elif sys.platform == "win32":
        os.startfile(str(installer_path))
    else:
        subprocess.Popen(["xdg-open", str(installer_path)], close_fds=True)
