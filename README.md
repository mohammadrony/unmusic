<div align="center">
  <img src="apps/desktop-linux/icons/unmusic.png" alt="UnMusic Logo" width="84" />
  <h1>UnMusic</h1>
  <p><strong>Pure human voice, free from instruments.</strong></p>
  <p>Free, open-source, real-time AI vocal isolation. 100% local on GPU or CPU.</p>
  <p>
    <img src="https://img.shields.io/badge/version-1.0.0-0d6b50?style=flat-square" alt="Version 1.0.0" />
    <img src="https://img.shields.io/badge/license-MIT-1f2937?style=flat-square" alt="MIT License" />
    <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-1f2937?style=flat-square" alt="Platforms" />
    <img src="https://img.shields.io/badge/privacy-100%25%20local-0d6b50?style=flat-square" alt="100% Local" />
  </p>
  <p>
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

**Fedora / RHEL / Rocky / AlmaLinux (Copr)**
```bash
sudo dnf copr enable mohammadrony/unmusic
sudo dnf install unmusic
```
Or download the `.rpm` from [GitHub Releases](https://github.com/mohammadrony/unmusic/releases/latest) and run `sudo dnf install ./unmusic-*.noarch.rpm`.

---

<a id="macos"></a>
### macOS (Apple Silicon)

**Homebrew (CLI — installs UnMusic + BlackHole 2ch)**
```bash
brew install mohammadrony/tap/unmusic
```

**Manual Installer**
1. Download and open `UnMusic-*-macOS-arm64.dmg` from [GitHub Releases](https://github.com/mohammadrony/unmusic/releases/latest) and drag **UnMusic** into **Applications**.
2. Install the free [BlackHole 2ch](https://existential.audio/blackhole/) virtual audio driver (or run `brew install blackhole-2ch`).

**First-Time Setup**
1. Open **System Settings → Sound → Output** and select **BlackHole 2ch**.
2. Open **UnMusic** (if macOS blocks it on first launch, run `xattr -cr /Applications/UnMusic.app` or allow it in **System Settings → Privacy & Security → Open Anyway**), wait for first-time setup to finish, and toggle **ON**. When finished, switch Sound Output back to your speakers or headphones.

---

<a id="windows"></a>
### Windows (64-bit)

**PowerShell (CLI — installs UnMusic + VB-Cable)**
```powershell
irm https://raw.githubusercontent.com/mohammadrony/unmusic/main/scripts/install.ps1 | iex
```

**Manual Installer**
1. Download and run `UnMusic-*-Setup.exe` from [GitHub Releases](https://github.com/mohammadrony/unmusic/releases/latest).
2. Download the free [VB-Cable](https://vb-audio.com/Cable/) driver (`VBCABLE_Driver_Pack46.zip`), **extract the full zip**, right-click **`VBCABLE_Setup_x64.exe`** → **Run as administrator** → **Install Driver**, then reboot Windows.

**First-Time Setup**
1. Open **Settings → System → Sound** and set **Output device** to **`CABLE Input (VB-Audio Virtual Cable)`**.
2. Open **UnMusic**, wait for first-time setup to finish, and toggle **ON**. When finished, toggle **OFF** and switch Sound Output back to your speakers or headphones.

> Direct `.deb`, `.rpm`, `.dmg`, and `.exe` installers are available in [GitHub Releases](https://github.com/mohammadrony/unmusic/releases/latest).

### From Source
```bash
git clone https://github.com/mohammadrony/unmusic.git && cd unmusic
make deps && make install
```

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
  ├─ Meta Hybrid Demucs (HDEMUCS_HIGH_MUSDB_PLUS, 4-stem separation -> vocals)
  ├─ Tone Filter & Voice Boost (packages/engine-core/audio_dsp.py)
  └─ Runs on CUDA GPU, Apple Silicon MPS, or CPU (bfloat16)
        │
        ▼
Your Speakers / Headphones
```

### AI Model
- **Model:** Meta [Hybrid Demucs](https://github.com/facebookresearch/demucs) (`torchaudio.pipelines.HDEMUCS_HIGH_MUSDB_PLUS`)
- **Size:** ~319 MB (`hdemucs_high_trained.pt`)
- **Direct model file:** [hdemucs_high_trained.pt](https://download.pytorch.org/torchaudio/models/hdemucs_high_trained.pt) ([PyTorch docs](https://pytorch.org/audio/stable/generated/torchaudio.pipelines.HDEMUCS_HIGH_MUSDB_PLUS.html))
- **Cache path (automatic on first run):**
  - Linux / macOS: `~/.cache/torch/hub/checkpoints/hdemucs_high_trained.pt`
  - Windows: `%USERPROFILE%\.cache\torch\hub\checkpoints\hdemucs_high_trained.pt`

---

<a id="known-limitations"></a>
## Known Limitations

- **Faint instrument remnants:** Some instruments (whistles, flutes, strings, lead synths) share frequencies close to the human voice, so 100% removal is not available yet and faint remnants may occasionally remain. Try **Tone Filter** (`Medium` or `Max`) when needed; keep it on `Min` for normal tracks.

---

[Privacy](docs/privacy.md) · [Contributing](CONTRIBUTING.md) · [License (MIT)](LICENSE)
