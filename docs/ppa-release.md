# UnMusic — Ubuntu PPA Release Guide

> **Target:** Launchpad PPA `ppa:mohammadrony/unmusic`  
> **Package:** Signed Debian source packages; Launchpad builds the binary packages.

---

## 1. Current Deployment Status

**Last checked: November 29, 2026**

- The PPA exists, but Launchpad reports that it contains no packages.
- The GitHub `v1.0.0` release is published with the Linux `.deb` and `.rpm`, Windows installer, and macOS disk image.
- The `v1.0.0` Snap stable-channel publish job succeeded. The WinGet publish job failed and remains a separate release task.
- PPA packaging files, bootstrap changes, and related documentation are currently uncommitted. `scripts/publish-ppa.sh` refuses to package a dirty worktree.
- This machine is missing `debuild` and `dput`, and currently has no local GPG secret key.
- No source package has been built or uploaded. Confirm the desired package version and supported Ubuntu series before publishing.

---

## 2. One-Time Launchpad and Signing Setup

1. Sign in to [the UnMusic PPA](https://launchpad.net/~mohammadrony/+archive/ubuntu/unmusic) and confirm that the PPA is enabled for each intended Ubuntu series. The release script currently defaults to `noble`, `resolute`, and `stonking`.
2. Create or select a GPG key, add its public key to the Launchpad account, and wait until Launchpad confirms it. Keep the private key on this machine only.
3. Install the local source-package and upload tools:

   ```bash
   sudo apt update
   sudo apt install devscripts debhelper dput gnupg xz-utils
   ```

4. Confirm the local key is available:

   ```bash
   gpg --list-secret-keys --keyid-format LONG
   ```

---

## 3. Prepare and Build Source Packages

1. Review the packaging and bootstrap changes. Decide whether this is a packaging-only build of app version `1.0.0` or whether the app version should be bumped first.
2. Commit the intended release sources and confirm the worktree is clean. The script packages a committed Git ref and will stop if there are uncommitted changes.
3. Build signed source packages for all enabled series. Replace the placeholder with the full fingerprint for the confirmed local signing key:

   ```bash
   PPA_GPG_KEY_ID=YOUR_FULL_KEY_FINGERPRINT ./scripts/publish-ppa.sh
   ```

   This is build-only: it does not upload anything. The script defaults to app version `1.0.0`, build revision `1`, and the three series listed above. Review the generated files in `dist/ppa/`.

4. If the defaults do not match the confirmed release version or enabled series, set `VERSION`, `BUILD`, and/or `SERIES` explicitly. For example:

   ```bash
   PPA_GPG_KEY_ID=YOUR_FULL_KEY_FINGERPRINT \
     VERSION=1.0.0 SERIES="noble resolute" \
     ./scripts/publish-ppa.sh
   ```

---

## 4. Upload and Verify on Launchpad

Only upload after reviewing all generated source-package files:

```bash
PPA_GPG_KEY_ID=YOUR_FULL_KEY_FINGERPRINT PUBLISH=1 ./scripts/publish-ppa.sh
```

The script finishes every local source build before starting uploads. Then:

1. Check the PPA page for an accepted upload for each intended Ubuntu series.
2. Monitor each Launchpad build and resolve any build or dependency failures.
3. Wait until the packages are published for the intended series before announcing installation instructions.
4. Test installation on a supported Ubuntu system:

   ```bash
   sudo add-apt-repository ppa:mohammadrony/unmusic
   sudo apt update
   sudo apt install unmusic
   ```

---

## 5. Releasing Updates

Increase `VERSION` for an app release or `BUILD` for a packaging-only rebuild, commit the changes, and repeat the build-only and upload steps. Do not reuse a source version Launchpad has already accepted; it rejects duplicate versions.

The package downloads the AI runtime to the user's data directory on first launch. Audio processing stays local. Initial runtime setup requires internet access to obtain `uv`, Python, and the PyTorch packages.
