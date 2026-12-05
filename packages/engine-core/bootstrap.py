#!/usr/bin/env python3
"""
UnMusic - Zero-Friction First-Run Bootstrapper & SemVer Minor/Major Updater.
- Automatically locates or installs the local Python AI runtime (CUDA, MPS, or CPU)
  into the OS user data folder (or <repo>/.venv during development).
- Checks PyPI directly for torchaudio minor/major updates (ignores patch bumps).
"""

import glob
import json
import os
import platform
import re
import shutil
import subprocess
import threading
import time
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


_SNAP_CUDA_PATTERNS = (
    "libcuda.so*",
    "libnvidia-ml.so*",
    "libnvidia-ptxjitcompiler.so*",
    "libnvidia-nvvm.so*",
)


def _has_nvidia_gpu():
    if shutil.which("nvidia-smi") is not None:
        return True
    if not IS_WINDOWS and not IS_MACOS:
        return os.path.exists("/dev/nvidia0") or os.path.exists("/dev/nvidiactl")
    return False


def _ensure_snap_cuda_lib_dir():
    """Expose only host NVIDIA CUDA driver libs inside Snap without shadowing core24 libc."""
    if not os.environ.get("SNAP"):
        return None
    host_dirs = (
        "/var/lib/snapd/hostfs/usr/lib/x86_64-linux-gnu",
        "/var/lib/snapd/hostfs/usr/lib/aarch64-linux-gnu",
    )
    src_dir = next((d for d in host_dirs if os.path.exists(os.path.join(d, "libcuda.so.1"))), None)
    if not src_dir:
        return None

    cuda_dir = os.path.join(DATA_DIR, "cuda-lib")
    try:
        os.makedirs(cuda_dir, exist_ok=True)
        for pattern in _SNAP_CUDA_PATTERNS:
            for src in glob.glob(os.path.join(src_dir, pattern)):
                dst = os.path.join(cuda_dir, os.path.basename(src))
                if os.path.islink(dst):
                    if os.readlink(dst) == src:
                        continue
                    os.unlink(dst)
                elif os.path.exists(dst):
                    continue
                os.symlink(src, dst)
    except OSError:
        return None
    return cuda_dir if os.path.exists(os.path.join(cuda_dir, "libcuda.so.1")) else None


def venv_env(base_env=None):
    """Return an environment dict with host/Snap Python path overrides removed."""
    env = dict(os.environ if base_env is None else base_env)
    for key in _PYTHON_ENV_KEYS:
        env.pop(key, None)
    cuda_dir = _ensure_snap_cuda_lib_dir()
    if cuda_dir:
        existing = env.get("LD_LIBRARY_PATH", "")
        parts = [p for p in existing.split(":") if p]
        if cuda_dir not in parts:
            parts.insert(0, cuda_dir)
            env["LD_LIBRARY_PATH"] = ":".join(parts)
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


def _format_cmd_error(stderr_text, returncode):
    lines = [ln.strip() for ln in (stderr_text or "").splitlines() if ln.strip()]
    cause_lines = [ln for ln in lines if ln.startswith(("error:", "cause:"))]
    return "; ".join(cause_lines) if cause_lines else (lines[-1] if lines else f"exit code {returncode}")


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
        raise RuntimeError(_format_cmd_error(res.stderr, res.returncode))
    return res


def _dir_size_bytes(path):
    total = 0
    if not path or not os.path.exists(path):
        return 0
    stack = [path]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        pass
        except OSError:
            pass
    return total


def _run_with_download_progress(
    cmd,
    env,
    watch_dirs,
    expected_bytes,
    progress_cb=None,
    start_frac=0.70,
    end_frac=0.94,
    label="Downloading voice engine...",
):
    kwargs = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.PIPE,
        "text": True,
    }
    if env is not None:
        kwargs["env"] = env
    if IS_WINDOWS and hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    base_bytes = sum(_dir_size_bytes(d) for d in watch_dirs)
    proc = subprocess.Popen(cmd, **kwargs)

    stderr_chunks = []

    def _drain_stderr():
        try:
            if proc.stderr is not None:
                stderr_chunks.append(proc.stderr.read())
        except Exception:
            pass

    t = threading.Thread(target=_drain_stderr, daemon=True)
    t.start()

    last_reported = None
    while proc.poll() is None:
        if progress_cb:
            cur_bytes = sum(_dir_size_bytes(d) for d in watch_dirs)
            delta = max(0, cur_bytes - base_bytes)
            ratio = min(1.0, delta / max(1, expected_bytes))
            frac = start_frac + (end_frac - start_frac) * ratio
            mb = delta // (1024 * 1024)
            msg = f"{label} ({mb} MB)" if mb >= 1 else label
            state = (msg, int(frac * 100))
            if state != last_reported:
                progress_cb(msg, frac)
                last_reported = state
        time.sleep(0.4)

    t.join(timeout=5)
    stderr_text = "".join(stderr_chunks)
    if proc.returncode != 0:
        raise RuntimeError(_format_cmd_error(stderr_text, proc.returncode))
    return proc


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
    if progress_cb:
        progress_cb("Preparing setup...", 0.15)
    uv = _ensure_uv(progress_cb)

    env = venv_env()
    env["UV_HTTP_TIMEOUT"] = "300"
    env.setdefault("UV_CACHE_DIR", os.path.join(DATA_DIR, "uv-cache"))
    snap_common = os.environ.get("SNAP_USER_COMMON")
    if snap_common:
        env["UV_PYTHON_INSTALL_DIR"] = os.path.join(snap_common, "uv", "python")

    if progress_cb:
        progress_cb("Setting up Python runtime...", 0.35)
    if os.path.exists(USER_VENV):
        shutil.rmtree(USER_VENV, ignore_errors=True)
    _run_checked([uv, "venv", "--clear", "--python", "3.14", USER_VENV], env=env)

    py = _venv_python_path(USER_VENV)

    if progress_cb:
        progress_cb("Installing audio libraries...", 0.55)
    extra_deps = ["numpy"]
    if IS_WINDOWS or IS_MACOS:
        extra_deps.append("sounddevice")
    _run_checked([uv, "pip", "install", "--python", py, *extra_deps], env=env)

    watch_dirs = [USER_VENV, env["UV_CACHE_DIR"]]
    if IS_MACOS:
        if progress_cb:
            progress_cb("Downloading voice engine...", 0.70)
        _run_with_download_progress(
            [uv, "pip", "install", "--python", py, "torch", "torchaudio"],
            env=env,
            watch_dirs=watch_dirs,
            expected_bytes=260_000_000,
            progress_cb=progress_cb,
        )
    else:
        has_nvidia = _has_nvidia_gpu()
        index_url = (
            "https://download.pytorch.org/whl/cu128"
            if has_nvidia
            else "https://download.pytorch.org/whl/cpu"
        )
        expected_bytes = 2_600_000_000 if has_nvidia else 260_000_000
        if progress_cb:
            progress_cb("Downloading voice engine...", 0.70)
        _run_with_download_progress(
            [uv, "pip", "install", "--python", py, "torch", "torchaudio", "--index-url", index_url],
            env=env,
            watch_dirs=watch_dirs,
            expected_bytes=expected_bytes,
            progress_cb=progress_cb,
        )

    if progress_cb:
        progress_cb("Verifying voice engine...", 0.95)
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
