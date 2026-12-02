#!/usr/bin/env python3
"""Dynamic UnMusic version resolver (env -> stamped VERSION file -> git tag -> dev)."""

import os
import re
import subprocess

_ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))
_VERSION_FILE = os.path.join(_ENGINE_DIR, "VERSION")
_CACHED_VERSION = None


def _normalize(raw):
    if not raw:
        return None
    cleaned = raw.strip().lstrip("vV")
    if re.match(r"^\d+\.\d+(?:\.\d+)?(?:[-.+][0-9A-Za-z.-]+)?$", cleaned):
        return cleaned
    return None


def get_version():
    global _CACHED_VERSION
    if _CACHED_VERSION is not None:
        return _CACHED_VERSION

    for env_key in ("UNMUSIC_VERSION", "VERSION", "GITHUB_REF_NAME"):
        ver = _normalize(os.environ.get(env_key, ""))
        if ver:
            _CACHED_VERSION = ver
            return ver

    if os.path.isfile(_VERSION_FILE):
        try:
            with open(_VERSION_FILE, "r", encoding="utf-8") as f:
                ver = _normalize(f.read())
                if ver:
                    _CACHED_VERSION = ver
                    return ver
        except OSError:
            pass

    try:
        res = subprocess.run(
            ["git", "describe", "--tags", "--abbrev=0"],
            cwd=_ENGINE_DIR,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if res.returncode == 0:
            ver = _normalize(res.stdout)
            if ver:
                _CACHED_VERSION = ver
                return ver
    except Exception:
        pass

    _CACHED_VERSION = "0.0.0-dev"
    return _CACHED_VERSION


__version__ = get_version()
