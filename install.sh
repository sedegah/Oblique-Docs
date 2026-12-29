#!/usr/bin/env bash
set -euo pipefail

VERSION="0.1.1"
RELEASE_BASE="https://github.com/sedegah/Oblique-Docs/releases/download/v${VERSION}"
DEB_URL="${RELEASE_BASE}/ObliqueDocs-${VERSION}-amd64.deb"
DEB_SHA256="a4ebfc9d154b3f0721064a856f3d44e9be1acc5fd92370f8db6f9ba2db2799ca"
APPIMAGE_URL="${RELEASE_BASE}/ObliqueDocs-${VERSION}-x86_64.AppImage"
APPIMAGE_SHA256="728c5094489be66142be1d93885a44427583e358469ee782cf778863667bd49d"
ICON_URL="https://raw.githubusercontent.com/sedegah/Oblique-Docs/main/oblique/assets/logo.png"

ARCH="$(uname -m)"
if [ "$ARCH" != "x86_64" ] && [ "$ARCH" != "amd64" ]; then
  echo "Oblique Docs currently supports 64-bit x86_64 Linux (detected: $ARCH)."
  exit 1
fi

verify_sha256() {
  local file="$1"
  local expected="$2"
  if command -v sha256sum >/dev/null 2>&1; then
    local actual
    actual="$(sha256sum "$file" | awk '{print tolower($1)}')"
    if [ "$actual" != "$expected" ]; then
      echo "Checksum mismatch for $file (expected $expected, got $actual)."
      exit 1
    fi
  fi
}

if command -v apt-get >/dev/null 2>&1 && command -v dpkg >/dev/null 2>&1; then
  TMP_DIR="$(mktemp -d)"
  trap 'rm -rf "$TMP_DIR"' EXIT
  DEB_FILE="${TMP_DIR}/ObliqueDocs-${VERSION}-amd64.deb"
  echo "Downloading Oblique Docs v${VERSION} (.deb)..."
  curl -fsSL -o "$DEB_FILE" "$DEB_URL"
  verify_sha256 "$DEB_FILE" "$DEB_SHA256"
  echo "Installing Oblique Docs via apt..."
  sudo apt-get update -qq
  sudo apt-get install -y "$DEB_FILE"
  echo "Installed! Launch 'Oblique Docs' from your Applications menu or run: oblique-docs"
else
  BIN_DIR="${HOME}/.local/bin"
  APP_DIR="${HOME}/.local/share/applications"
  ICON_DIR="${HOME}/.local/share/icons/hicolor/256x256/apps"
  mkdir -p "$BIN_DIR" "$APP_DIR" "$ICON_DIR"
  TARGET="${BIN_DIR}/oblique-docs"
  echo "Downloading Oblique Docs v${VERSION} (AppImage)..."
  curl -fsSL -o "$TARGET" "$APPIMAGE_URL"
  verify_sha256 "$TARGET" "$APPIMAGE_SHA256"
  chmod +x "$TARGET"
  curl -fsSL -o "${ICON_DIR}/oblique-docs.png" "$ICON_URL" || true
  cat > "${APP_DIR}/oblique-docs.desktop" << EOF
[Desktop Entry]
Type=Application
Name=Oblique Docs
GenericName=PDF and Office Document Suite
Comment=Fast, private offline PDF and Office tools that stay on your computer
Exec=${TARGET} %F
Icon=oblique-docs
Terminal=false
Categories=Office;
MimeType=application/pdf;
StartupWMClass=ObliqueDocs
EOF
  echo "Installed to ${TARGET}!"
  echo "Launch 'Oblique Docs' from your Applications menu or run: ${TARGET}"
fi
