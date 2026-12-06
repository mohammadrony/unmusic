#!/usr/bin/env python3
"""
UnMusic - Zero-Friction First-Run Bootstrapper & SemVer Minor/Major Updater.
- Automatically locates or installs the local lightweight ONNX Runtime AI engine
  (~60 MB total: onnxruntime + numpy + UVR_MDXNET_1_9703.onnx) into the OS user
  data folder (or <repo>/.venv during development).
- Checks PyPI directly for onnxruntime minor/major updates (ignores patch bumps).
"""

import glob
import hashlib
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

MODEL_FILENAME = "UVR-MDX-NET-Voc_FT.onnx"
MODEL_SHA256 = "534b2070fcc7df514b13ef660dc8cbb328679c2374d04354a5c42bb14ecce111"
MODEL_URLS = (
    "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/UVR-MDX-NET-Voc_FT.onnx",
    "https://huggingface.co/Politrees/UVR_resources/resolve/main/models/MDXNet/UVR-MDX-NET-Voc_FT.onnx",
    "https://huggingface.co/seanghay/uvr_models/resolve/main/UVR-MDX-NET-Voc_FT.onnx",
)
CPU_MODEL_FILENAME = "UVR_MDXNET_1_9703.onnx"
CPU_MODEL_SHA256 = "229ad3bb96a037e89d8ed86732d6d3675856e6a07c3e3f02896eac01ec7ee4be"
CPU_MODEL_URLS = (
    "https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/UVR_MDXNET_1_9703.onnx",
    "https://huggingface.co/Politrees/UVR_resources/resolve/main/models/MDXNet/UVR_MDXNET_1_9703.onnx",
    "https://huggingface.co/seanghay/uvr_models/resolve/main/UVR_MDXNET_1_9703.onnx",
)
READY_MARKER = ".unmusic_onnx_ready"


def get_data_dir():
    if IS_WINDOWS:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "UnMusic")
    if IS_MACOS:
        return os.path.expanduser("~/Library/Application Support/UnMusic")
    snap_common = os.environ.get("SNAP_USER_COMMON") if os.environ.get("SNAP_NAME") == "unmusic" else None
    if snap_common:
        return os.path.join(snap_common, "unmusic")
    return os.path.expanduser("~/.local/share/unmusic")


DATA_DIR = get_data_dir()
USER_VENV = os.path.join(DATA_DIR, "venv")
MODELS_DIR = os.path.join(DATA_DIR, "models")
MODEL_PATH = os.path.join(MODELS_DIR, MODEL_FILENAME)
GPU_MODEL_PATH = MODEL_PATH
CPU_MODEL_PATH = os.path.join(MODELS_DIR, CPU_MODEL_FILENAME)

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


def has_nvidia_hardware():
    """Return True if an NVIDIA GPU is detected on this machine."""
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
    """Return True only if the venv python, ONNX deps, and a voice model are ready."""
    if not os.path.exists(py_path):
        return False
    if not (os.path.exists(MODEL_PATH) or os.path.exists(CPU_MODEL_PATH)):
        return False
    marker = os.path.join(os.path.dirname(os.path.dirname(py_path)), READY_MARKER)
    if os.path.exists(marker):
        return True
    try:
        deps = "import numpy, onnxruntime"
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
        progress_cb("Preparing setup... 15%", 0.15)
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


def _verify_sha256(path, expected):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest() == expected


def ensure_model(kind="gpu", progress_cb=None, start_frac=0.70, end_frac=0.94, cancel_event=None):
    """Download the requested ONNX voice model ('gpu' = Voc_FT 64 MB, 'cpu' = 1_9703 28 MB)."""
    if kind == "cpu":
        model_path, expected_sha, urls = CPU_MODEL_PATH, CPU_MODEL_SHA256, CPU_MODEL_URLS
    else:
        model_path, expected_sha, urls = MODEL_PATH, MODEL_SHA256, MODEL_URLS

    os.makedirs(MODELS_DIR, exist_ok=True)
    if os.path.exists(model_path) and _verify_sha256(model_path, expected_sha):
        if progress_cb:
            progress_cb(f"Downloading AI brain... {int(end_frac * 100)}%", end_frac)
        return model_path

    tmp_path = model_path + ".part"
    last_err = None
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": f"UnMusic/{get_version()}"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                last_pct = None
                hasher = hashlib.sha256()
                with open(tmp_path, "wb") as out:
                    while True:
                        if cancel_event is not None and cancel_event.is_set():
                            raise DownloadCancelled("Model download paused.")
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
                        hasher.update(chunk)
                        downloaded += len(chunk)
                        if progress_cb and total > 0:
                            ratio = min(1.0, downloaded / total)
                            frac = start_frac + (end_frac - start_frac) * ratio
                            pct = int(frac * 100)
                            if pct != last_pct:
                                progress_cb(f"Downloading AI brain... {pct}%", frac)
                                last_pct = pct
                if hasher.hexdigest() != expected_sha:
                    raise RuntimeError("Model download checksum mismatch.")
            os.replace(tmp_path, model_path)
            return model_path
        except DownloadCancelled:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            raise
        except Exception as exc:
            last_err = exc
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
    raise RuntimeError(f"Failed to download voice model: {last_err}")


def _download_model(progress_cb=None, start_frac=0.70, end_frac=0.94):
    default_kind = "gpu" if (IS_WINDOWS or IS_MACOS) else "cpu"
    return ensure_model(kind=default_kind, progress_cb=progress_cb, start_frac=start_frac, end_frac=end_frac)


def bootstrap_runtime(progress_cb=None):
    """Install lightweight Python 3.14 + ONNX Runtime + NumPy + 28 MB voice model."""
    os.makedirs(DATA_DIR, exist_ok=True)
    marker = os.path.join(USER_VENV, READY_MARKER)
    if os.path.exists(marker):
        try:
            os.remove(marker)
        except OSError:
            pass
    if progress_cb:
        progress_cb("Preparing setup... 15%", 0.15)
    uv = _ensure_uv(progress_cb)

    env = venv_env()
    env["UV_HTTP_TIMEOUT"] = "180"
    env.setdefault("UV_CACHE_DIR", os.path.join(DATA_DIR, "uv-cache"))
    snap_common = os.environ.get("SNAP_USER_COMMON") if os.environ.get("SNAP_NAME") == "unmusic" else None
    if snap_common:
        env["UV_PYTHON_INSTALL_DIR"] = os.path.join(snap_common, "uv", "python")

    if progress_cb:
        progress_cb("Setting up runtime... 35%", 0.35)
    if os.path.exists(USER_VENV):
        shutil.rmtree(USER_VENV, ignore_errors=True)
    _run_checked([uv, "venv", "--clear", "--python", "3.14", USER_VENV], env=env)

    py = _venv_python_path(USER_VENV)

    if progress_cb:
        progress_cb("Installing voice engine... 55%", 0.55)
    base_deps = ["numpy"]
    if IS_WINDOWS or IS_MACOS:
        base_deps.append("sounddevice")

    if IS_WINDOWS:
        try:
            _run_checked([uv, "pip", "install", "--python", py, *base_deps, "onnxruntime-directml"], env=env)
        except RuntimeError:
            _run_checked([uv, "pip", "install", "--python", py, *base_deps, "onnxruntime"], env=env)
    else:
        _run_checked([uv, "pip", "install", "--python", py, *base_deps, "onnxruntime"], env=env)

    if progress_cb:
        progress_cb("Downloading AI brain... 70%", 0.70)
    _download_model(progress_cb=progress_cb, start_frac=0.70, end_frac=0.94)

    if progress_cb:
        progress_cb("Verifying voice engine... 95%", 0.95)
    deps_check = "import numpy, onnxruntime" + (", sounddevice" if (IS_WINDOWS or IS_MACOS) else "")
    _run_checked([py, "-c", deps_check], env=env)
    shutil.rmtree(env["UV_CACHE_DIR"], ignore_errors=True)
    with open(marker, "w", encoding="utf-8") as f:
        f.write("ok\n")

    if progress_cb:
        progress_cb("Ready! 100%", 1.0)
    return py


def _dirs_size_bytes(paths):
    total = 0
    seen_inodes = set()
    for path in paths:
        if not path or not os.path.exists(path):
            continue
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
                                st = entry.stat(follow_symlinks=False)
                                key = (st.st_dev, st.st_ino)
                                if st.st_ino and key in seen_inodes:
                                    continue
                                if st.st_ino:
                                    seen_inodes.add(key)
                                total += st.st_size
                        except OSError:
                            pass
            except OSError:
                pass
    return total


class DownloadCancelled(Exception):
    """Raised when the user cancels an in-progress GPU download."""


def _run_with_progress(
    cmd,
    env,
    watch_dirs,
    expected_bytes,
    progress_cb=None,
    start_frac=0.10,
    end_frac=0.92,
    label="Downloading GPU engine...",
    cancel_event=None,
    include_existing=False,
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

    base_bytes = 0 if include_existing else _dirs_size_bytes(watch_dirs)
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

    last_pct = None
    while proc.poll() is None:
        if cancel_event is not None and cancel_event.is_set():
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
            t.join(timeout=2)
            raise DownloadCancelled("GPU download paused.")
        if progress_cb:
            cur_bytes = _dirs_size_bytes(watch_dirs)
            delta = max(0, cur_bytes - base_bytes)
            ratio = min(1.0, delta / max(1, expected_bytes))
            frac = start_frac + (end_frac - start_frac) * ratio
            pct = int(frac * 100)
            if pct != last_pct:
                progress_cb(f"{label} {pct}%", frac)
                last_pct = pct
        time.sleep(0.4)

    t.join(timeout=5)
    stderr_text = "".join(stderr_chunks)
    if proc.returncode != 0:
        raise RuntimeError(_format_cmd_error(stderr_text, proc.returncode))
    return proc


def install_gpu_runtime(venv_python=None, progress_cb=None, cancel_event=None):
    """Upgrade an existing UnMusic venv to onnxruntime-gpu[cuda,cudnn] for fast NVIDIA GPU mode.
    Supports cancel/resume: cancelling keeps uv-cache intact so resuming reuses downloaded wheels.
    """
    py = venv_python or _venv_python_path(USER_VENV)
    if not os.path.exists(py):
        py = bootstrap_runtime(progress_cb=progress_cb)

    uv = _ensure_uv(progress_cb)
    env = venv_env()
    env["UV_HTTP_TIMEOUT"] = "300"
    env.setdefault("UV_CACHE_DIR", os.path.join(DATA_DIR, "uv-cache"))

    if cancel_event is not None and cancel_event.is_set():
        raise DownloadCancelled("GPU download paused.")

    venv_root = os.path.dirname(os.path.dirname(py))
    cache_dir = env["UV_CACHE_DIR"]
    os.makedirs(cache_dir, exist_ok=True)
    if progress_cb:
        progress_cb("Downloading GPU engine... 15%", 0.15)
    try:
        _run_with_progress(
            [uv, "pip", "install", "--python", py, "onnxruntime-gpu[cuda,cudnn]"],
            env=env,
            watch_dirs=[cache_dir],
            expected_bytes=1_400_000_000,
            progress_cb=progress_cb,
            start_frac=0.15,
            end_frac=0.90,
            label="Downloading GPU engine...",
            cancel_event=cancel_event,
            include_existing=True,
        )
    except DownloadCancelled:
        # Keep uv-cache intact for resume; make sure CPU onnxruntime is still usable
        chk = subprocess.run([py, "-c", "import onnxruntime"], env=env, check=False, **_subprocess_kwargs())
        if chk.returncode != 0:
            subprocess.run([uv, "pip", "install", "--python", py, "onnxruntime"], env=env, check=False, **_subprocess_kwargs())
        raise

    if progress_cb:
        progress_cb("Activating GPU engine... 93%", 0.93)
    subprocess.run(
        [uv, "pip", "uninstall", "--python", py, "onnxruntime"],
        env=env,
        check=False,
        **_subprocess_kwargs(),
    )
    _run_checked(
        [uv, "pip", "install", "--python", py, "--reinstall-package", "onnxruntime-gpu", "onnxruntime-gpu[cuda,cudnn]"],
        env=env,
    )

    if progress_cb:
        progress_cb("Verifying GPU engine... 96%", 0.96)
    _run_checked(
        [
            py,
            "-c",
            "import onnxruntime as ort; "
            "(ort.preload_dlls() if hasattr(ort, 'preload_dlls') else None); "
            "assert 'CUDAExecutionProvider' in ort.get_available_providers()",
        ],
        env=env,
    )
    ensure_model(kind="gpu", progress_cb=progress_cb, start_frac=0.96, end_frac=0.99, cancel_event=cancel_event)
    shutil.rmtree(cache_dir, ignore_errors=True)
    if progress_cb:
        progress_cb("GPU ready!", 1.0)
    return py


def _parse_semver(ver_str):
    m = re.match(r"(\d+)\.(\d+)(?:\.(\d+))?", ver_str or "")
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))


def check_minor_major_update(venv_python):
    """
    Compare installed onnxruntime against latest PyPI release.
    Returns (has_update, current_ver, latest_ver).
    Only flags Minor or Major bumps (ignores patch bumps like 1.32.0 -> 1.32.1).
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
            [venv_python, "-c", "import onnxruntime; print(onnxruntime.__version__)"],
            **kwargs,
        )
        if res.returncode != 0:
            return False, None, None
        cur_str = res.stdout.strip().split("+")[0]
        cur = _parse_semver(cur_str)
        if not cur:
            return False, None, None

        req = urllib.request.Request(
            "https://pypi.org/pypi/onnxruntime/json",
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
