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
    <a href="#known-limitations">Known Limitations</a>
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
```

**Ubuntu / Debian**
```bash
sudo add-apt-repository ppa:mohammadrony/unmusic
sudo apt update && sudo apt install unmusic
```

**Fedora**
```bash
sudo dnf copr enable mohammadrony/unmusic
sudo dnf install unmusic
```

---

<a id="macos"></a>
### macOS (Apple Silicon)

```bash
brew install --cask unmusic
brew install blackhole-2ch
```

Set system audio output to **BlackHole 2ch**, then open **UnMusic**.

---

<a id="windows"></a>
### Windows

```powershell
winget install mohammadrony.UnMusic
```

Or download `UnMusic-1.0.0-Setup.exe` from [Releases](../../releases). Install [VB-Cable](https://vb-audio.com/Cable/), set audio output to **CABLE Input**, then open **UnMusic**.

> Direct `.deb`, `.rpm`, `.dmg`, and `.exe` installers are available in [Releases](../../releases).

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

<a id="known-limitations"></a>
## Known Limitations

- **Faint instrument remnants:** Some instruments (whistles, flutes, strings, lead synths) share frequencies close to the human voice, so 100% removal is not available yet and faint remnants may occasionally remain. Try **Tone Filter** (`Medium` or `Max`) when needed; keep it on `Min` for normal tracks.

---

[Privacy](docs/privacy.md) · [Contributing](CONTRIBUTING.md) · [License (MIT)](LICENSE)
