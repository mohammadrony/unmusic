# UnMusic - Release Roadmap

## Current Release Status (November 29, 2026)
- **GitHub v1.0.0:** Published with Linux, Windows, and macOS installers.
- **Ubuntu App Center (Snap):** The stable-channel publish job completed successfully.
- **Launchpad PPA:** Created, but it contains no packages yet. Local packaging work is uncommitted; see [docs/ppa-release.md](docs/ppa-release.md) for blockers and next steps.
- **WinGet:** The v1.0.0 publish job failed; investigate before marking this channel complete.

## v1.0.0 - Cross-Platform Desktop & Open-Source Release (Linux, Windows, macOS)
- [x] Real-time local AI vocal isolation (Hybrid Demucs: GPU CUDA/MPS 7.8s + CPU `bfloat16` 3.5s)
- [x] Linux native GTK4 + Libadwaita app + PipeWire virtual speaker (`apps/desktop-linux/`)
- [x] Windows & macOS native Qt6 (PySide6) app + WASAPI/CoreAudio (`sounddevice`) backend (`apps/desktop-cross/`)
- [x] Custom vector Logo B (slashed eighth-note) for Linux, Windows, and macOS tray icons
- [x] Cross-platform first-run auto-bootstrapper (`packages/engine-core/bootstrap.py`)
- [x] SemVer minor/major update check directly against PyPI `torchaudio`
- [x] Build scripts for Linux (`.deb`, `.rpm`), Windows (`Setup.exe`), and macOS (`.dmg`)
- [x] GitHub Actions CI (`.github/workflows/release.yml`) to auto-build and publish all 4 installers with install notes on any `v*` tag
- [x] Push the `v1.0.0` tag and publish the GitHub release with `.deb`, `.rpm`, `.exe`, and `.dmg` assets
- [x] Publish to **Ubuntu App Center** (stable-channel Snap publish job succeeded)
- [ ] Commit and verify the Launchpad source-package changes; install build/upload tools, configure a confirmed signing key, verify enabled Ubuntu series, then build and publish to **Launchpad PPA** (`ppa:mohammadrony/unmusic`)
- [ ] Publish to **WinGet**, **Homebrew Cask**, and **Fedora COPR** (their package listings are not available yet)
- [ ] Deploy promotional website (`apps/web/index.html`) to Cloudflare Pages

## v1.1 - Optional Strict Vocal AI Model
- [ ] Optional stricter vocal-only AI model (MDX-Net / Mel-Band RoFormer) for GPU PCs to reject flutes, violins, and whistles at the neural level

## v2.0 - Smart Cloud GPU & Standalone Extensions
- [ ] On-device silence & speech pre-gate (bypass GPU completely during podcasts, calls, or silence)
- [ ] Optional pay-as-you-go Cloud GPU for older CPU-only PCs (pay only for active music seconds)
- [ ] Standalone WebExtension (once WebGPU / Cloud GPU removes any need for a companion desktop install)
