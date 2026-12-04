# UnMusic Roadmap

## Shipped (v1.0.x)
- [x] Real-time local AI vocal isolation (Hybrid Demucs: GPU CUDA/MPS + CPU `bfloat16`)
- [x] Linux GTK4 + Libadwaita app + PipeWire virtual sink (`apps/desktop-linux/`)
- [x] Windows & macOS Qt6 (PySide6) app + WASAPI/CoreAudio (`apps/desktop-cross/`)
- [x] Automated releases: GitHub Releases, Snap Store, Ubuntu PPA, Fedora/RHEL Copr, macOS Homebrew Tap, Windows PowerShell CLI, GitHub Pages site
- [x] Microsoft Store submission (`9NQ013C4TK05`)

## v1.1 - Optional Strict Vocal AI Model
- [ ] Optional stricter vocal-only AI model (MDX-Net / Mel-Band RoFormer) for GPU PCs to reject flutes, violins, and whistles at the neural level

## v2.0 - Smart Cloud GPU & Extensions
- [ ] On-device silence & speech pre-gate (bypass GPU completely during podcasts, calls, or silence)
- [ ] Optional pay-as-you-go Cloud GPU for older CPU-only PCs
- [ ] Standalone browser extension
