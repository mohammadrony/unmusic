# UnMusic Maintainer Release Guide

This guide covers how to publish a new version of UnMusic across all stores and package managers.

## 1. Standard Release Flow (One Command)

When your changes are committed and pushed to `main`, create and push a version tag:

```bash
git tag v1.0.2
git push origin v1.0.2
```

Pushing a `v*` tag automatically runs `.github/workflows/release.yml` and triggers:

| Channel | Trigger | What Happens |
| :--- | :--- | :--- |
| GitHub Releases | `v*` tag | Builds `.deb`, `.rpm`, `.exe`, `.msix`, `.dmg`, and publishes the release |
| Ubuntu App Center (Snap) | `v*` tag | Builds and releases to `stable` |
| Ubuntu PPA (`ppa:mohammadrony/unmusic`) | `v*` tag | Signs and uploads source packages to Launchpad |
| macOS Homebrew Tap (`mohammadrony/homebrew-tap`) | `v*` tag | Updates `Casks/unmusic.rb` version and SHA-256 |
| Windows PowerShell CLI (`install.ps1`) | Automatic | Always fetches `/releases/latest` from GitHub |
| Windows WinGet (`mohammadrony.UnMusic`) | `v*` tag | Opens an update PR in `microsoft/winget-pkgs` |
| Fedora / RHEL / Rocky / Alma (Copr) | `git push` to `main` | GitHub webhook triggers Copr build across all 12 chroots |

## 2. Microsoft Store Update (Manual, ~20 Seconds)

Individual Microsoft Partner Center accounts require a business/Entra billing tenant for API uploads, so updating via the web portal is simpler:

1. Open the new release on GitHub (`https://github.com/mohammadrony/unmusic/releases/latest`) and download the `.msix` file.
2. Go to [Microsoft Partner Center](https://partner.microsoft.com/en-us/dashboard/products/9NQ013C4TK05/overview).
3. Click **Start your submission** (or **Update** on the latest submission).
4. Open **Packages**, upload the new `.msix` file, and remove the old one if needed.
5. Click **Submit to the Store**.

*(Note: `publish-msstore` in `.github/workflows/release.yml` automatically skips when `MSSTORE_*` secrets are not set.)*

## 3. One-Time Setup Reference

### GitHub Actions Secrets (`mohammadrony/unmusic`)
- `SNAPCRAFT_STORE_CREDENTIALS`: Ubuntu Snap Store login export
- `WINGET_TOKEN`: GitHub PAT for `microsoft/winget-pkgs` PRs (also reused by `publish-homebrew` if it has `repo` scope)
- `HOMEBREW_TAP_TOKEN` *(optional)*: Fine-grained PAT with `Contents: Read and write` on `mohammadrony/homebrew-tap`
- `PPA_GPG_KEY_ID`: Launchpad GPG fingerprint (`566023BF21EE01E3AB1C4AC73368238D5A2CA4CD`)
- `PPA_GPG_PRIVATE_KEY`: Armored private key (`gpg --armor --export-secret-keys <KEY_ID>`)
- `PPA_GPG_PASSPHRASE` *(optional)*: Only needed if the exported GPG key has a passphrase

### Fedora Copr Webhook
- Project: `https://copr.fedorainfracloud.org/coprs/mohammadrony/unmusic/`
- Package build method: SCM (`git`), spec file `unmusic.spec`, SRPM method `make_srpm` (`.copr/Makefile`)
- GitHub webhook payload URL is configured in **GitHub -> Settings -> Webhooks** for `push` events.

### WinGet First-Time Package Submission
`winget-releaser` updates packages that already exist in `microsoft/winget-pkgs`. To create the very first manifest on a Windows PC:

```powershell
wingetcreate new https://github.com/mohammadrony/unmusic/releases/download/v1.0.1/UnMusic-1.0.1-Setup.exe
```

Once that first PR is merged, future `v*` tags update WinGet automatically.
