<div align="center">
  <img src="apps/desktop-linux/icons/unmusic.png" alt="UnMusic Logo" width="84" />
  <h1>UnMusic</h1>
  <p><strong>Pure human voice, free from instruments.</strong></p>
  <p>Free, open-source, real-time AI vocal isolation. 100% local on GPU or CPU.</p>
  <p>
    <img src="https://img.shields.io/github/v/release/mohammadrony/unmusic?label=version&color=0d6b50&style=flat-square" alt="Latest Release" />
    <img src="https://img.shields.io/badge/license-MIT-1f2937?style=flat-square" alt="MIT License" />
    <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-1f2937?style=flat-square" alt="Platforms" />
    <img src="https://img.shields.io/badge/privacy-100%25%20local-0d6b50?style=flat-square" alt="100% Local" />
  </p>
  <p>
    <a href="https://mohammadrony.github.io/unmusic/">Website</a> &nbsp;·&nbsp;
    <a href="#linux">Linux</a> &nbsp;·&nbsp;
    <a href="#macos">macOS</a> &nbsp;·&nbsp;
    <a href="#windows">Windows</a> &nbsp;·&nbsp;
    <a href="#controls">Controls</a> &nbsp;·&nbsp;
    <a href="#architecture">Architecture</a>
  </p>
  <p>
    <img src="docs/screenshots/unmusic-off.png" alt="UnMusic Ready" width="280" />
    <img src="docs/screenshots/unmusic-on.png" alt="UnMusic Active" width="280" />
  </p>
</div>

---

## Install

### From Source
```bash
git clone https://github.com/mohammadrony/unmusic.git && cd unmusic
make deps && make install
```

---

<a id="linux"></a>
### Linux

**Snap**
```bash
sudo snap install unmusic
sudo snap connect unmusic:pipewire
sudo snap connect unmusic:audio-record
```

**Ubuntu (PPA)**
```bash
sudo add-apt-repository ppa:mohammadrony/unmusic
sudo apt update && sudo apt install unmusic
```

**Debian**

Download the `.deb` from [GitHub Releases](https://github.com/mohammadrony/unmusic/releases/latest), then install it with `sudo apt install ./unmusic_*_all.deb`.

**Fedora (Copr)**
```bash
sudo dnf copr enable mohammadrony/unmusic
sudo dnf install unmusic
```
Works on Fedora, RHEL, Rocky, and AlmaLinux. Direct `.rpm` installers are also in [GitHub Releases](https://github.com/mohammadrony/unmusic/releases/latest).

---

<a id="macos"></a>
### macOS (Apple Silicon)

#### Step 1: Install

**Homebrew (Recommended)**
```bash
brew install mohammadrony/tap/unmusic
```
Installs UnMusic + BlackHole 2ch.

**Manual**
1. Install `UnMusic-*-macOS-arm64.dmg` from [GitHub Releases](https://github.com/mohammadrony/unmusic/releases/latest).
2. Install [BlackHole 2ch](https://existential.audio/blackhole/).

#### Step 2: Setup
1. Set **System Settings -> Sound -> Output** to **BlackHole 2ch**.
2. Open **UnMusic** (if blocked, run `xattr -cr /Applications/UnMusic.app` or allow in **Privacy & Security**) and toggle **ON**.

---

<a id="windows"></a>
### Windows (64-bit)

#### Step 1: Install

**PowerShell (Recommended)**

Open **PowerShell as Administrator** and run:
```powershell
irm https://mohammadrony.github.io/unmusic/install.ps1 | iex
```
Installs UnMusic + VB-Cable.

**Microsoft Store**
1. Install [UnMusic from Microsoft Store](https://apps.microsoft.com/detail/9NQ013C4TK05).
2. Install [VB-Cable](https://vb-audio.com/Cable/) (`VBCABLE_Setup_x64.exe` as admin).

**Manual**
1. Run `UnMusic-*-Setup.exe` from [GitHub Releases](https://github.com/mohammadrony/unmusic/releases/latest).
2. Install [VB-Cable](https://vb-audio.com/Cable/) (`VBCABLE_Setup_x64.exe` as admin).

#### Step 2: Setup
1. Restart your PC.
2. Set **Settings -> System -> Sound -> Output** to **CABLE Input (VB-Audio Virtual Cable)**.
3. Open **UnMusic** and toggle **ON**.

> Direct `.deb`, `.rpm`, `.dmg`, and `.exe` installers are available in [GitHub Releases](https://github.com/mohammadrony/unmusic/releases/latest).

---

<a id="uninstall"></a>
## Uninstall

### Linux
```bash
# Snap
sudo snap remove --purge unmusic

# Ubuntu / Debian
sudo apt purge unmusic

# Fedora / RHEL
sudo dnf remove unmusic

# From Source
make uninstall
```

### macOS
```bash
brew uninstall --cask unmusic
```
Or remove **UnMusic** from **Applications**, then set **System Settings -> Sound -> Output** back to your speakers.

### Windows
1. Remove **UnMusic** from **Settings -> Apps -> Installed apps**.
2. Set **Settings -> System -> Sound -> Output** back to your speakers.

---

<a id="controls"></a>
## Controls

| Control | Default | Action |
| :--- | :--- | :--- |
| <kbd>Alt</kbd> + <kbd>U</kbd> / <kbd>Option</kbd> + <kbd>U</kbd> | Global | Toggle ON / OFF while running |
| <kbd>Space</kbd> | In-app | Toggle ON / OFF |
| <kbd>T</kbd> | In-app | Cycle **Tone Filter** (`Min` / `Medium` / `Max`) |
| **Voice Isolation** | `100%` | Instrument removal level |
| **Volume** | `115%` | Voice volume (`0%` = Mute, up to `220%`) |
| **Tone Filter** | `Min` | Extra filter for flutes and whistles |

---

<a id="architecture"></a>
## Architecture

UnMusic routes your system audio through a local virtual audio device, separates the human voice in real time on your GPU or CPU, and plays only the clean voice back to your speakers. Nothing is sent to the cloud.

```text
Apps (YouTube, Browser, Players)
        │
        ▼
Virtual Audio Device (Linux: PipeWire null sink | Windows: VB-Cable | macOS: BlackHole 2ch)
        │
        ▼
Real-Time Local AI Engine (packages/engine-core/unmusic_engine.py)
  ├─ ONNX Runtime + UVR MDX-Net (UVR-MDX-NET-Voc_FT.onnx, ~64 MB)
  ├─ Tone Filter & Volume (packages/engine-core/audio_dsp.py, pure NumPy)
  └─ Runs on CPU, DirectML (Windows), CoreML (macOS), or optional CUDA (Linux)
        │
        ▼
Your Speakers / Headphones
```

### AI Model
- **Model:** UVR MDX-Net Vocal FT (`UVR-MDX-NET-Voc_FT.onnx`) running on [ONNX Runtime](https://onnxruntime.ai/)
- **Size:** ~64 MB model (~100 MB total first-run setup)
- **Direct model file:** [UVR-MDX-NET-Voc_FT.onnx](https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/UVR-MDX-NET-Voc_FT.onnx)
- **Cache path (automatic on first run):**
  - Linux: `~/.local/share/unmusic/models/UVR-MDX-NET-Voc_FT.onnx` (Snap: `~/snap/unmusic/common/unmusic/models/`)
  - macOS: `~/Library/Application Support/UnMusic/models/UVR-MDX-NET-Voc_FT.onnx`
  - Windows: `%LOCALAPPDATA%\UnMusic\models\UVR-MDX-NET-Voc_FT.onnx`

---

<a id="known-limitations"></a>
## Known Limitations

- **Faint instrument remnants:** Some instruments (whistles, flutes, strings, lead synths) share frequencies close to the human voice, so 100% removal is not available yet and faint remnants may occasionally remain. Try **Tone Filter** (`Medium` or `Max`) when needed; keep it on `Min` for normal tracks.

---

[Privacy](docs/privacy.md) · [Contributing](CONTRIBUTING.md) · [License (MIT)](LICENSE)
