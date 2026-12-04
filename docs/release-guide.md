# Release Guide

## Release Everywhere
```bash
git tag v1.0.2
git push origin v1.0.2
```

Auto-updates on `v*` tag:
- GitHub Releases (`.deb`, `.rpm`, `.exe`, `.msix`, `.dmg`)
- Ubuntu Snap Store
- Ubuntu PPA (`ppa:mohammadrony/unmusic`)
- macOS Homebrew Tap (`mohammadrony/homebrew-tap`)
- Windows PowerShell CLI (`install.ps1` always pulls latest)
- Windows WinGet (`mohammadrony.UnMusic`)

Auto-updates on `git push` to `main`:
- Fedora / RHEL Copr (`mohammadrony/unmusic`)

## Microsoft Store
1. Download `.msix` from [GitHub Releases](https://github.com/mohammadrony/unmusic/releases/latest).
2. Open [Partner Center](https://partner.microsoft.com/en-us/dashboard/products/9NQ013C4TK05/overview) -> **Update** -> **Packages** -> upload `.msix` -> **Submit**.
