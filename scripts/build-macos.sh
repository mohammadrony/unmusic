#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$("$ROOT/scripts/get-version.sh")"
ARCH="$(uname -m)"

cd "$ROOT"
mkdir -p "$ROOT/dist"

# Convert PNG icon to macOS .icns using built-in sips + iconutil
ICONSET="$ROOT/dist/unmusic.iconset"
rm -rf "$ICONSET"
mkdir -p "$ICONSET"
for size in 16 32 64 128 256 512; do
  sips -z $size $size "$ROOT/apps/desktop-linux/icons/unmusic.png" --out "$ICONSET/icon_${size}x${size}.png" >/dev/null
  double=$((size * 2))
  if [ "$double" -le 512 ]; then
    sips -z $double $double "$ROOT/apps/desktop-linux/icons/unmusic.png" --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null
  fi
done
iconutil -c icns "$ICONSET" -o "$ROOT/dist/unmusic.icns"

printf '%s\n' "$VERSION" > "$ROOT/dist/VERSION"

pyinstaller \
  --noconfirm \
  --clean \
  --windowed \
  --name "UnMusic" \
  --icon "$ROOT/dist/unmusic.icns" \
  --osx-bundle-identifier "app.unmusic.desktop" \
  --add-data "$ROOT/packages/engine-core:engine-core" \
  --add-data "$ROOT/dist/VERSION:engine-core" \
  --add-data "$ROOT/apps/desktop-linux/icons:icons" \
  "$ROOT/apps/desktop-cross/unmusic_desktop.py"

# Package into a clean drag-to-Applications .dmg
DMG_STAGING="$ROOT/dist/dmg_staging"
rm -rf "$DMG_STAGING"
mkdir -p "$DMG_STAGING"
cp -R "$ROOT/dist/UnMusic.app" "$DMG_STAGING/"
ln -s /Applications "$DMG_STAGING/Applications"

DMG_OUT="$ROOT/dist/UnMusic-${VERSION}-macOS-${ARCH}.dmg"
rm -f "$DMG_OUT"
hdiutil create -volname "UnMusic" -srcfolder "$DMG_STAGING" -ov -format UDZO "$DMG_OUT"

echo "Built: $DMG_OUT"
