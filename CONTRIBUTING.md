# Contributing to UnMusic

Thank you for contributing to UnMusic! This guide covers the project layout, how the app works under the hood, and how to run or package it locally.

---

## Project Layout

```text
unmusic/
├── packages/engine-core/
│   ├── unmusic_engine.py     # Real-time Hybrid Demucs AI engine (PipeWire on Linux, sounddevice on Win/Mac)
│   ├── bootstrap.py          # Cross-platform first-run runtime installer + SemVer updater
│   └── requirements.txt
├── apps/
│   ├── desktop-linux/
│   │   ├── unmusic_app.py    # Native GTK4 + Libadwaita app for Linux
│   │   ├── tray_helper.py    # Separate GTK3 GNOME top-bar tray icon
│   │   └── icons/            # App icon + Linux/Windows/macOS tray SVGs
│   ├── desktop-cross/
│   │   ├── unmusic_desktop.py # Native Qt6 (PySide6) app for Windows & macOS
│   │   └── requirements.txt
│   └── web/
│       └── index.html        # Promotional landing page
├── scripts/
│   ├── build-deb.sh          # Builds universal .deb (x86_64 & ARM64)
│   ├── build-rpm.sh          # Builds universal .rpm (x86_64 & ARM64)
│   ├── build-windows.ps1     # Builds Windows Setup.exe (PyInstaller + Inno Setup)
│   ├── unmusic-windows.iss   # Inno Setup script
│   ├── build-macos.sh        # Builds macOS .dmg (PyInstaller + hdiutil)
│   └── publish-ppa.sh        # Builds signed Launchpad source packages; upload is opt-in
├── debian/                   # Launchpad/Debian package metadata and install rules
├── snap/snapcraft.yaml       # Ubuntu App Center (Snap) manifest
├── .github/workflows/        # Automated multi-OS release CI
└── docs/                     # Privacy policy and release guides
```

---

## How It Works (4 Layers)

1. **Virtual Audio Routing:**
   - **Linux:** `pw-cli` creates a PipeWire virtual sink (`UnMusic (AI)`), captures audio via `pw-cat --record --raw`, and writes clean vocals directly to the hardware sink via `pw-cat --playback --raw` (`node.dont-reconnect=true`).
   - **Windows / macOS:** Uses `sounddevice` (WASAPI / CoreAudio) to read from VB-Cable / BlackHole 2ch and write clean vocals to physical speakers.
2. **Real-Time AI Separation:** Uses Meta's `torchaudio.pipelines.HDEMUCS_HIGH_MUSDB_PLUS` on a rolling window (`7.8s` on GPU CUDA/MPS, `4.0s` `bfloat16` on CPU) with cosine overlap-add crossfading and a 2-hop jitter buffer for click-free output.
3. **Optional Tone Filter & Transparent Limiter:** `suppress_whistles()` runs only when **Tone Filter** is toggled ON; `transparent_limit()` keeps normal speech 100% linear below `0.85`.
4. **Thin Desktop UI:** The UI spawns `unmusic_engine.py` as a background subprocess and sends live commands (`ON`, `OFF`, `MIX:<0..1>`, `GAIN:<0.5..3>`, `TONE:<0|1>`, `QUIT`) over stdin.

---

## Running From Source

```bash
# Linux (Ubuntu 24.04+ / Fedora with PipeWire)
python3 apps/desktop-linux/unmusic_app.py

# Windows / macOS
pip install -r apps/desktop-cross/requirements.txt
python apps/desktop-cross/unmusic_desktop.py
```

On first launch, `bootstrap.py` automatically creates the isolated local AI runtime (`uv` + Python 3.14 + PyTorch + `torchaudio`) inside your OS user data folder (or uses `<repo>/.venv` if already present).

---

## Building Installers Locally

```bash
# Linux .deb (x86_64 & ARM64)
./scripts/build-deb.sh

# Linux .rpm (x86_64 & ARM64)
./scripts/build-rpm.sh

# macOS .dmg (on macOS)
./scripts/build-macos.sh
```

```powershell
# Windows Setup.exe (on Windows)
.\scripts\build-windows.ps1
```

Pushing a version tag (`git tag v1.0.0 && git push origin v1.0.0`) triggers GitHub Actions to build the installers, create or update the GitHub Release, and run the configured store-publishing jobs. Check each job's result; an individual store upload can fail while the installer builds succeed.

Launchpad PPA packaging and upload steps are documented in [docs/ppa-release.md](docs/ppa-release.md). The PPA publisher requires committed sources, a confirmed local signing key, and the maintainer's explicit `PUBLISH=1` opt-in.
