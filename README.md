<div align="center">
  <img src="apps/desktop-linux/icons/unmusic.png" alt="UnMusic Logo" width="84" />
  <h1>UnMusic</h1>
  <p><strong>Pure human voice, free from instruments.</strong></p>
  <p>Free, open-source, real-time AI vocal isolation. 100% local on GPU or CPU.</p>
  <p>
    <img src="https://img.shields.io/badge/version-1.1.1-0d6b50?style=flat-square" alt="Version 1.1.1" />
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

**Homebrew**
```bash
brew install mohammadrony/tap/unmusic
```
Installs UnMusic and BlackHole 2ch automatically.

**Installer**
1. Download `UnMusic-*-macOS-arm64.dmg` from [GitHub Releases](https://github.com/mohammadrony/unmusic/releases/latest) and drag **UnMusic** to **Applications**.
2. Install [BlackHole 2ch](https://existential.audio/blackhole/) (`brew install blackhole-2ch`).

**Setup**
1. Open **System Settings → Sound → Output** and select **BlackHole 2ch**.
2. Open **UnMusic** (if blocked on first launch, run `xattr -cr /Applications/UnMusic.app` or allow it in **Privacy & Security**), wait for setup, and toggle **ON**.

---

<a id="windows"></a>
### Windows (64-bit)

**PowerShell**
```powershell
irm https://mohammadrony.github.io/unmusic/install.ps1 | iex
```
Installs UnMusic and VB-Cable automatically.

**Installer**
1. Download and run `UnMusic-*-Setup.exe` from [GitHub Releases](https://github.com/mohammadrony/unmusic/releases/latest).
2. Download [VB-Cable](https://vb-audio.com/Cable/), extract the zip, run **`VBCABLE_Setup_x64.exe`** as administrator, click **Install Driver**, and reboot.

**Setup**
1. Open **Settings → System → Sound** and set **Output device** to **`CABLE Input (VB-Audio Virtual Cable)`**.
2. Open **UnMusic**, wait for setup, and toggle **ON**.

> Direct `.deb`, `.rpm`, `.dmg`, and `.exe` installers are available in [GitHub Releases](https://github.com/mohammadrony/unmusic/releases/latest).

---

<a id="controls"></a>
## Controls

| Control | Default | Action |
| :--- | :--- | :--- |
| <kbd>Alt</kbd> + <kbd>U</kbd> / <kbd>Option</kbd> + <kbd>U</kbd> | Global | Toggle ON / OFF while running |
| <kbd>Space</kbd> | In-app | Toggle ON / OFF |
| <kbd>T</kbd> | In-app | Cycle **Tone Filter** (`Min` / `Medium` / `Max`) |
| **Voice Isolation** | `100%` | Instrument removal level |
| **Voice Boost** | `115%` | Clean voice volume boost |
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
  ├─ ONNX Runtime + UVR MDX-Net (UVR_MDXNET_1_9703.onnx, ~28 MB)
  ├─ Tone Filter & Voice Boost (packages/engine-core/audio_dsp.py, pure NumPy)
  └─ Runs on CPU, DirectML (Windows), CoreML (macOS), or optional CUDA (Linux)
        │
        ▼
Your Speakers / Headphones
```

### AI Model
- **Model:** UVR MDX-Net (`UVR_MDXNET_1_9703.onnx`) running on [ONNX Runtime](https://onnxruntime.ai/)
- **Size:** ~28 MB model (~60 MB total first-run setup)
- **Direct model file:** [UVR_MDXNET_1_9703.onnx](https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/UVR_MDXNET_1_9703.onnx)
- **Cache path (automatic on first run):**
  - Linux: `~/.local/share/unmusic/models/UVR_MDXNET_1_9703.onnx` (Snap: `~/snap/unmusic/common/unmusic/models/`)
  - macOS: `~/Library/Application Support/UnMusic/models/UVR_MDXNET_1_9703.onnx`
  - Windows: `%LOCALAPPDATA%\UnMusic\models\UVR_MDXNET_1_9703.onnx`

---

<a id="known-limitations"></a>
## Known Limitations

- **Faint instrument remnants:** Some instruments (whistles, flutes, strings, lead synths) share frequencies close to the human voice, so 100% removal is not available yet and faint remnants may occasionally remain. Try **Tone Filter** (`Medium` or `Max`) when needed; keep it on `Min` for normal tracks.

---

[Privacy](docs/privacy.md) · [Contributing](CONTRIBUTING.md) · [License (MIT)](LICENSE)
