#!/usr/bin/env python3
"""
UnMusic - Native GTK4 + Libadwaita Desktop App for Linux (PipeWire).
  - Zero-friction First-Run Setup (auto-installs local AI runtime + model on first launch)
  - Light (Ivory) default + Dark (Emerald) theme toggle
  - Hides Engine (GPU | CPU) bar completely on CPU-only PCs
  - Custom Logo B top-bar tray icon + minimize-to-tray + autostart
  - Async SemVer minor/major update check directly against PyPI torchaudio
"""

import argparse
import atexit
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

__version__ = "1.0.0"

APP_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(APP_DIR, "..", ".."))
ENGINE_DIR = os.path.join(REPO_ROOT, "packages", "engine-core")
ENGINE_SCRIPT = os.path.join(ENGINE_DIR, "unmusic_engine.py")
TRAY_SCRIPT = os.path.join(APP_DIR, "tray_helper.py")
ICON_PATH = os.path.join(APP_DIR, "icons", "unmusic.png")
AUTOSTART_DIR = os.path.expanduser("~/.config/autostart")
AUTOSTART_FILE = os.path.join(AUTOSTART_DIR, "unmusic.desktop")

sys.path.insert(0, ENGINE_DIR)
import bootstrap  # noqa: E402

THEMES = {
    "ivory": {
        "name": "Light",
        "dark": False,
        "bg": "#f6f4ef",
        "surface": "#eae6dc",
        "surface_hi": "#dfd9cc",
        "border": "rgba(15, 45, 34, 0.12)",
        "text": "#12241d",
        "muted": "#556b61",
        "accent": "#0d6b50",
        "accent_dark": "#09523d",
        "accent_fg": "#ffffff",
        "on_a": "#0d6b50",
        "on_b": "#084d39",
        "on_border": "#10b981",
        "on_glow": "rgba(13, 107, 80, 0.28)",
        "on_fg": "#ffffff",
        "trough": "#d4cec0",
    },
    "emerald": {
        "name": "Dark",
        "dark": True,
        "bg": "#071310",
        "surface": "#0c1f1a",
        "surface_hi": "#133028",
        "border": "rgba(255, 255, 255, 0.08)",
        "text": "#f3f6f4",
        "muted": "#90aba0",
        "accent": "#d4af37",
        "accent_dark": "#b99324",
        "accent_fg": "#071310",
        "on_a": "#10b981",
        "on_b": "#059669",
        "on_border": "#6ee7b7",
        "on_glow": "rgba(16, 185, 129, 0.40)",
        "on_fg": "#05120e",
        "trough": "#17332a",
    },
}


def build_css(t):
    return f"""
window, .background {{
    background-color: {t['bg']};
    color: {t['text']};
    font-family: "Inter", "Ubuntu", "Cantarell", sans-serif;
}}

headerbar {{
    background-color: {t['bg']};
    box-shadow: none;
    border-bottom: none;
    min-height: 44px;
}}

headerbar windowcontrols button {{
    min-width: 26px;
    min-height: 26px;
    padding: 0;
}}

.brand-title {{
    color: {t['accent']};
    font-weight: 700;
    font-size: 14.5px;
    letter-spacing: 0.4px;
}}

.theme-btn {{
    background-color: {t['surface']};
    color: {t['muted']};
    border: 1px solid {t['border']};
    border-radius: 999px;
    min-width: 26px;
    min-height: 26px;
    padding: 0;
    font-size: 12px;
    box-shadow: none;
}}

.theme-btn:hover {{
    color: {t['accent']};
    border-color: {t['accent']};
}}

.status-pill {{
    background-color: {t['surface']};
    color: {t['accent']};
    border: 1px solid {t['border']};
    border-radius: 999px;
    min-height: 26px;
    padding: 0 10px;
    font-size: 11px;
    font-weight: 600;
}}

.status-pill.ready {{
    color: {t['on_a']};
    border-color: {t['on_a']};
}}

.status-pill.active {{
    background-color: {t['on_a']};
    color: {t['on_fg']};
    border-color: {t['on_a']};
}}

.status-pill.error {{
    background-color: rgba(244, 63, 94, 0.16);
    color: #f43f5e;
    border-color: rgba(244, 63, 94, 0.45);
}}

.power-orb {{
    min-width: 124px;
    min-height: 124px;
    padding: 0;
    border-radius: 999px;
    background-image: linear-gradient(145deg, {t['surface_hi']}, {t['surface']});
    border: 2px solid {t['accent']};
    color: {t['text']};
    font-size: 20px;
    font-weight: 700;
    letter-spacing: 1px;
    box-shadow: 0 10px 26px rgba(0, 0, 0, 0.20);
    transition: all 180ms ease;
}}

.power-orb:hover {{
    background-image: linear-gradient(145deg, {t['surface_hi']}, {t['surface_hi']});
}}

.power-orb.on {{
    background-image: linear-gradient(145deg, {t['on_a']}, {t['on_b']});
    border: 2px solid {t['on_border']};
    color: {t['on_fg']};
    box-shadow: 0 0 32px {t['on_glow']}, 0 8px 20px rgba(0, 0, 0, 0.22);
}}

.power-orb:disabled {{
    opacity: 0.55;
}}

.section-label {{
    color: {t['muted']};
    font-size: 12px;
    font-weight: 600;
}}

.caption-label {{
    color: {t['muted']};
    font-size: 11.5px;
}}

.value-label {{
    color: {t['accent']};
    font-size: 12px;
    font-weight: 700;
}}

.segment-box {{
    background-color: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: 12px;
    padding: 4px;
}}

.segment-btn {{
    background: transparent;
    border: none;
    border-radius: 8px;
    color: {t['muted']};
    font-size: 12.5px;
    font-weight: 600;
    padding: 7px 6px;
    min-height: 0;
    box-shadow: none;
    transition: all 150ms ease;
}}

.segment-btn:hover {{
    color: {t['text']};
}}

.segment-btn.selected {{
    background-image: linear-gradient(135deg, {t['accent']}, {t['accent_dark']});
    color: {t['accent_fg']};
    font-weight: 700;
}}

.control-card {{
    background-color: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: 14px;
    padding: 14px 16px;
}}

.setup-bar trough {{
    min-height: 6px;
    border-radius: 999px;
    background-color: {t['trough']};
}}

.setup-bar progress {{
    min-height: 6px;
    border-radius: 999px;
    background-color: {t['accent']};
}}

.banner {{
    background-color: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: 12px;
    padding: 10px 12px;
}}

.error-banner {{
    background-color: rgba(244, 63, 94, 0.12);
    border: 1px solid rgba(244, 63, 94, 0.35);
    border-radius: 12px;
    padding: 10px 12px;
}}

.error-text {{
    color: #f43f5e;
    font-size: 11.5px;
}}

.small-btn {{
    background-color: {t['accent']};
    color: {t['accent_fg']};
    border: none;
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 11.5px;
    font-weight: 600;
}}

scale trough {{
    min-height: 5px;
    border-radius: 999px;
    background-color: {t['trough']};
}}

scale highlight {{
    border-radius: 999px;
    background-image: linear-gradient(90deg, {t['on_a']}, {t['accent']});
}}

scale slider {{
    min-width: 16px;
    min-height: 16px;
    border-radius: 999px;
    background-color: #ffffff;
    border: 2px solid {t['accent']};
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.28);
}}
"""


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
            progress_cb("Checking audio…")

        for tool in ("wpctl", "pw-cli", "pw-cat"):
            if not shutil.which(tool):
                return (
                    False,
                    "No PipeWire",
                    f"Missing '{tool}'. Install PipeWire audio tools on Linux.",
                )

        # Zero-friction first-run auto-bootstrap if local AI venv doesn't exist yet
        self.venv_python = bootstrap.resolve_venv_python(REPO_ROOT)
        if not self.venv_python:
            try:
                if progress_cb:
                    progress_cb("First-time setup…")
                self.venv_python = bootstrap.bootstrap_runtime(progress_cb=setup_cb)
            except Exception as e:
                return (
                    False,
                    "Setup failed",
                    f"Could not download AI runtime ({e}). Check internet and click Retry.",
                )

        sink_id, sink_name = find_real_hardware_sink()
        if not sink_id or not sink_name:
            return (
                False,
                "No speaker",
                "No active speaker or headphones detected. Connect audio and click Retry.",
            )

        self.orig_sink_id = sink_id
        self.orig_sink_name = sink_name
        if progress_cb:
            progress_cb("Loading AI…")

        self.proc = subprocess.Popen(
            [
                self.venv_python, ENGINE_SCRIPT,
                "--target-sink", sink_name,
                "--device", self.device_pref,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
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
                    progress_cb(f"Warming {self.device_label}…")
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


class UnMusicApp(Adw.Application):
    def __init__(self, device_pref="auto", start_minimized=False):
        GLib.set_prgname("app.unmusic.desktop")
        GLib.set_application_name("UnMusic")
        super().__init__(application_id="app.unmusic.desktop")
        _write_pid_file()
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self._on_sigusr1)
        ensure_gnome_global_shortcut()
        self.ctrl = UnMusicController(device_pref=device_pref)
        self.start_minimized = start_minimized
        self.theme_keys = list(THEMES.keys())  # Light (ivory) default
        self.theme_idx = 0
        self.css_provider = None
        self.tray_proc = None
        self.win = None
        atexit.register(self._full_cleanup)

    def _tray_send(self, line):
        if self.tray_proc and self.tray_proc.poll() is None and self.tray_proc.stdin:
            try:
                self.tray_proc.stdin.write(line + "\n")
                self.tray_proc.stdin.flush()
            except Exception:
                pass

    def _start_tray(self):
        if not os.path.exists(TRAY_SCRIPT):
            return
        try:
            clean_env = {
                k: v for k, v in os.environ.items()
                if not k.startswith("SNAP") and k not in ("LD_LIBRARY_PATH", "GTK_PATH", "GIO_MODULE_DIR")
            }
            self.tray_proc = subprocess.Popen(
                ["/usr/bin/python3", TRAY_SCRIPT],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                env=clean_env,
            )
            self._tray_send("AUTOSTART:1" if is_autostart_enabled() else "AUTOSTART:0")
            self._tray_send("STATE:OFF")

            def _listen():
                try:
                    for raw in self.tray_proc.stdout:
                        cmd = raw.strip()
                        if cmd:
                            GLib.idle_add(self._handle_tray_cmd, cmd)
                except Exception:
                    pass

            threading.Thread(target=_listen, daemon=True).start()
        except Exception:
            self.tray_proc = None

    def _handle_tray_cmd(self, cmd):
        if cmd == "TOGGLE":
            self._on_toggle()
        elif cmd == "AUTOSTART:ON":
            set_autostart(True)
        elif cmd == "AUTOSTART:OFF":
            set_autostart(False)
        elif cmd == "SHOW_HIDE":
            if self.win:
                if self.win.is_visible():
                    self.win.set_visible(False)
                else:
                    self.win.set_visible(True)
                    self.win.present()
        elif cmd == "QUIT":
            self._full_cleanup()
            self.quit()
        return False

    def _full_cleanup(self):
        remove_gnome_global_shortcut()
        _remove_pid_file()
        self.ctrl.shutdown()
        if self.tray_proc and self.tray_proc.poll() is None:
            try:
                self._tray_send("QUIT")
                self.tray_proc.terminate()
            except Exception:
                pass
            self.tray_proc = None

    def _apply_theme(self, key):
        t = THEMES[key]
        style_mgr = Adw.StyleManager.get_default()
        style_mgr.set_color_scheme(
            Adw.ColorScheme.FORCE_DARK if t["dark"] else Adw.ColorScheme.FORCE_LIGHT
        )
        if not self.css_provider:
            self.css_provider = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(),
                self.css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )
        self.css_provider.load_from_data(build_css(t).encode("utf-8"))
        if hasattr(self, "theme_btn"):
            self.theme_btn.set_tooltip_text(f"Theme: {t['name']} (click to switch)")

    def _cycle_theme(self, _btn=None):
        self.theme_idx = (self.theme_idx + 1) % len(self.theme_keys)
        self._apply_theme(self.theme_keys[self.theme_idx])

    def do_activate(self):
        if self.win:
            self.win.set_visible(True)
            self.win.present()
            return

        self._apply_theme(self.theme_keys[self.theme_idx])

        win = Adw.ApplicationWindow(application=self)
        self.win = win
        win.set_title("UnMusic")
        win.set_default_size(364, 468)
        win.set_resizable(False)
        win.connect("close-request", self._on_close_request)

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        key_ctrl.connect("key-pressed", self._on_key)
        win.add_controller(key_ctrl)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        win.set_content(outer)

        header = Adw.HeaderBar()
        title_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        title_box.set_valign(Gtk.Align.CENTER)
        if os.path.exists(ICON_PATH):
            logo_img = Gtk.Image.new_from_file(ICON_PATH)
            logo_img.set_pixel_size(22)
            title_box.append(logo_img)
        title_lbl = Gtk.Label(label="UnMusic")
        title_lbl.add_css_class("brand-title")
        title_box.append(title_lbl)
        header.set_title_widget(title_box)

        self.status_pill = Gtk.Label(label="Starting…")
        self.status_pill.add_css_class("status-pill")
        self.status_pill.set_valign(Gtk.Align.CENTER)
        header.pack_start(self.status_pill)

        self.theme_btn = Gtk.Button(label="◐")
        self.theme_btn.set_focusable(False)
        self.theme_btn.add_css_class("theme-btn")
        self.theme_btn.set_valign(Gtk.Align.CENTER)
        self.theme_btn.set_tooltip_text("Theme: Light (click to switch)")
        self.theme_btn.connect("clicked", self._cycle_theme)
        header.pack_end(self.theme_btn)
        outer.append(header)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        body.set_margin_top(14)
        body.set_margin_bottom(22)
        body.set_margin_start(22)
        body.set_margin_end(22)
        outer.append(body)

        # First-run download progress banner (hidden once runtime is ready)
        self.setup_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.setup_box.add_css_class("banner")
        self.setup_lbl = Gtk.Label(label="First-time setup…", xalign=0)
        self.setup_lbl.add_css_class("caption-label")
        self.setup_bar = Gtk.ProgressBar()
        self.setup_bar.add_css_class("setup-bar")
        self.setup_box.append(self.setup_lbl)
        self.setup_box.append(self.setup_bar)
        self.setup_box.set_visible(False)
        body.append(self.setup_box)

        # Update available banner (SemVer minor/major only)
        self.update_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.update_box.add_css_class("banner")
        self.update_lbl = Gtk.Label(xalign=0)
        self.update_lbl.set_hexpand(True)
        self.update_lbl.add_css_class("caption-label")
        self.update_btn = Gtk.Button(label="Update")
        self.update_btn.add_css_class("small-btn")
        self.update_btn.connect("clicked", self._on_update_runtime)
        self.update_box.append(self.update_lbl)
        self.update_box.append(self.update_btn)
        self.update_box.set_visible(False)
        body.append(self.update_box)

        # Error banner (only shown if preflight fails)
        self.error_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.error_box.add_css_class("error-banner")
        self.error_lbl = Gtk.Label(xalign=0)
        self.error_lbl.set_wrap(True)
        self.error_lbl.set_hexpand(True)
        self.error_lbl.add_css_class("error-text")
        self.retry_btn = Gtk.Button(label="Retry")
        self.retry_btn.add_css_class("small-btn")
        self.retry_btn.set_valign(Gtk.Align.CENTER)
        self.retry_btn.connect("clicked", self._start_warmup)
        self.error_box.append(self.error_lbl)
        self.error_box.append(self.retry_btn)
        self.error_box.set_visible(False)
        body.append(self.error_box)

        # Centered Circular Power Orb
        orb_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        orb_box.set_halign(Gtk.Align.CENTER)
        self.power_btn = Gtk.Button(label="…")
        self.power_btn.add_css_class("power-orb")
        self.power_btn.set_halign(Gtk.Align.CENTER)
        self.power_btn.set_valign(Gtk.Align.CENTER)
        self.power_btn.set_sensitive(False)
        self.power_btn.connect("clicked", self._on_toggle)
        orb_box.append(self.power_btn)

        self.hint_lbl = Gtk.Label(label="Loading…")
        self.hint_lbl.add_css_class("caption-label")
        orb_box.append(self.hint_lbl)
        body.append(orb_box)

        # Engine Selector (GPU | CPU) - COMPLETELY HIDDEN on CPU-only PCs!
        self.dev_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sec_lbl = Gtk.Label(label="Engine", xalign=0)
        sec_lbl.add_css_class("section-label")
        self.dev_section.append(sec_lbl)

        seg_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        seg_box.add_css_class("segment-box")
        seg_box.set_homogeneous(True)

        self.btn_dev_gpu = Gtk.Button(label="GPU")
        self.btn_dev_gpu.add_css_class("segment-btn")
        self.btn_dev_gpu.connect("clicked", lambda _: self._switch_to_device("cuda"))

        self.btn_dev_cpu = Gtk.Button(label="CPU")
        self.btn_dev_cpu.add_css_class("segment-btn")
        self.btn_dev_cpu.connect("clicked", lambda _: self._switch_to_device("cpu"))

        seg_box.append(self.btn_dev_gpu)
        seg_box.append(self.btn_dev_cpu)
        self.dev_section.append(seg_box)
        self.dev_section.set_visible(False)  # Shown only if GPU is detected
        body.append(self.dev_section)

        # Fine Controls Card
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        card.add_css_class("control-card")
        card.append(
            self._make_slider(
                "Voice Isolation",
                0, 100, 100,
                lambda v: f"{int(v)}%",
                lambda v: self.ctrl.send(f"MIX:{v / 100.0:.2f}"),
            )
        )
        card.append(
            self._make_slider(
                "Voice Boost",
                100, 220, 115,
                lambda v: f"{int(v)}%",
                lambda v: self.ctrl.send(f"GAIN:{v / 100.0:.2f}"),
            )
        )
        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.set_margin_top(2)
        sep.set_margin_bottom(2)
        card.append(sep)

        tone_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        tone_lbl = Gtk.Label(label="Tone Filter", xalign=0)
        tone_lbl.add_css_class("section-label")
        tone_lbl.set_tooltip_text(
            "Suppresses flutes and whistles (Min, Medium, Max). May slightly soften sustained singing notes."
        )
        tone_box.append(tone_lbl)

        tone_seg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        tone_seg.add_css_class("segment-box")
        tone_seg.set_homogeneous(True)

        self.tone_mode = 0.0
        self.tone_btns = {}
        for label, val in (("Min", 0.0), ("Medium", 0.5), ("Max", 1.0)):
            btn = Gtk.Button(label=label)
            btn.add_css_class("segment-btn")
            btn.set_focusable(False)
            if val == 0.0:
                btn.add_css_class("selected")
            btn.connect("clicked", lambda _b, v=val: self._set_tone_mode(v))
            tone_seg.append(btn)
            self.tone_btns[val] = btn

        tone_box.append(tone_seg)
        card.append(tone_box)
        body.append(card)

        self._start_tray()
        if not self.start_minimized:
            win.present()
        else:
            win.set_visible(False)
        self._start_warmup()

    def _make_slider(self, title, lo, hi, initial, fmt_fn, on_change):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        lbl = Gtk.Label(label=title, xalign=0)
        lbl.add_css_class("section-label")
        lbl.set_hexpand(True)
        val_lbl = Gtk.Label(label=fmt_fn(initial), xalign=1)
        val_lbl.add_css_class("value-label")
        row.append(lbl)
        row.append(val_lbl)
        box.append(row)

        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, 1)
        scale.set_draw_value(False)
        scale.set_value(initial)

        def _changed(s):
            v = s.get_value()
            val_lbl.set_text(fmt_fn(v))
            on_change(v)

        scale.connect("value-changed", _changed)
        box.append(scale)
        return box

    def _set_pill(self, text, state_cls=None):
        self.status_pill.set_text(text)
        for cls in ("ready", "active", "error"):
            self.status_pill.remove_css_class(cls)
        if state_cls:
            self.status_pill.add_css_class(state_cls)

    def _refresh_engine_section(self):
        # Empathetic UX: hide Engine section completely if no GPU exists
        self.dev_section.set_visible(self.ctrl.has_gpu)
        if self.ctrl.device_label == "GPU":
            self.btn_dev_gpu.add_css_class("selected")
            self.btn_dev_cpu.remove_css_class("selected")
        else:
            self.btn_dev_cpu.add_css_class("selected")
            self.btn_dev_gpu.remove_css_class("selected")

    def _switch_to_device(self, target_dev):
        if target_dev == "cuda" and not self.ctrl.has_gpu:
            return
        if (target_dev == "cuda" and self.ctrl.device_label == "GPU") or (
            target_dev == "cpu" and self.ctrl.device_label == "CPU"
        ):
            return

        was_active = self.ctrl.active
        self.ctrl.device_pref = target_dev
        self.ctrl.shutdown()
        self.power_btn.set_label("…")
        self.power_btn.set_sensitive(False)
        self.power_btn.remove_css_class("on")
        self._tray_send("STATE:OFF")
        self._set_pill(f"Loading {'CPU' if target_dev == 'cpu' else 'GPU'}…")
        self.hint_lbl.set_text("Switching engine…")

        def _worker():
            ok, msg, detail = self.ctrl.preload(
                progress_cb=lambda step: GLib.idle_add(self._set_pill, step)
            )
            def _done():
                self._on_preloaded(ok, msg, detail)
                if ok and was_active:
                    self._on_toggle()
                return False
            GLib.idle_add(_done)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_setup_progress(self, label, frac):
        self.setup_box.set_visible(True)
        self.setup_lbl.set_text(label)
        self.setup_bar.set_fraction(frac)
        return False

    def _start_warmup(self, _btn=None):
        self.error_box.set_visible(False)
        self.power_btn.set_label("…")
        self.power_btn.set_sensitive(False)
        self._set_pill("Starting…")
        self.hint_lbl.set_text("Loading…")
        threading.Thread(target=self._warmup, daemon=True).start()

    def _warmup(self):
        ok, msg, detail = self.ctrl.preload(
            progress_cb=lambda step: GLib.idle_add(self._set_pill, step),
            setup_cb=lambda lbl, frac: GLib.idle_add(self._on_setup_progress, lbl, frac),
        )
        GLib.idle_add(self._on_preloaded, ok, msg, detail)
        if ok and self.ctrl.venv_python:
            has_upd, cur_v, lat_v = bootstrap.check_minor_major_update(self.ctrl.venv_python)
            if has_upd:
                GLib.idle_add(self._show_update_banner, cur_v, lat_v)

    def _show_update_banner(self, cur_v, lat_v):
        self.update_lbl.set_text(f"AI engine update available ({cur_v} → {lat_v})")
        self.update_box.set_visible(True)
        return False

    def _on_update_runtime(self, _btn=None):
        self.update_box.set_visible(False)
        self.ctrl.shutdown()
        self.power_btn.set_label("…")
        self.power_btn.set_sensitive(False)
        self._set_pill("Updating…")

        def _do_upd():
            try:
                bootstrap.bootstrap_runtime(
                    progress_cb=lambda lbl, frac: GLib.idle_add(self._on_setup_progress, lbl, frac)
                )
            except Exception:
                pass
            GLib.idle_add(self._start_warmup)

        threading.Thread(target=_do_upd, daemon=True).start()

    def _on_preloaded(self, ok, msg, detail):
        self.setup_box.set_visible(False)
        if ok:
            self.error_box.set_visible(False)
            self.power_btn.set_label("OFF")
            self.power_btn.set_sensitive(True)
            self._set_pill(msg, "ready")
            self._refresh_engine_section()
            self.hint_lbl.set_text("Tap to start")
        else:
            self.power_btn.set_label("OFF")
            self.power_btn.set_sensitive(False)
            self._set_pill(msg, "error")
            self.hint_lbl.set_text("Action required")
            self.error_lbl.set_text(detail)
            self.error_box.set_visible(True)
        return False

    def _on_toggle(self, _btn=None):
        if not self.power_btn.get_sensitive():
            return
        if not self.ctrl.active:
            ok, msg, detail = self.ctrl.enable()
            if ok:
                self.error_box.set_visible(False)
                self.power_btn.set_label("ON")
                self.power_btn.add_css_class("on")
                self._set_pill(msg, "active")
                self.hint_lbl.set_text("Voice only")
                self._tray_send("STATE:ON")
                self._notify_state("UnMusic ON", "Pure voice active")
            else:
                self._set_pill(msg, "error")
                self.error_lbl.set_text(detail)
                self.error_box.set_visible(True)
        else:
            _, msg, _ = self.ctrl.disable()
            self.power_btn.set_label("OFF")
            self.power_btn.remove_css_class("on")
            self._set_pill(msg, "ready")
            self.hint_lbl.set_text("Tap to start")
            self._tray_send("STATE:OFF")
            self._notify_state("UnMusic OFF", "Normal audio restored")

    def _notify_state(self, title, body):
        """Show a brief, non-spamming OS notification (auto-clears after 2s)."""
        try:
            notif = Gio.Notification.new(title)
            notif.set_body(body)
            notif.set_icon(Gio.ThemedIcon.new("unmusic"))
            self.send_notification("unmusic-state", notif)
            GLib.timeout_add_seconds(2, lambda: (self.withdraw_notification("unmusic-state"), False)[1])
        except Exception:
            pass

    def _on_sigusr1(self):
        self._on_toggle()
        return GLib.SOURCE_CONTINUE

    def _set_tone_mode(self, val):
        self.tone_mode = val
        for v, btn in self.tone_btns.items():
            if v == val:
                btn.add_css_class("selected")
            else:
                btn.remove_css_class("selected")
        self.ctrl.send(f"TONE:{val:.2f}")

    def _on_key(self, _ctrl, keyval, _keycode, state):
        alt = bool(state & Gdk.ModifierType.ALT_MASK)
        if keyval == Gdk.KEY_space or (alt and keyval in (Gdk.KEY_u, Gdk.KEY_U)):
            self._on_toggle()
            return True
        if not alt and keyval in (Gdk.KEY_t, Gdk.KEY_T):
            order = (0.0, 0.5, 1.0)
            nxt = order[(order.index(self.tone_mode) + 1) % len(order)]
            self._set_tone_mode(nxt)
            return True
        return False

    def _on_close_request(self, win):
        if self.tray_proc and self.tray_proc.poll() is None:
            win.set_visible(False)
            return True
        self._full_cleanup()
        return False


PID_FILE = os.path.expanduser("~/.cache/unmusic.pid")


def _write_pid_file():
    try:
        os.makedirs(os.path.dirname(PID_FILE), exist_ok=True)
        with open(PID_FILE, "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except Exception:
        pass


def _remove_pid_file():
    try:
        if os.path.exists(PID_FILE):
            os.remove(PID_FILE)
    except Exception:
        pass


def _send_toggle_signal():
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
    """Register global Alt+U shortcut in GNOME custom keybindings (preserving existing ones)."""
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
        raw = res.stdout.strip()
        existing = re.findall(r"'([^']+)'", raw)
        if entry not in existing:
            existing.append(entry)
            arr = "[" + ", ".join(f"'{p}'" for p in existing) + "]"
            subprocess.run(["gsettings", "set", schema, "custom-keybindings", arr], check=False)

        cmd = (
            "/usr/bin/unmusic --toggle"
            if os.path.exists("/usr/bin/unmusic")
            else f"/usr/bin/python3 {os.path.abspath(__file__)} --toggle"
        )
        subprocess.run(["gsettings", "set", entry_schema, "name", "UnMusic Toggle"], check=False)
        subprocess.run(["gsettings", "set", entry_schema, "command", cmd], check=False)
        subprocess.run(["gsettings", "set", entry_schema, "binding", "<Alt>u"], check=False)
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser(description="UnMusic Desktop App")
    parser.add_argument("--device", default="auto", choices=("auto", "cuda", "mps", "cpu"))
    parser.add_argument("--minimized", action="store_true", help="Start hidden in top bar")
    parser.add_argument("--toggle", action="store_true", help="Toggle running UnMusic ON/OFF")
    args = parser.parse_args()

    if args.toggle:
        _send_toggle_signal()
        sys.exit(0)

    app = UnMusicApp(device_pref=args.device, start_minimized=args.minimized)

    def handle_sig(_signum, _frame):
        app._full_cleanup()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_sig)
    signal.signal(signal.SIGTERM, handle_sig)
    app.run(None)


if __name__ == "__main__":
    main()
