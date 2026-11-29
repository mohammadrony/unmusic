"""
UnMusic Linux System Controller:
  - PipeWire hardware/virtual sink routing
  - AI engine subprocess lifecycle
  - Autostart desktop entry & GNOME global Alt+U shortcut (active only while running)
"""

import os
import re
import shutil
import signal
import subprocess
import sys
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


def set_autostart(enabled):
    if enabled:
        os.makedirs(AUTOSTART_DIR, exist_ok=True)
        exec_cmd = (
            "/usr/bin/unmusic --minimized"
            if os.path.exists("/usr/bin/unmusic")
            else f"/usr/bin/python3 {os.path.join(APP_DIR, 'unmusic_app.py')} --minimized"
        )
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

        cmd = (
            "/usr/bin/unmusic --toggle"
            if os.path.exists("/usr/bin/unmusic")
            else f"/usr/bin/python3 {os.path.join(APP_DIR, 'unmusic_app.py')} --toggle"
        )
        subprocess.run(["gsettings", "set", entry_schema, "name", "UnMusic Toggle"], check=False)
        subprocess.run(["gsettings", "set", entry_schema, "command", cmd], check=False)
        subprocess.run(["gsettings", "set", entry_schema, "binding", "<Alt>u"], check=False)
    except Exception:
        pass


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
                if nm:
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

    def send(self, line):
        if self.proc and self.proc.poll() is None and self.proc.stdin:
            try:
                self.proc.stdin.write(line + "\n")
                self.proc.stdin.flush()
            except Exception:
                pass

    def preload(self, progress_cb=None, setup_cb=None):
        if self.ready and self.proc and self.proc.poll() is None:
            return True, f"Ready · {self.device_label}", ""

        if progress_cb:
            progress_cb("Checking audio...")

        for tool in ("wpctl", "pw-cli", "pw-cat"):
            if not shutil.which(tool):
                return False, "No PipeWire", f"Missing '{tool}'. Install PipeWire audio tools on Linux."

        self.venv_python = bootstrap.resolve_venv_python(REPO_ROOT)
        if not self.venv_python:
            try:
                if progress_cb:
                    progress_cb("First-time setup...")
                self.venv_python = bootstrap.bootstrap_runtime(progress_cb=setup_cb)
            except Exception as e:
                return False, "Setup failed", f"Could not download AI runtime ({e}). Check internet and click Retry."

        sink_id, sink_name = find_real_hardware_sink()
        if not sink_id or not sink_name:
            return False, "No speaker", "No active speaker or headphones detected. Connect audio and click Retry."

        self.orig_sink_id, self.orig_sink_name = sink_id, sink_name
        if progress_cb:
            progress_cb("Loading AI...")

        self.proc = subprocess.Popen(
            [self.venv_python, ENGINE_SCRIPT, "--target-sink", sink_name, "--device", self.device_pref],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )

        deadline = time.time() + 60.0
        while time.time() < deadline:
            if self.proc.poll() is not None:
                break
            line = self.proc.stdout.readline()
            if not line:
                time.sleep(0.05)
                continue
            if line.startswith("GPU_AVAILABLE:"):
                self.has_gpu = line.split(":", 1)[1].strip() == "1"
            elif line.startswith("LOADING_MODEL:"):
                dev = line.split(":", 1)[1].strip().upper()
                self.device_label = "GPU" if dev in ("CUDA", "MPS") else "CPU"
                if progress_cb:
                    progress_cb(f"Warming {self.device_label}...")
            elif "READY" in line:
                self.ready = True
                break

        if not self.ready:
            err = ""
            if self.proc and self.proc.stderr:
                try:
                    err = self.proc.stderr.read().strip().splitlines()[-1]
                except Exception:
                    err = ""
            self.shutdown()
            return False, "AI error", f"AI engine failed to start. {err}"

        for _ in range(25):
            self.unmusic_sink_id = find_unmusic_sink_id()
            if self.unmusic_sink_id:
                break
            time.sleep(0.1)

        if not self.unmusic_sink_id:
            self.shutdown()
            return False, "Audio error", "Could not create virtual PipeWire sink."

        return True, f"Ready · {self.device_label}", ""

    def enable(self):
        cur_hw_id, cur_hw_name = find_real_hardware_sink()
        if cur_hw_id:
            self.orig_sink_id = cur_hw_id
        if cur_hw_name and cur_hw_name != self.orig_sink_name:
            self.shutdown()

        if not self.ready or not self.proc or self.proc.poll() is not None:
            ok, msg, detail = self.preload()
            if not ok:
                return False, msg, detail

        self.send("ON")
        self.unmusic_sink_id = find_unmusic_sink_id() or self.unmusic_sink_id
        if not self.unmusic_sink_id:
            return False, "Audio error", "Virtual audio sink disappeared. Click Retry."

        for _ in range(10):
            run_cmd(["wpctl", "set-default", self.unmusic_sink_id])
            time.sleep(0.1)
            _, cur_name = get_default_sink()
            if cur_name == "unmusic_sink":
                break

        self.active = True
        return True, f"Active · {self.device_label}", ""

    def disable(self):
        hw_id, _ = find_real_hardware_sink()
        if hw_id or self.orig_sink_id:
            run_cmd(["wpctl", "set-default", hw_id or self.orig_sink_id])
        self.send("OFF")
        self.active = False
        return True, f"Ready · {self.device_label}", ""

    def shutdown(self):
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
        sid = find_unmusic_sink_id()
        if sid:
            run_cmd(["pw-cli", "destroy", sid])
        self.active = False
        self.ready = False
