#!/usr/bin/env bash
# Cleanly uninstall UnMusic (apt + snap), stop lingering processes,
# restore PipeWire default speaker, and wipe local runtime/models.
#
# Usage:
#   ./scripts/clean-unmusic.sh                # Full wipe (packages + venv + cached AI models)
#   ./scripts/clean-unmusic.sh --keep-models  # Keep ~/.cache/torch model checkpoints
set -euo pipefail

KEEP_MODELS=0
for arg in "$@"; do
  case "$arg" in
    --keep-models) KEEP_MODELS=1 ;;
    -h|--help)
      echo "Usage: $0 [--keep-models]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"

echo "==> Stopping any running UnMusic processes..."
pkill -f "unmusic_app\.py" 2>/dev/null || true
pkill -f "unmusic_engine\.py" 2>/dev/null || true
pkill -f "tray_helper\.py" 2>/dev/null || true
pkill -f "pw-cat.*unmusic_sink" 2>/dev/null || true
sleep 0.3

echo "==> Restoring hardware audio output & removing UnMusic PipeWire sink..."
if command -v wpctl >/dev/null 2>&1; then
  # Find first real hardware sink (not UnMusic) and set it as default
  HW_ID="$(
    wpctl status 2>/dev/null | python3 -c '
import re, sys
in_sinks = False
for line in sys.stdin:
    if "Sinks:" in line:
        in_sinks = True
        continue
    if in_sinks:
        if any(k in line for k in ("Sources:", "Filters:", "Streams:", "Video")):
            break
        if "UnMusic" in line:
            continue
        m = re.search(r"(\d+)\.\s+", line)
        if m:
            print(m.group(1))
            break
' || true
  )"
  if [[ -n "$HW_ID" ]]; then
    wpctl set-default "$HW_ID" 2>/dev/null || true
    echo "    Default sink restored to ID $HW_ID"
  fi

  if command -v pw-cli >/dev/null 2>&1; then
    while IFS= read -r sid; do
      [[ -n "$sid" ]] && pw-cli destroy "$sid" >/dev/null 2>&1 || true
    done < <(wpctl status 2>/dev/null | sed -n 's/.* \([0-9]\+\)\. UnMusic (AI).*/\1/p' || true)
  fi
fi

echo "==> Removing GNOME Alt+U custom keybinding (if present)..."
if command -v gsettings >/dev/null 2>&1; then
  SCHEMA="org.gnome.settings-daemon.plugins.media-keys"
  ENTRY="/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/unmusic/"
  CURRENT="$(gsettings get "$SCHEMA" custom-keybindings 2>/dev/null || true)"
  if [[ "$CURRENT" == *"$ENTRY"* ]]; then
    UPDATED="$(python3 -c '
import re, sys
s, entry = sys.argv[1], sys.argv[2]
items = [p for p in re.findall(r"\x27([^\x27]+)\x27", s) if p != entry]
print("[" + ", ".join(f"\x27{p}\x27" for p in items) + "]" if items else "@as []")
' "$CURRENT" "$ENTRY")"
    gsettings set "$SCHEMA" custom-keybindings "$UPDATED" 2>/dev/null || true
  fi
fi

echo "==> Uninstalling Snap package (if installed)..."
if command -v snap >/dev/null 2>&1 && snap list unmusic >/dev/null 2>&1; then
  sudo snap remove --purge unmusic
fi

echo "==> Uninstalling Debian/APT package (if installed)..."
if dpkg-query -W -f='${Status}\n' unmusic 2>/dev/null | grep -q "install ok installed"; then
  sudo apt-get purge -y unmusic
  sudo apt-get autoremove -y >/dev/null 2>&1 || true
fi

echo "==> Removing local UnMusic data, cache, and autostart files..."
rm -rf \
  "$HOME/.local/share/unmusic" \
  "$HOME/.config/unmusic" \
  "$HOME/.cache/unmusic" \
  "$HOME/.cache/unmusic.pid" \
  "$HOME/.config/autostart/unmusic.desktop" \
  "$HOME/snap/unmusic"

if [[ "$KEEP_MODELS" -eq 0 ]]; then
  echo "==> Removing cached PyTorch / Demucs AI models (~/.cache/torch)..."
  rm -rf "$HOME/.cache/torch"
else
  echo "==> Keeping ~/.cache/torch (--keep-models)"
fi

echo "==> UnMusic cleanup complete."
