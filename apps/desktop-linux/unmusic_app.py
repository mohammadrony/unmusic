#!/usr/bin/env python3
"""
UnMusic - Native GTK4 + Libadwaita Desktop App for Linux (PipeWire).
"""

import atexit
import os
import signal
import subprocess
import sys
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

try:
    from gi.repository import GLibUnix
except ImportError:
    GLibUnix = None

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

TRAY_SCRIPT = os.path.join(APP_DIR, "tray_helper.py")

from pipewire_controller import (  # noqa: E402
    ICON_PATH,
    UnMusicController,
    bootstrap,
    ensure_gnome_global_shortcut,
    is_autostart_enabled,
    remove_gnome_global_shortcut,
    remove_pid_file,
    send_toggle_signal,
    set_autostart,
    write_pid_file,
)
from control_api import (  # noqa: E402
    TONE_NAME_TO_VAL,
    TONE_VAL_TO_NAME,
    LocalIPCServer,
    build_cli_parser,
    run_cli_command,
)
from themes import THEMES, build_css  # noqa: E402
from version import get_version  # noqa: E402

__version__ = get_version()


class UnMusicApp(Adw.Application):
    def __init__(self, device_pref="auto", start_minimized=False):
        GLib.set_prgname("app.unmusic.desktop")
        GLib.set_application_name("UnMusic")
        app_flags = (
            Gio.ApplicationFlags.NON_UNIQUE
            if os.environ.get("SNAP")
            else Gio.ApplicationFlags.DEFAULT_FLAGS
        )
        super().__init__(application_id="app.unmusic.desktop", flags=app_flags)
        write_pid_file()
        if GLibUnix is not None and hasattr(GLibUnix, "signal_add"):
            GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self._on_sigusr1)
        else:
            GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self._on_sigusr1)
        ensure_gnome_global_shortcut()
        self.ctrl = UnMusicController(device_pref=device_pref)
        self.start_minimized = start_minimized
        self.theme_keys = list(THEMES.keys())
        self.theme_idx = 0
        self.css_provider = None
        self.tray_proc = None
        self.win = None
        self.iso_scale = None
        self.vol_scale = None
        self._slow_warn_dismissed = False
        self.ctrl.on_high_load = lambda: GLib.idle_add(self._show_slow_warning)
        self.ipc_server = LocalIPCServer(self._handle_ipc)
        self.ipc_server.start()
        atexit.register(self._full_cleanup)

    def _status_dict(self):
        iso = int(round(self.iso_scale.get_value())) if self.iso_scale is not None else 100
        vol = int(round(self.vol_scale.get_value())) if self.vol_scale is not None else 115
        tone_val = getattr(self, "tone_mode", 0.0)
        return {
            "running": True,
            "ready": bool(self.ctrl.ready),
            "active": bool(self.ctrl.active),
            "device": self.ctrl.device_label,
            "has_gpu": bool(self.ctrl.has_gpu),
            "latency_sec": self.ctrl.latency_sec,
            "latency_label": self.ctrl.latency_label,
            "isolation": iso,
            "volume": vol,
            "tone": TONE_VAL_TO_NAME.get(tone_val, "min"),
            "version": __version__,
        }

    def _handle_ipc(self, action, params):
        done = threading.Event()
        result = [True, {}]

        def _run_on_main():
            try:
                if action == "status":
                    result[1] = self._status_dict()
                elif action == "on":
                    if not self.ctrl.ready:
                        result[0], result[1] = False, {"error": "Engine is still starting"}
                    else:
                        if not self.ctrl.active:
                            self._on_toggle()
                        result[1] = self._status_dict()
                elif action == "off":
                    if self.ctrl.active:
                        self._on_toggle()
                    result[1] = self._status_dict()
                elif action == "toggle":
                    if not self.ctrl.ready:
                        result[0], result[1] = False, {"error": "Engine is still starting"}
                    else:
                        self._on_toggle()
                        result[1] = self._status_dict()
                elif action == "set":
                    if "isolation" in params:
                        pct = max(0, min(100, int(params["isolation"])))
                        if self.iso_scale is not None:
                            self.iso_scale.set_value(pct)
                        else:
                            self.ctrl.send(f"MIX:{pct / 100.0:.2f}")
                    if "volume" in params:
                        pct = max(0, min(220, int(params["volume"])))
                        if self.vol_scale is not None:
                            self.vol_scale.set_value(pct)
                        else:
                            self.ctrl.send(f"GAIN:{pct / 100.0:.2f}")
                    if "tone" in params:
                        tone_name = str(params["tone"]).lower()
                        if tone_name in TONE_NAME_TO_VAL:
                            self._set_tone_mode(TONE_NAME_TO_VAL[tone_name])
                    if "device" in params:
                        target = "cuda" if str(params["device"]).lower() in ("gpu", "cuda") else "cpu"
                        if target == "cuda" and not self.ctrl.has_gpu:
                            result[0], result[1] = False, {"error": "GPU engine is not installed. Enable GPU in the app first."}
                        else:
                            self._switch_to_device(target)
                    if result[0]:
                        result[1] = self._status_dict()
                elif action == "quit":
                    result[1] = {"running": False}
                    GLib.idle_add(lambda: (self._full_cleanup(), self.quit(), False)[2])
                else:
                    result[0], result[1] = False, {"error": f"Unknown action: {action}"}
            except Exception as exc:
                result[0], result[1] = False, {"error": str(exc)}
            finally:
                done.set()
            return False

        GLib.idle_add(_run_on_main)
        if not done.wait(timeout=10.0):
            return False, {"error": "Timed out waiting for UnMusic"}
        return result[0], result[1]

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
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True, env=clean_env,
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
        elif cmd == "SHOW_HIDE" and self.win:
            if self.win.is_visible():
                self.win.set_visible(False)
            else:
                self.win.set_visible(True)
                self.win.present()
        elif cmd.startswith("VOLUME:"):
            try:
                pct = max(0, min(220, int(cmd.split(":", 1)[1])))
                if getattr(self, "vol_scale", None) is not None:
                    self.vol_scale.set_value(pct)
                else:
                    self.ctrl.send(f"GAIN:{pct / 100.0:.2f}")
            except ValueError:
                pass
        elif cmd == "QUIT":
            self._full_cleanup()
            self.quit()
        return False

    def _full_cleanup(self):
        if getattr(self, "ipc_server", None):
            self.ipc_server.stop()
            self.ipc_server = None
        remove_gnome_global_shortcut()
        remove_pid_file()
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

    def _build_header(self):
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

        self.status_pill = Gtk.Label(label="Starting...")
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
        return header

    def _build_banners(self, body):
        self.setup_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.setup_box.add_css_class("banner")
        setup_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.setup_spinner = Gtk.Spinner()
        self.setup_spinner.set_valign(Gtk.Align.CENTER)
        self.setup_lbl = Gtk.Label(label="First-time setup...", xalign=0)
        self.setup_lbl.set_hexpand(True)
        self.setup_lbl.add_css_class("caption-label")
        self.setup_cancel_btn = Gtk.Button(label="Cancel")
        self.setup_cancel_btn.add_css_class("banner-btn")
        self.setup_cancel_btn.set_valign(Gtk.Align.CENTER)
        self.setup_cancel_btn.set_visible(False)
        self.setup_cancel_btn.connect("clicked", self._on_cancel_gpu_download)
        setup_row.append(self.setup_spinner)
        setup_row.append(self.setup_lbl)
        setup_row.append(self.setup_cancel_btn)
        self.setup_bar = Gtk.ProgressBar()
        self.setup_bar.add_css_class("setup-bar")
        self.setup_box.append(setup_row)
        self.setup_box.append(self.setup_bar)
        self.setup_box.set_visible(False)
        body.append(self.setup_box)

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

        self.slow_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.slow_box.add_css_class("banner")
        self.slow_lbl = Gtk.Label(
            label="Running heavy on CPU. Close when not needed to keep your PC snappy.",
            xalign=0,
        )
        self.slow_lbl.set_wrap(True)
        self.slow_lbl.set_hexpand(True)
        self.slow_lbl.add_css_class("caption-label")
        slow_quit_btn = Gtk.Button(label="Close")
        slow_quit_btn.add_css_class("small-btn")
        slow_quit_btn.set_valign(Gtk.Align.CENTER)
        slow_quit_btn.connect("clicked", lambda _: (self._full_cleanup(), self.quit()))
        slow_dismiss_btn = Gtk.Button(label="Dismiss")
        slow_dismiss_btn.add_css_class("banner-btn")
        slow_dismiss_btn.set_valign(Gtk.Align.CENTER)
        slow_dismiss_btn.connect("clicked", self._dismiss_slow_warning)
        self.slow_box.append(self.slow_lbl)
        self.slow_box.append(slow_quit_btn)
        self.slow_box.append(slow_dismiss_btn)
        self.slow_box.set_visible(False)
        body.append(self.slow_box)

    def _build_controls(self, body):
        orb_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        orb_box.set_halign(Gtk.Align.CENTER)
        self.power_btn = Gtk.Button(label="...")
        self.power_btn.add_css_class("power-orb")
        self.power_btn.set_halign(Gtk.Align.CENTER)
        self.power_btn.set_valign(Gtk.Align.CENTER)
        self.power_btn.set_sensitive(False)
        self.power_btn.connect("clicked", self._on_toggle)
        orb_box.append(self.power_btn)

        self.hint_lbl = Gtk.Label(label="Loading...")
        self.hint_lbl.add_css_class("caption-label")
        orb_box.append(self.hint_lbl)
        body.append(orb_box)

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
        self.dev_section.set_visible(False)
        body.append(self.dev_section)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        card.add_css_class("control-card")
        iso_box, self.iso_scale = self._make_slider(
            "Voice Isolation",
            0,
            100,
            100,
            lambda v: f"{int(v)}%",
            lambda v: self.ctrl.send(f"MIX:{v / 100.0:.2f}"),
            return_scale=True,
        )
        card.append(iso_box)
        vol_box, self.vol_scale = self._make_slider(
            "Volume",
            0,
            220,
            115,
            lambda v: "Muted" if int(v) == 0 else f"{int(v)}%",
            lambda v: self.ctrl.send(f"GAIN:{v / 100.0:.2f}"),
            return_scale=True,
        )
        card.append(vol_box)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.set_margin_top(2)
        sep.set_margin_bottom(2)
        card.append(sep)

        tone_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        tone_lbl = Gtk.Label(label="Tone Filter", xalign=0)
        tone_lbl.add_css_class("section-label")
        tone_lbl.set_tooltip_text("Suppresses flutes and whistles (Min, Medium, Max). May slightly soften sustained singing notes.")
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

    def do_activate(self):
        if self.win:
            self.win.set_visible(True)
            self.win.present()
            return

        self._apply_theme(self.theme_keys[self.theme_idx])
        win = Adw.ApplicationWindow(application=self)
        self.win = win
        win.set_title("UnMusic")
        win.set_default_size(480, 600)
        win.set_size_request(340, 440)
        win.set_resizable(True)
        win.connect("close-request", self._on_close_request)

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        key_ctrl.connect("key-pressed", self._on_key)
        win.add_controller(key_ctrl)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        win.set_content(outer)
        outer.append(self._build_header())

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        body.set_margin_top(14)
        body.set_margin_bottom(22)
        body.set_margin_start(22)
        body.set_margin_end(22)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(440)
        clamp.set_valign(Gtk.Align.CENTER)
        clamp.set_child(body)

        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.set_child(clamp)
        outer.append(scroller)

        self._build_banners(body)
        self._build_controls(body)

        self._start_tray()
        if not self.start_minimized:
            win.present()
        else:
            win.set_visible(False)
        self._start_warmup()

    def _make_slider(self, title, lo, hi, initial, fmt_fn, on_change, return_scale=False):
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
        scale.connect("value-changed", lambda s: (val_lbl.set_text(fmt_fn(s.get_value())), on_change(s.get_value())))
        box.append(scale)
        return (box, scale) if return_scale else box

    def _set_pill(self, text, state_cls=None):
        self.status_pill.set_text(text)
        for cls in ("ready", "active", "error"):
            self.status_pill.remove_css_class(cls)
        if state_cls:
            self.status_pill.add_css_class(state_cls)

    def _refresh_engine_section(self):
        can_unlock_gpu = bootstrap.has_nvidia_hardware()
        self.dev_section.set_visible(self.ctrl.has_gpu or can_unlock_gpu)
        if self.ctrl.has_gpu:
            self.btn_dev_gpu.set_label("GPU")
            self.btn_dev_gpu.remove_css_class("gpu-locked")
        else:
            self.btn_dev_gpu.set_label("GPU 🔒")
            self.btn_dev_gpu.add_css_class("gpu-locked")
        if self.ctrl.device_label == "GPU":
            self.btn_dev_gpu.add_css_class("selected")
            self.btn_dev_cpu.remove_css_class("selected")
        else:
            self.btn_dev_cpu.add_css_class("selected")
            self.btn_dev_gpu.remove_css_class("selected")

    def _prompt_unlock_gpu(self):
        dlg = Adw.MessageDialog(
            transient_for=self.win,
            heading="Enable GPU?",
            body="Much faster audio on your GPU. One-time AI brain download.",
        )
        dlg.add_response("cancel", "Cancel")
        dlg.add_response("download", "Enable")
        dlg.set_response_appearance("download", Adw.ResponseAppearance.SUGGESTED)
        dlg.set_default_response("download")
        dlg.set_close_response("cancel")

        def _on_resp(_d, response):
            if response == "download":
                self._install_and_enable_gpu()

        dlg.connect("response", _on_resp)
        dlg.present()

    def _on_cancel_gpu_download(self, _btn):
        ev = getattr(self, "_gpu_cancel_event", None)
        if ev is not None:
            ev.set()
        self.setup_cancel_btn.set_sensitive(False)
        self.setup_lbl.set_text("Pausing download...")

    def _install_and_enable_gpu(self):
        was_active = self.ctrl.active
        self._gpu_cancel_event = threading.Event()
        self.ctrl.shutdown()
        self.power_btn.set_label("...")
        self.power_btn.set_sensitive(False)
        self.power_btn.remove_css_class("on")
        self._tray_send("STATE:OFF")
        self._set_pill("Unlocking GPU...")
        self.hint_lbl.set_text("Downloading GPU engine...")
        self.setup_cancel_btn.set_sensitive(True)
        self.setup_cancel_btn.set_visible(True)

        def _worker():
            try:
                bootstrap.install_gpu_runtime(
                    venv_python=self.ctrl.venv_python,
                    progress_cb=lambda lbl, frac: GLib.idle_add(self._on_setup_progress, lbl, frac),
                    cancel_event=self._gpu_cancel_event,
                )
            except bootstrap.DownloadCancelled:
                self.ctrl.device_pref = "cpu"
                ok, msg, detail = self.ctrl.preload(
                    progress_cb=lambda step: GLib.idle_add(self._set_pill, step),
                )

                def _cancelled():
                    self.setup_cancel_btn.set_visible(False)
                    self._on_preloaded(ok, msg, detail)
                    if ok:
                        self.hint_lbl.set_text("GPU download paused (saved for resume)")
                    return False

                GLib.idle_add(_cancelled)
                return
            except Exception as exc:
                err_txt = str(exc).strip() or "Could not download GPU engine."
                GLib.idle_add(self.setup_cancel_btn.set_visible, False)
                GLib.idle_add(
                    self._on_preloaded,
                    False,
                    "GPU setup failed",
                    f"GPU setup failed ({err_txt}). Tap Retry.",
                )
                return

            self.ctrl.device_pref = "cuda"
            ok, msg, detail = self.ctrl.preload(
                progress_cb=lambda step: GLib.idle_add(self._set_pill, step),
            )

            def _done():
                self.setup_cancel_btn.set_visible(False)
                self._on_preloaded(ok, msg, detail)
                if ok and was_active:
                    self._on_toggle()
                return False

            GLib.idle_add(_done)

        threading.Thread(target=_worker, daemon=True).start()

    def _switch_to_device(self, target_dev):
        if target_dev == "cuda" and not self.ctrl.has_gpu:
            if bootstrap.has_nvidia_hardware():
                self._prompt_unlock_gpu()
            return
        if (target_dev == "cuda" and self.ctrl.device_label == "GPU") or (
            target_dev == "cpu" and self.ctrl.device_label == "CPU"
        ):
            return

        was_active = self.ctrl.active
        self.ctrl.device_pref = target_dev
        self.ctrl.shutdown()
        self.power_btn.set_label("...")
        self.power_btn.set_sensitive(False)
        self.power_btn.remove_css_class("on")
        self._tray_send("STATE:OFF")
        self._set_pill(f"Loading {'CPU' if target_dev == 'cpu' else 'GPU'}...")
        self.hint_lbl.set_text("Switching engine...")

        def _worker():
            ok, msg, detail = self.ctrl.preload(progress_cb=lambda step: GLib.idle_add(self._set_pill, step))
            def _done():
                self._on_preloaded(ok, msg, detail)
                if ok and was_active:
                    self._on_toggle()
                return False
            GLib.idle_add(_done)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_setup_progress(self, label, frac):
        self.setup_box.set_visible(True)
        self.setup_spinner.start()
        self.setup_lbl.set_text(label)
        self.setup_bar.set_fraction(frac)
        return False

    def _start_warmup(self, _btn=None):
        self.error_box.set_visible(False)
        self.power_btn.set_label("...")
        self.power_btn.set_sensitive(False)
        self._set_pill("Starting...")
        self.hint_lbl.set_text("Loading...")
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

    def _show_update_banner(self, _cur_v, _lat_v):
        self.update_lbl.set_text("An update is available")
        self.update_box.set_visible(True)
        return False

    def _on_update_runtime(self, _btn=None):
        self.update_box.set_visible(False)
        self.ctrl.shutdown()
        self.power_btn.set_label("...")
        self.power_btn.set_sensitive(False)
        self._set_pill("Updating...")

        def _do_upd():
            try:
                bootstrap.bootstrap_runtime(
                    progress_cb=lambda lbl, frac: GLib.idle_add(self._on_setup_progress, lbl, frac)
                )
            except Exception:
                pass
            GLib.idle_add(self._start_warmup)

        threading.Thread(target=_do_upd, daemon=True).start()

    def _show_slow_warning(self):
        if not self._slow_warn_dismissed and hasattr(self, "slow_box"):
            self.slow_box.set_visible(True)
        return False

    def _dismiss_slow_warning(self, _btn=None):
        self._slow_warn_dismissed = True
        if hasattr(self, "slow_box"):
            self.slow_box.set_visible(False)

    def _hint_with_latency(self, base_text):
        lat = self.ctrl.latency_label
        return f"{base_text} · {lat}" if lat else base_text

    def _on_preloaded(self, ok, msg, detail):
        self.setup_spinner.stop()
        self.setup_box.set_visible(False)
        if ok:
            self.error_box.set_visible(False)
            if self.ctrl.device_label == "GPU" and hasattr(self, "slow_box"):
                self.slow_box.set_visible(False)
            elif self.ctrl.high_load:
                self._show_slow_warning()
            self.power_btn.set_label("OFF")
            self.power_btn.set_sensitive(True)
            self._set_pill(msg, "ready")
            self._refresh_engine_section()
            self.hint_lbl.set_text(self._hint_with_latency("Tap to start"))
            if self.ctrl.latency_label:
                self.status_pill.set_tooltip_text(f"Estimated audio delay: {self.ctrl.latency_label}")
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
                self.hint_lbl.set_text(self._hint_with_latency("Voice only"))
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
            self.hint_lbl.set_text(self._hint_with_latency("Tap to start"))
            self._tray_send("STATE:OFF")
            self._notify_state("UnMusic OFF", "Normal audio restored")

    def _notify_state(self, title, body):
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


def main():
    parser = build_cli_parser()
    args = parser.parse_args()

    if args.command:
        sys.exit(run_cli_command(args))

    if args.toggle:
        send_toggle_signal()
        sys.exit(0)

    device_pref = "cuda" if args.device == "gpu" else args.device
    app = UnMusicApp(device_pref=device_pref, start_minimized=args.minimized)

    def handle_sig(_signum, _frame):
        app._full_cleanup()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_sig)
    signal.signal(signal.SIGTERM, handle_sig)
    app.run(None)


if __name__ == "__main__":
    main()
