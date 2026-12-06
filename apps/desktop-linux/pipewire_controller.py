"""
UnMusic Linux System Controller:
  - PipeWire hardware/virtual sink routing
  - AI engine subprocess lifecycle
  - Autostart desktop entry & GNOME global Alt+U shortcut (active only while running)
"""

import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(APP_DIR, "..", ".."))
ENGINE_DIR = os.path.join(REPO_ROOT, "packages", "engine-core")
ENGINE_SCRIPT = os.path.join(ENGINE_DIR, "unmusic_engine.py")
ICON_PATH = os.path.join(APP_DIR, "icons", "unmusic.png")

AUTOSTART_DIR = os.path.expanduser("~/.config/autostart")
AUTOSTART_FILE = os.path.join(AUTOSTART_DIR, "unmusic.desktop")
PID_FILE = os.path.expanduser("~/.cache/unmusic.pid")

if ENGINE_DIR not in sys.path:
    sys.path.insert(0, ENGINE_DIR)
import bootstrap  # noqa: E402


def run_cmd(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=False)


def is_autostart_enabled():
    return os.path.exists(AUTOSTART_FILE)


def _app_command(flag):
    if os.environ.get("SNAP"):
        return f"/snap/bin/unmusic {flag}"
    if os.path.exists("/usr/bin/unmusic"):
        return f"/usr/bin/unmusic {flag}"
    return f"/usr/bin/python3 {os.path.join(APP_DIR, 'unmusic_app.py')} {flag}"


def set_autostart(enabled):
    if enabled:
        os.makedirs(AUTOSTART_DIR, exist_ok=True)
        exec_cmd = _app_command("--minimized")
        with open(AUTOSTART_FILE, "w", encoding="utf-8") as f:
            f.write(
                "[Desktop Entry]\n"
                "Name=UnMusic\n"
                "Comment=Pure human voice, free from instruments\n"
                f"Exec={exec_cmd}\n"
                f"Icon={ICON_PATH}\n"
                "Terminal=false\n"
                "Type=Application\n"
                "X-GNOME-Autostart-enabled=true\n"
            )
    elif os.path.exists(AUTOSTART_FILE):
        os.remove(AUTOSTART_FILE)


def write_pid_file():
    try:
        os.makedirs(os.path.dirname(PID_FILE), exist_ok=True)
        with open(PID_FILE, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except Exception:
        pass


def remove_pid_file():
    try:
        if os.path.exists(PID_FILE):
            os.remove(PID_FILE)
    except Exception:
        pass


def send_toggle_signal():
    try:
        with open(PID_FILE, "r", encoding="utf-8") as f:
            pid = int(f.read().strip())
        os.kill(pid, signal.SIGUSR1)
        return True
    except Exception:
        return False


def remove_gnome_global_shortcut():
    """Remove UnMusic's Alt+U shortcut from GNOME on quit so default shortcuts apply."""
    if not shutil.which("gsettings"):
        return
    schema = "org.gnome.settings-daemon.plugins.media-keys"
    entry = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/unmusic/"
    try:
        res = subprocess.run(
            ["gsettings", "get", schema, "custom-keybindings"],
            capture_output=True, text=True, timeout=2, check=False,
        )
        if res.returncode != 0:
            return
        existing = [p for p in re.findall(r"'([^']+)'", res.stdout.strip()) if p != entry]
        arr = "[" + ", ".join(f"'{p}'" for p in existing) + "]" if existing else "@as []"
        subprocess.run(["gsettings", "set", schema, "custom-keybindings", arr], check=False)
    except Exception:
        pass


def ensure_gnome_global_shortcut():
    """Register global Alt+U shortcut in GNOME custom keybindings while UnMusic runs."""
    if not shutil.which("gsettings"):
        return
    schema = "org.gnome.settings-daemon.plugins.media-keys"
    entry = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/unmusic/"
    entry_schema = f"{schema}.custom-keybinding:{entry}"
    try:
        res = subprocess.run(
            ["gsettings", "get", schema, "custom-keybindings"],
            capture_output=True, text=True, timeout=2, check=False,
        )
        if res.returncode != 0:
            return
        existing = re.findall(r"'([^']+)'", res.stdout.strip())
        if entry not in existing:
            existing.append(entry)
            arr = "[" + ", ".join(f"'{p}'" for p in existing) + "]"
            subprocess.run(["gsettings", "set", schema, "custom-keybindings", arr], check=False)

        cmd = _app_command("--toggle")
        subprocess.run(["gsettings", "set", entry_schema, "name", "UnMusic Toggle"], check=False)
        subprocess.run(["gsettings", "set", entry_schema, "command", cmd], check=False)
        subprocess.run(["gsettings", "set", entry_schema, "binding", "<Alt>u"], check=False)
    except Exception:
        pass


def check_pipewire_connection():
    """Return (ok, error_detail) for host PipeWire/WirePlumber accessibility."""
    if os.environ.get("SNAP_NAME") == "unmusic" and shutil.which("snapctl"):
        missing = [
            plug
            for plug in ("pipewire", "audio-record")
            if run_cmd(["snapctl", "is-connected", plug]).returncode != 0
        ]
        if missing:
            cmds = " && ".join(f"sudo snap connect unmusic:{p}" for p in missing)
            return False, f"Snap audio permission needed. Run: {cmds}"

    res = run_cmd(["wpctl", "status"])
    if res.returncode != 0:
        err = (res.stderr or res.stdout or "").strip()
        if os.environ.get("SNAP_NAME") == "unmusic":
            return (
                False,
                "Snap cannot access PipeWire yet. Run: sudo snap connect unmusic:pipewire && sudo snap connect unmusic:audio-record",
            )
        return False, f"Could not connect to PipeWire ({err or 'audio service unavailable'})."
    return True, ""


def get_default_sink():
    res = run_cmd(["wpctl", "inspect", "@DEFAULT_AUDIO_SINK@"])
    if res.returncode != 0:
        return None, None
    id_match = re.search(r"id\s+(\d+),", res.stdout)
    name_match = re.search(r'node\.name\s*=\s*"([^"]+)"', res.stdout)
    return (
        id_match.group(1) if id_match else None,
        name_match.group(1) if name_match else None,
    )


def find_real_hardware_sink():
    sink_id, sink_name = get_default_sink()
    if sink_id and sink_name and sink_name != "unmusic_sink":
        return sink_id, sink_name
    res = run_cmd(["wpctl", "status"])
    if res.returncode != 0:
        return None, None
    in_sinks = False
    for line in res.stdout.splitlines():
        if "Sinks:" in line:
            in_sinks = True
            continue
        if in_sinks:
            if "Sources:" in line or "Filters:" in line or "Streams:" in line:
                break
            if "UnMusic" in line:
                continue
            m = re.search(r"(\d+)\.\s+", line)
            if m:
                sid = m.group(1)
                insp = run_cmd(["wpctl", "inspect", sid])
                nm = re.search(r'node\.name\s*=\s*"([^"]+)"', insp.stdout)
                if nm and nm.group(1) != "unmusic_sink":
                    return sid, nm.group(1)
    return None, None


def find_unmusic_sink_id():
    res = run_cmd(["wpctl", "status"])
    if res.returncode != 0:
        return None
    for line in res.stdout.splitlines():
        if "UnMusic (AI)" in line:
            m = re.search(r"(\d+)\.\s+UnMusic \(AI\)", line)
            if m:
                return m.group(1)
    return None


def destroy_unmusic_sinks():
    for _ in range(10):
        sid = find_unmusic_sink_id()
        if not sid:
            break
        run_cmd(["pw-cli", "destroy", sid])
        time.sleep(0.05)


class UnMusicController:
    def __init__(self, device_pref="auto"):
        self.device_pref = device_pref
        self.venv_python = None
        self.proc = None
        self.orig_sink_id = None
        self.orig_sink_name = None
        self.unmusic_sink_id = None
        self.ready = False
        self.active = False
        self.device_label = "GPU"
        self.has_gpu = False
        self.latency_sec = None
        self.high_load = False
        self.on_high_load = None
        self._stdout_q = queue.Queue()
        self._last_err = ""

    @property
    def latency_label(self):
        sec = self.latency_sec
        if sec is None or sec <= 0:
            return ""
        return f"~{int(sec + 0.5)}s delay"

    def _start_io_threads(self, proc):
        def _read_stdout():
            try:
                for line in proc.stdout:
                    txt = line.strip()
                    if txt == "HIGH_LOAD":
                        self.high_load = True
                        if self.on_high_load:
                            try:
                                self.on_high_load()
                            except Exception:
                                pass
                        continue
                    self._stdout_q.put(txt)
            except Exception:
                pass
            finally:
                # If the engine died unexpectedly while active, restore real speaker immediately
                if self.active and self.proc is proc:
                    self.active = False
                    hw_id, _ = find_real_hardware_sink()
                    if hw_id or self.orig_sink_id:
                        run_cmd(["wpctl", "set-default", hw_id or self.orig_sink_id])
                    destroy_unmusic_sinks()

        def _read_stderr():
            try:
                for line in proc.stderr:
                    txt = line.strip()
                    if txt:
                        self._last_err = txt
            except Exception:
                pass

        threading.Thread(target=_read_stdout, daemon=True).start()
        threading.Thread(target=_read_stderr, daemon=True).start()

    def send(self, line):
        if self.proc and self.proc.poll() is None and self.proc.stdin:
            try:
                self.proc.stdin.write(line + "\n")
                self.proc.stdin.flush()
            except Exception:
                pass

    def _wait_for_prefix(self, prefixes, timeout=10.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if not self.proc or self.proc.poll() is not None:
                return None
            try:
                line = self._stdout_q.get(timeout=0.1)
            except queue.Empty:
                continue
            for pfx in prefixes:
                if line.startswith(pfx):
                    return line
        return None

    def preload(self, progress_cb=None, setup_cb=None):
        if self.ready and self.proc and self.proc.poll() is None:
            return True, f"Ready · {self.device_label}", ""

        if progress_cb:
            progress_cb("Checking audio...")

        for tool in ("wpctl", "pw-cli", "pw-cat"):
            if not shutil.which(tool):
                return False, "Audio unavailable", "System audio service was not found. Please check your audio settings."

        pw_ok, pw_err = check_pipewire_connection()
        if not pw_ok:
            return False, "Audio blocked", pw_err

        # Clean up any leftover virtual sink from a previous crash before inspecting speakers
        hw_id, hw_name = find_real_hardware_sink()
        if hw_id:
            _, cur_name = get_default_sink()
            if cur_name == "unmusic_sink":
                run_cmd(["wpctl", "set-default", hw_id])
        destroy_unmusic_sinks()

        self.venv_python = bootstrap.resolve_venv_python(REPO_ROOT)
        if not self.venv_python:
            try:
                if progress_cb:
                    progress_cb("Setting up...")
                self.venv_python = bootstrap.bootstrap_runtime(progress_cb=setup_cb)
            except Exception as exc:
                err_text = str(exc).strip()
                lower = err_text.lower()
                if any(k in lower for k in ("network", "connection", "resolve", "dns", "timed out", "download", "ssl", "http")):
                    return False, "No internet", "Couldn't finish setup. Connect to the internet and tap Retry."
                detail = f"Setup failed ({err_text}). Tap Retry." if err_text else "Couldn't finish setup. Please tap Retry."
                return False, "Setup failed", detail

        sink_id, sink_name = find_real_hardware_sink()
        if not sink_id or not sink_name:
            return False, "No speaker", "No speaker or headphones found. Connect audio and tap Retry."

        self.orig_sink_id, self.orig_sink_name = sink_id, sink_name
        if progress_cb:
            progress_cb("Starting...")

        self._stdout_q = queue.Queue()
        self._last_err = ""
        self.latency_sec = None
        self.high_load = False
        self.proc = subprocess.Popen(
            [self.venv_python, ENGINE_SCRIPT, "--target-sink", sink_name, "--device", self.device_pref],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=bootstrap.venv_env(),
        )
        self._start_io_threads(self.proc)

        deadline = time.time() + 120.0
        while time.time() < deadline:
            if self.proc.poll() is not None:
                break
            try:
                line = self._stdout_q.get(timeout=0.1)
            except queue.Empty:
                continue
            if line.startswith("GPU_AVAILABLE:"):
                self.has_gpu = line.split(":", 1)[1].strip() == "1"
            elif line.startswith("LOADING_MODEL:"):
                dev = line.split(":", 1)[1].strip().upper()
                self.device_label = "GPU" if dev in ("CUDA", "MPS") else "CPU"
                if progress_cb:
                    progress_cb("Starting...")
            elif line.startswith("LATENCY_SEC:"):
                try:
                    self.latency_sec = float(line.split(":", 1)[1].strip())
                except ValueError:
                    self.latency_sec = None
            elif line == "READY":
                self.ready = True
                break

        if not self.ready:
            err = self._last_err
            self.shutdown()
            detail = f"Engine failed to start ({err}). Tap Retry." if err else "Something went wrong while starting. Please tap Retry."
            return False, "Couldn't start", detail

        return True, f"Ready · {self.device_label}", ""

    def enable(self):
        pw_ok, pw_err = check_pipewire_connection()
        if not pw_ok:
            return False, "Audio blocked", pw_err

        cur_hw_id, cur_hw_name = find_real_hardware_sink()
        if not cur_hw_id or not cur_hw_name:
            return False, "No speaker", "No speaker or headphones found. Connect audio and tap Retry."
        self.orig_sink_id, self.orig_sink_name = cur_hw_id, cur_hw_name

        if not self.ready or not self.proc or self.proc.poll() is not None:
            ok, msg, detail = self.preload()
            if not ok:
                return False, msg, detail

        # Drain any stale stdout messages before sending ON
        while not self._stdout_q.empty():
            try:
                self._stdout_q.get_nowait()
            except queue.Empty:
                break

        self.send(f"ON:{cur_hw_name}")
        resp = self._wait_for_prefix(("ACTIVE:", "ACTIVATE_FAILED"), timeout=8.0)
        if not resp or resp.startswith("ACTIVATE_FAILED"):
            self.disable()
            return False, "Audio error", "Could not create virtual PipeWire sink. Tap Retry."

        self.unmusic_sink_id = resp.split(":", 1)[1].strip() or find_unmusic_sink_id()
        if not self.unmusic_sink_id:
            self.disable()
            return False, "Audio error", "Virtual audio sink disappeared. Tap Retry."

        switched = False
        for _ in range(15):
            run_cmd(["wpctl", "set-default", self.unmusic_sink_id])
            time.sleep(0.1)
            _, cur_name = get_default_sink()
            if cur_name == "unmusic_sink":
                switched = True
                break

        if not switched:
            self.disable()
            return False, "Audio error", "Could not route system audio to UnMusic. Tap Retry."

        self.active = True
        return True, f"Active · {self.device_label}", ""

    def disable(self):
        self.active = False
        hw_id, _ = find_real_hardware_sink()
        if hw_id or self.orig_sink_id:
            run_cmd(["wpctl", "set-default", hw_id or self.orig_sink_id])
        self.send("OFF")
        self._wait_for_prefix(("INACTIVE",), timeout=3.0)
        destroy_unmusic_sinks()
        self.unmusic_sink_id = None
        return True, f"Ready · {self.device_label}", ""

    def shutdown(self):
        self.active = False
        hw_id, _ = find_real_hardware_sink()
        if hw_id or self.orig_sink_id:
            run_cmd(["wpctl", "set-default", hw_id or self.orig_sink_id])
        if self.proc:
            try:
                self.send("QUIT")
                self.proc.wait(timeout=2.0)
            except Exception:
                try:
                    self.proc.terminate()
                    self.proc.wait(timeout=1.5)
                except Exception:
                    try:
                        self.proc.kill()
                    except Exception:
                        pass
            self.proc = None
        destroy_unmusic_sinks()
        self.unmusic_sink_id = None
        self.ready = False
