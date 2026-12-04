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
- Windows WinGet (`mohammadrony.UnMusic`, after initial PR)

Auto-updates on `git push` to `main`:
- Fedora / RHEL Copr (`mohammadrony/unmusic`)

## Microsoft Store (Manual)
1. Download `.msix` from [GitHub Releases](https://github.com/mohammadrony/unmusic/releases/latest).
2. Open [Partner Center](https://partner.microsoft.com/en-us/dashboard/products/9NQ013C4TK05/overview) -> **Update** -> **Packages** -> upload `.msix` -> **Submit**.

## Secrets & Vars Reference
- Secrets: `SNAPCRAFT_STORE_CREDENTIALS`, `WINGET_TOKEN`, `PPA_GPG_KEY_ID`, `PPA_GPG_PRIVATE_KEY`, `PPA_GPG_PASSPHRASE`
- Optional secrets: `HOMEBREW_TAP_TOKEN`, `MSSTORE_*`
- Variable: `PPA_GPG_HINT=launchpad`
