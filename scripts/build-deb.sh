#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="1.0.0"
PKG_NAME="unmusic"
STAGE="$(mktemp -d)"
OUT_DIR="$REPO_DIR/dist"
mkdir -p "$OUT_DIR"

trap 'rm -rf "$STAGE"' EXIT

mkdir -p \
  "$STAGE/DEBIAN" \
  "$STAGE/usr/share/unmusic/apps/desktop-linux/icons" \
  "$STAGE/usr/share/unmusic/packages/engine-core" \
  "$STAGE/usr/bin" \
  "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/icons/hicolor/512x512/apps"

cp "$REPO_DIR/apps/desktop-linux/unmusic_app.py" "$STAGE/usr/share/unmusic/apps/desktop-linux/"
cp "$REPO_DIR/apps/desktop-linux/tray_helper.py" "$STAGE/usr/share/unmusic/apps/desktop-linux/"
cp "$REPO_DIR/apps/desktop-linux/icons/"* "$STAGE/usr/share/unmusic/apps/desktop-linux/icons/"
cp "$REPO_DIR/packages/engine-core/unmusic_engine.py" "$STAGE/usr/share/unmusic/packages/engine-core/"
cp "$REPO_DIR/packages/engine-core/bootstrap.py" "$STAGE/usr/share/unmusic/packages/engine-core/"
cp "$REPO_DIR/packages/engine-core/requirements.txt" "$STAGE/usr/share/unmusic/packages/engine-core/"
cp "$REPO_DIR/apps/desktop-linux/icons/unmusic.png" "$STAGE/usr/share/icons/hicolor/512x512/apps/unmusic.png"

cat > "$STAGE/usr/bin/unmusic" <<'EOF'
#!/usr/bin/env bash
exec /usr/bin/python3 /usr/share/unmusic/apps/desktop-linux/unmusic_app.py "$@"
EOF
chmod 0755 "$STAGE/usr/bin/unmusic"

cat > "$STAGE/usr/share/applications/unmusic.desktop" <<'EOF'
[Desktop Entry]
Name=UnMusic
Comment=Pure human voice, free from instruments
Exec=/usr/bin/unmusic
Icon=unmusic
Terminal=false
Type=Application
Categories=AudioVideo;Audio;
StartupWMClass=app.unmusic.desktop
EOF

cat > "$STAGE/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: sound
Priority: optional
Architecture: all
Maintainer: Mohammad Rony <mohammadrony@users.noreply.github.com>
Depends: python3, python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1, gir1.2-ayatanaappindicator3-0.1, pipewire-bin, wireplumber, curl
Description: Pure human voice, free from instruments
 Real-time local AI vocal isolation for Linux (PipeWire).
 Zero-friction first-run setup - removes musical instruments from YouTube,
 Facebook, Spotify, and any app playing through your speakers.
EOF

DEB_PATH="$OUT_DIR/${PKG_NAME}_${VERSION}_all.deb"
dpkg-deb --build --root-owner-group "$STAGE" "$DEB_PATH" >/dev/null
echo "Built self-bootstrapping Debian/Ubuntu package: $DEB_PATH"
