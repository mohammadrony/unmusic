#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="1.0.0"
RELEASE="1"
PKG_NAME="unmusic"
OUT_DIR="$REPO_DIR/dist"
mkdir -p "$OUT_DIR"

if ! command -v rpmbuild >/dev/null 2>&1; then
  echo "rpmbuild not found. Install it first (Fedora: sudo dnf install rpm-build | Ubuntu: sudo apt install rpm)." >&2
  exit 1
fi

TOPDIR="$(mktemp -d)"
trap 'rm -rf "$TOPDIR"' EXIT
mkdir -p "$TOPDIR"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}

cat > "$TOPDIR/SPECS/${PKG_NAME}.spec" <<EOF
Name:           ${PKG_NAME}
Version:        ${VERSION}
Release:        ${RELEASE}
Summary:        Pure human voice, free from instruments
License:        MIT
URL:            https://github.com/mohammadrony/unmusic
BuildArch:      noarch
Requires:       python3, python3-gobject, gtk4, libadwaita, pipewire-utils, wireplumber, curl
Recommends:     libayatana-appindicator-gtk3

%description
Real-time local AI vocal isolation for Linux (PipeWire).
Zero-friction first-run setup that removes musical instruments from YouTube,
Facebook, Spotify, and any app playing through your speakers.

%install
mkdir -p %{buildroot}/usr/share/unmusic/apps/desktop-linux/icons
mkdir -p %{buildroot}/usr/share/unmusic/packages/engine-core
mkdir -p %{buildroot}/usr/bin
mkdir -p %{buildroot}/usr/share/applications
mkdir -p %{buildroot}/usr/share/icons/hicolor/512x512/apps

cp "${REPO_DIR}/apps/desktop-linux/unmusic_app.py" %{buildroot}/usr/share/unmusic/apps/desktop-linux/
cp "${REPO_DIR}/apps/desktop-linux/tray_helper.py" %{buildroot}/usr/share/unmusic/apps/desktop-linux/
cp "${REPO_DIR}/apps/desktop-linux/icons/"* %{buildroot}/usr/share/unmusic/apps/desktop-linux/icons/
cp "${REPO_DIR}/packages/engine-core/unmusic_engine.py" %{buildroot}/usr/share/unmusic/packages/engine-core/
cp "${REPO_DIR}/packages/engine-core/bootstrap.py" %{buildroot}/usr/share/unmusic/packages/engine-core/
cp "${REPO_DIR}/packages/engine-core/requirements.txt" %{buildroot}/usr/share/unmusic/packages/engine-core/
cp "${REPO_DIR}/apps/desktop-linux/icons/unmusic.png" %{buildroot}/usr/share/icons/hicolor/512x512/apps/unmusic.png

cat > %{buildroot}/usr/bin/unmusic <<'BIN'
#!/usr/bin/env bash
exec /usr/bin/python3 /usr/share/unmusic/apps/desktop-linux/unmusic_app.py "\$@"
BIN
chmod 0755 %{buildroot}/usr/bin/unmusic

cat > %{buildroot}/usr/share/applications/unmusic.desktop <<'DESK'
[Desktop Entry]
Name=UnMusic
Comment=Pure human voice, free from instruments
Exec=/usr/bin/unmusic
Icon=unmusic
Terminal=false
Type=Application
Categories=AudioVideo;Audio;
StartupWMClass=app.unmusic.desktop
DESK

%files
/usr/bin/unmusic
/usr/share/unmusic
/usr/share/applications/unmusic.desktop
/usr/share/icons/hicolor/512x512/apps/unmusic.png
EOF

rpmbuild --define "_topdir $TOPDIR" -bb "$TOPDIR/SPECS/${PKG_NAME}.spec" >/dev/null
RPM_FILE="$(find "$TOPDIR/RPMS" -name '*.rpm' | head -n1)"
cp "$RPM_FILE" "$OUT_DIR/"
echo "Built self-bootstrapping RPM package: $OUT_DIR/$(basename "$RPM_FILE")"
