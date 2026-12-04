#!/usr/bin/env python3
"""
UnMusic - Zero-Friction First-Run Bootstrapper & SemVer Minor/Major Updater.
- Automatically locates or installs the local Python AI runtime (CUDA, MPS, or CPU)
  into the OS user data folder (or <repo>/.venv during development).
- Checks PyPI directly for torchaudio minor/major updates (ignores patch bumps).
"""

import json
import os
import platform
import re
import shutil
import subprocess
import urllib.request

from version import get_version

IS_WINDOWS = platform.system() == "Windows"
IS_MACOS = platform.system() == "Darwin"
UV_VERSION = "0.13.10"


def get_data_dir():
    if IS_WINDOWS:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "UnMusic")
    if IS_MACOS:
        return os.path.expanduser("~/Library/Application Support/UnMusic")
    snap_common = os.environ.get("SNAP_USER_COMMON")
    if snap_common:
        return os.path.join(snap_common, "unmusic")
    return os.path.expanduser("~/.local/share/unmusic")


DATA_DIR = get_data_dir()
USER_VENV = os.path.join(DATA_DIR, "venv")

_PYTHON_ENV_KEYS = (
    "PYTHONPATH",
    "PYTHONHOME",
    "PYTHONSTARTUP",
    "PYTHONUSERBASE",
    "PYTHONEXECUTABLE",
    "__PYVENV_LAUNCHER__",
)


def venv_env(base_env=None):
    """Return an environment dict with host/Snap Python path overrides removed."""
    env = dict(os.environ if base_env is None else base_env)
    for key in _PYTHON_ENV_KEYS:
        env.pop(key, None)
    return env


def _venv_python_path(venv_dir):
    if IS_WINDOWS:
        return os.path.join(venv_dir, "Scripts", "python.exe")
    return os.path.join(venv_dir, "bin", "python")


def _venv_ready(py_path):
    """Return True only if the venv python exists and core AI deps are importable."""
    if not os.path.exists(py_path):
        return False
    marker = os.path.join(os.path.dirname(os.path.dirname(py_path)), ".unmusic_ready")
    if os.path.exists(marker):
        return True
    try:
        deps = "import numpy, torch, torchaudio"
        if IS_WINDOWS or IS_MACOS:
            deps += ", sounddevice"
        res = subprocess.run(
            [py_path, "-c", deps],
            env=venv_env(),
            timeout=15,
            check=False,
            **_subprocess_kwargs(),
        )
        if res.returncode == 0:
            try:
                with open(marker, "w", encoding="utf-8") as f:
                    f.write("ok\n")
            except OSError:
                pass
            return True
    except Exception:
        pass
    return False


def resolve_venv_python(repo_root=None):
    """Return path to a healthy UnMusic venv python, preferring dev repo .venv if present."""
    candidates = []
    if repo_root:
        candidates.append(_venv_python_path(os.path.join(repo_root, ".venv")))
    candidates.append(_venv_python_path(USER_VENV))
    for path in candidates:
        if _venv_ready(path):
            return path
    return None


def _subprocess_kwargs():
    kwargs = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if IS_WINDOWS and hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    return kwargs


def _run_checked(cmd, env=None):
    kwargs = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.PIPE,
        "text": True,
        "check": False,
    }
    if env is not None:
        kwargs["env"] = env
    if IS_WINDOWS and hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    res = subprocess.run(cmd, **kwargs)
    if res.returncode != 0:
        lines = [ln.strip() for ln in (res.stderr or "").splitlines() if ln.strip()]
        cause_lines = [ln for ln in lines if ln.startswith(("error:", "cause:"))]
        detail = "; ".join(cause_lines) if cause_lines else (lines[-1] if lines else f"exit code {res.returncode}")
        raise RuntimeError(detail)
    return res


def _find_uv():
    found = shutil.which("uv")
    if found:
        return found
    if IS_WINDOWS:
        candidates = [
            os.path.expanduser(r"~\.local\bin\uv.exe"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "uv", "uv.exe"),
            os.path.expanduser(r"~\.cargo\bin\uv.exe"),
        ]
    else:
        snap_dir = os.environ.get("SNAP", "")
        candidates = [
            os.path.join(snap_dir, "bin", "uv") if snap_dir else "",
            os.path.expanduser("~/.local/bin/uv"),
            os.path.expanduser("~/.cargo/bin/uv"),
            "/opt/homebrew/bin/uv",
            "/usr/local/bin/uv",
        ]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


def _ensure_uv(progress_cb=None):
    uv = _find_uv()
    if uv:
        return uv
    if progress_cb:
        progress_cb("Preparing setup...", 0.12)
    if IS_WINDOWS:
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                f"irm https://astral.sh/uv/{UV_VERSION}/install.ps1 | iex",
            ],
            check=True,
            **_subprocess_kwargs(),
        )
    else:
        subprocess.run(
            [
                "sh",
                "-c",
                f"curl --proto '=https' --tlsv1.2 -LsSf https://astral.sh/uv/{UV_VERSION}/install.sh | sh",
            ],
            check=True,
            **_subprocess_kwargs(),
        )
    uv = _find_uv()
    if not uv:
        raise RuntimeError("Could not locate uv after installation.")
    return uv


def bootstrap_runtime(progress_cb=None):
    """Install Python 3.14 + PyTorch (CUDA/MPS/CPU) + torchaudio + audio deps."""
    os.makedirs(DATA_DIR, exist_ok=True)
    marker = os.path.join(USER_VENV, ".unmusic_ready")
    if os.path.exists(marker):
        try:
            os.remove(marker)
        except OSError:
            pass
    uv = _ensure_uv(progress_cb)

    env = venv_env()
    env["UV_HTTP_TIMEOUT"] = "300"
    snap_common = os.environ.get("SNAP_USER_COMMON")
    if snap_common:
        env["UV_PYTHON_INSTALL_DIR"] = os.path.join(snap_common, "uv", "python")

    if progress_cb:
        progress_cb("Setting up UnMusic...", 0.25)
    if os.path.exists(USER_VENV):
        shutil.rmtree(USER_VENV, ignore_errors=True)
    _run_checked([uv, "venv", "--clear", "--python", "3.14", USER_VENV], env=env)

    py = _venv_python_path(USER_VENV)

    if IS_MACOS:
        if progress_cb:
            progress_cb("Downloading voice engine...", 0.50)
        _run_checked([uv, "pip", "install", "--python", py, "torch", "torchaudio"], env=env)
    else:
        has_nvidia = shutil.which("nvidia-smi") is not None
        index_url = (
            "https://download.pytorch.org/whl/cu128"
            if has_nvidia
            else "https://download.pytorch.org/whl/cpu"
        )
        if progress_cb:
            progress_cb("Downloading voice engine...", 0.50)
        _run_checked(
            [uv, "pip", "install", "--python", py, "torch", "torchaudio", "--index-url", index_url],
            env=env,
        )

    if progress_cb:
        progress_cb("Finishing up...", 0.85)
    extra_deps = ["numpy"]
    if IS_WINDOWS or IS_MACOS:
        extra_deps.append("sounddevice")
    _run_checked([uv, "pip", "install", "--python", py, *extra_deps], env=env)

    deps_check = "import numpy, torch, torchaudio" + (", sounddevice" if (IS_WINDOWS or IS_MACOS) else "")
    _run_checked([py, "-c", deps_check], env=env)
    with open(marker, "w", encoding="utf-8") as f:
        f.write("ok\n")

    if progress_cb:
        progress_cb("Ready!", 1.0)
    return py


def _parse_semver(ver_str):
    m = re.match(r"(\d+)\.(\d+)(?:\.(\d+))?", ver_str or "")
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))


def check_minor_major_update(venv_python):
    """
    Compare installed torchaudio against latest PyPI release.
    Returns (has_update, current_ver, latest_ver).
    Only flags Minor or Major bumps (ignores patch bumps like 2.11.0 -> 2.11.1).
    """
    try:
        kwargs = {
            "capture_output": True,
            "text": True,
            "timeout": 5,
            "check": False,
            "env": venv_env(),
        }
        if IS_WINDOWS and hasattr(subprocess, "CREATE_NO_WINDOW"):
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        res = subprocess.run(
            [venv_python, "-c", "import torchaudio; print(torchaudio.__version__)"],
            **kwargs,
        )
        if res.returncode != 0:
            return False, None, None
        cur_str = res.stdout.strip().split("+")[0]
        cur = _parse_semver(cur_str)
        if not cur:
            return False, None, None

        req = urllib.request.Request(
            "https://pypi.org/pypi/torchaudio/json",
            headers={"User-Agent": f"UnMusic/{get_version()}"},
        )
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        latest_str = data.get("info", {}).get("version", "")
        latest = _parse_semver(latest_str)
        if not latest:
            return False, cur_str, None

        if (latest[0], latest[1]) > (cur[0], cur[1]):
            return True, cur_str, latest_str
        return False, cur_str, latest_str
    except Exception:
        return False, None, None
