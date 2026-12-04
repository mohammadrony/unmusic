# Ubuntu PPA Release

Target: `ppa:mohammadrony/unmusic` (auto-published by CI on `v*` tags).

## Local Build / Upload
```bash
# Build only (checks dist/ppa/)
PPA_GPG_KEY_ID=566023BF21EE01E3AB1C4AC73368238D5A2CA4CD ./scripts/publish-ppa.sh

# Build and upload to Launchpad
PPA_GPG_KEY_ID=566023BF21EE01E3AB1C4AC73368238D5A2CA4CD PUBLISH=1 ./scripts/publish-ppa.sh
```

Overrides (optional): `VERSION=1.0.2`, `BUILD=1`, `SERIES="noble resolute stonking"`.
Requires a clean git worktree and `devscripts debhelper dput gnupg xz-utils`.
