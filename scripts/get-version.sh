#!/usr/bin/env bash
# Resolve UnMusic version dynamically from VERSION env, GitHub tag, or latest git tag.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

normalize_ver() {
  local raw="${1:-}"
  raw="${raw#refs/tags/}"
  raw="${raw#v}"
  raw="${raw#V}"
  if [[ "$raw" =~ ^[0-9]+\.[0-9]+(\.[0-9]+)?([-.+][0-9A-Za-z.-]+)?$ ]]; then
    printf '%s\n' "$raw"
    return 0
  fi
  return 1
}

if normalize_ver "${VERSION:-}"; then
  exit 0
fi

if normalize_ver "${GITHUB_REF_NAME:-}"; then
  exit 0
fi

if tag="$(git -C "$REPO_DIR" describe --tags --abbrev=0 2>/dev/null || true)"; then
  if normalize_ver "$tag"; then
    exit 0
  fi
fi

echo "0.0.0"
