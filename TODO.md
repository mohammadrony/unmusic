# UnMusic Roadmap

## Shipped (v1.1.x)
- [x] Lightweight real-time local AI vocal isolation (~60 MB ONNX Runtime + MDX-Net, pure NumPy DSP)
- [x] Automatic GPU acceleration on Windows (DirectML) and macOS (CoreML), plus optional one-click NVIDIA GPU unlock on Linux
- [x] Linux GTK4 + Libadwaita app + PipeWire virtual sink (`apps/desktop-linux/`)
- [x] Windows & macOS Qt6 (PySide6) app + WASAPI/CoreAudio (`apps/desktop-cross/`)
- [x] Automated releases: GitHub Releases, Snap Store, Ubuntu PPA, Fedora/RHEL Copr, macOS Homebrew Tap, Windows PowerShell CLI, GitHub Pages site
- [x] Microsoft Store submission (`9NQ013C4TK05`)

## v2.0 - Smart Cloud GPU & Extensions
- [ ] On-device silence & speech pre-gate (bypass AI engine during podcasts, calls, or silence)
- [ ] Optional pay-as-you-go Cloud GPU for older CPU-only PCs
- [ ] Standalone browser extension
