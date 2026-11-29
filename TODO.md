# UnMusic - Release Roadmap

## v1.0.0 - Cross-Platform Desktop & Open-Source Release (Linux, Windows, macOS)
- [x] Real-time local AI vocal isolation (Hybrid Demucs: GPU CUDA/MPS 7.8s + CPU `bfloat16` 3.5s)
- [x] Linux native GTK4 + Libadwaita app + PipeWire virtual speaker (`apps/desktop-linux/`)
- [x] Windows & macOS native Qt6 (PySide6) app + WASAPI/CoreAudio (`sounddevice`) backend (`apps/desktop-cross/`)
- [x] Custom vector Logo B (slashed eighth-note) for Linux, Windows, and macOS tray icons
- [x] Cross-platform first-run auto-bootstrapper (`packages/engine-core/bootstrap.py`)
- [x] SemVer minor/major update check directly against PyPI `torchaudio`
- [x] Build scripts for Linux (`.deb`, `.rpm`), Windows (`Setup.exe`), and macOS (`.dmg`)
- [x] GitHub Actions CI (`.github/workflows/release.yml`) to auto-build and publish all 4 installers with install notes on any `v*` tag
- [ ] Push `v1.0.0` tag to GitHub to trigger automated `.deb`, `.rpm`, `.exe`, and `.dmg` release build
- [ ] Publish to **Ubuntu App Center** (`snapcraft login` as `mohammadrony` -> `snapcraft upload --release=stable`)
- [ ] Publish to **Launchpad PPA** (`ppa:mohammadrony/unmusic`)
- [ ] Submit to **WinGet** (`winget install UnMusic`) and **Homebrew Cask** (`brew install --cask unmusic`)
- [ ] Deploy promotional website (`apps/web/index.html`) to Cloudflare Pages

## v1.1 - Optional Strict Vocal AI Model
- [ ] Optional stricter vocal-only AI model (MDX-Net / Mel-Band RoFormer) for GPU PCs to reject flutes, violins, and whistles at the neural level

## v2.0 - Smart Cloud GPU & Standalone Extensions
- [ ] On-device silence & speech pre-gate (bypass GPU completely during podcasts, calls, or silence)
- [ ] Optional pay-as-you-go Cloud GPU for older CPU-only PCs (pay only for active music seconds)
- [ ] Standalone WebExtension (once WebGPU / Cloud GPU removes any need for a companion desktop install)
