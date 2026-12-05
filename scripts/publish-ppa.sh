#!/usr/bin/env bash
# Build signed Debian source packages for Launchpad. Set PUBLISH=1 to upload.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${VERSION:-$("$REPO_DIR/scripts/get-version.sh")}"
PPA="${PPA:-ppa:mohammadrony/unmusic}"
SERIES="${SERIES:-noble resolute stonking}"
BUILD="${BUILD:-1}"
PUBLISH="${PUBLISH:-0}"
MAINTAINER="Mohammad Rony <mohammadronyku@gmail.com>"
KEY_ID="${PPA_GPG_KEY_ID:?Set PPA_GPG_KEY_ID to the PPA signing key fingerprint}"
SOURCE_REF="${SOURCE_REF:-HEAD}"
OUTPUT_DIR="${OUTPUT_DIR:-$REPO_DIR/dist/ppa}"

if [[ ! "$VERSION" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?(\+ppa[0-9]+)?$ ]]; then
  echo "VERSION must be a numeric release such as 1.0.0 or 1.0.0+ppa1." >&2
  exit 2
fi
if [[ ! "$BUILD" =~ ^[0-9]+$ ]]; then
  echo "BUILD must be a non-negative integer." >&2
  exit 2
fi
if [[ "$PUBLISH" != 0 && "$PUBLISH" != 1 ]]; then
  echo "PUBLISH must be 0 (build only) or 1 (upload after all builds succeed)." >&2
  exit 2
fi

for command in git tar xz debuild dpkg-parsechangelog gpg; do
  command -v "$command" >/dev/null || {
    echo "Missing required command: $command" >&2
    exit 1
  }
done
if [[ "$PUBLISH" == 1 ]]; then
  command -v dput >/dev/null || {
    echo "Missing required command: dput" >&2
    exit 1
  }
fi
if ! git -C "$REPO_DIR" rev-parse --verify "$SOURCE_REF^{commit}" >/dev/null 2>&1; then
  echo "SOURCE_REF does not resolve to a commit: $SOURCE_REF" >&2
  exit 1
fi
if [[ -n "$(git -C "$REPO_DIR" status --porcelain)" ]]; then
  echo "Refusing to package a dirty worktree. Commit the reviewed release sources first." >&2
  git -C "$REPO_DIR" status --short >&2
  exit 1
fi
if ! gpg --list-secret-keys "$KEY_ID" >/dev/null 2>&1; then
  echo "No secret signing key is available for PPA_GPG_KEY_ID." >&2
  exit 1
fi

declare -a supported_series=(noble resolute stonking)
declare -a changes_files=()
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$OUTPUT_DIR"

upstream_dir="$WORK/unmusic-$VERSION"
mkdir -p "$upstream_dir"
git -C "$REPO_DIR" archive "$SOURCE_REF" | tar -x -C "$upstream_dir"
packaging_dir="$WORK/debian"
if [[ ! -d "$upstream_dir/debian" ]]; then
  echo "The selected source must contain the committed debian/ directory." >&2
  exit 1
fi
cp -a "$upstream_dir/debian" "$packaging_dir"
rm -rf "$upstream_dir/debian"

source_date_epoch="$(git -C "$REPO_DIR" show -s --format=%ct "$SOURCE_REF^{commit}")"
orig_tar="$WORK/unmusic_${VERSION}.orig.tar.xz"
tar --sort=name --owner=0 --group=0 --numeric-owner \
  --mtime="@${source_date_epoch}" -cJf "$orig_tar" \
  -C "$WORK" "unmusic-$VERSION"

for series in $SERIES; do
  if [[ ! " ${supported_series[*]} " == *" $series "* ]]; then
    echo "Unsupported Ubuntu series '$series'. Supported: ${supported_series[*]}" >&2
    exit 2
  fi

  package_version="${VERSION}-1~${series}${BUILD}"
  source_dir="$WORK/unmusic-$package_version"
  mkdir -p "$source_dir"
  cp -a "$upstream_dir/." "$source_dir/"
  cp -a "$packaging_dir" "$source_dir/debian"
  chmod 0755 "$source_dir/debian/rules" "$source_dir/debian/bin/unmusic"

  cat > "$source_dir/debian/changelog" <<EOF
unmusic (${package_version}) ${series}; urgency=medium

  * Package UnMusic ${VERSION} for ${series}.

 -- ${MAINTAINER}  $(date -R)
EOF

  if [[ -n "${DEBUILD_SIGNING_PROG:-}" ]]; then
    (cd "$source_dir" && debuild -S -sa -k"$KEY_ID" -p"$DEBUILD_SIGNING_PROG")
  else
    (cd "$source_dir" && debuild -S -sa -k"$KEY_ID")
  fi
  changes_file="$WORK/unmusic_${package_version}_source.changes"
  if [[ ! -f "$changes_file" ]]; then
    echo "Expected source changes file was not created: $changes_file" >&2
    exit 1
  fi
  changes_files+=("$changes_file")
done

find "$WORK" -maxdepth 1 -type f -name 'unmusic_*' -exec cp -t "$OUTPUT_DIR" -- {} +
for index in "${!changes_files[@]}"; do
  changes_files[$index]="$OUTPUT_DIR/$(basename "${changes_files[$index]}")"
done

if [[ "$PUBLISH" == 1 ]]; then
  for changes_file in "${changes_files[@]}"; do
    uploaded=0
    for attempt in 1 2 3; do
      if dput -f "$PPA" "$changes_file"; then
        uploaded=1
        break
      fi
      echo "dput attempt ${attempt} failed for $(basename "$changes_file"); retrying in $((attempt * 10))s..." >&2
      sleep $((attempt * 10))
    done
    if [[ "$uploaded" != 1 ]]; then
      echo "Failed to upload $(basename "$changes_file") after 3 attempts." >&2
      exit 1
    fi
    sleep 5
  done
else
  echo "Built signed source packages; nothing was uploaded. Set PUBLISH=1 to upload."
  printf '  %s\n' "${changes_files[@]}"
fi
