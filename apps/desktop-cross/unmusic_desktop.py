#!/usr/bin/env python3
"""
UnMusic - Native Desktop App for Windows and macOS (PySide6 / Qt6).
Shares the exact AI engine and bootstrapper in packages/engine-core/.
"""

import os
import platform
import plistlib
import subprocess
import sys
import threading
import webbrowser

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QDesktopServices, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

IS_WINDOWS = platform.system() == "Windows"
IS_MACOS = platform.system() == "Darwin"


def _resource_root():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return sys._MEIPASS
    return os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


ROOT_DIR = _resource_root()
ENGINE_DIR = (
    os.path.join(ROOT_DIR, "engine-core")
    if os.path.isdir(os.path.join(ROOT_DIR, "engine-core"))
    else os.path.join(ROOT_DIR, "packages", "engine-core")
)
ENGINE_SCRIPT = os.path.join(ENGINE_DIR, "unmusic_engine.py")
ICONS_DIR = (
    os.path.join(ROOT_DIR, "icons")
    if os.path.isdir(os.path.join(ROOT_DIR, "icons"))
    else os.path.join(ROOT_DIR, "apps", "desktop-linux", "icons")
)

if ENGINE_DIR not in sys.path:
    sys.path.insert(0, ENGINE_DIR)

from bootstrap import bootstrap_runtime, check_minor_major_update, resolve_venv_python, venv_env  # noqa: E402
from global_hotkey import GlobalHotkeyManager  # noqa: E402
from qt_themes import DARK_QSS, LIGHT_QSS  # noqa: E402
from version import get_version  # noqa: E402

__version__ = get_version()

MACOS_LAUNCH_AGENT = os.path.expanduser("~/Library/LaunchAgents/app.unmusic.desktop.plist")
MACOS_AUTOSTART_MARKER = os.path.expanduser("~/Library/Application Support/UnMusic/.autostart_init")
WIN_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _win_startup_lnk():
    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        return ""
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "UnMusic.lnk")


def _app_launch_args():
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, os.path.abspath(__file__)]


def is_autostart_enabled():
    if IS_MACOS:
        return os.path.isfile(MACOS_LAUNCH_AGENT)
    if IS_WINDOWS:
        lnk = _win_startup_lnk()
        if lnk and os.path.isfile(lnk):
            return True
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, winreg.KEY_READ) as key:
                winreg.QueryValueEx(key, "UnMusic")
                return True
        except OSError:
            return False
    return False


def set_autostart(enabled):
    if IS_MACOS:
        try:
            if enabled:
                os.makedirs(os.path.dirname(MACOS_LAUNCH_AGENT), exist_ok=True)
                plist_data = {
                    "Label": "app.unmusic.desktop",
                    "ProgramArguments": _app_launch_args(),
                    "RunAtLoad": True,
                    "KeepAlive": False,
                }
                with open(MACOS_LAUNCH_AGENT, "wb") as f:
                    plistlib.dump(plist_data, f)
            elif os.path.isfile(MACOS_LAUNCH_AGENT):
                os.remove(MACOS_LAUNCH_AGENT)
            return True
        except Exception:
            return False
    elif IS_WINDOWS:
        ok = False
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                if enabled:
                    args = _app_launch_args()
                    cmd = f'"{args[0]}"' if len(args) == 1 else f'"{args[0]}" "{args[1]}"'
                    winreg.SetValueEx(key, "UnMusic", 0, winreg.REG_SZ, cmd)
                else:
                    try:
                        winreg.DeleteValue(key, "UnMusic")
                    except FileNotFoundError:
                        pass
            ok = True
        except Exception:
            pass
        if not enabled:
            lnk = _win_startup_lnk()
            if lnk and os.path.isfile(lnk):
                try:
                    os.remove(lnk)
                except OSError:
                    pass
        return ok
    return False


def ensure_default_macos_autostart(parent=None):
    """Enable macOS Login Item once on first launch; prompt with Login Items fallback if blocked."""
    if not IS_MACOS or os.path.exists(MACOS_AUTOSTART_MARKER):
        return
    os.makedirs(os.path.dirname(MACOS_AUTOSTART_MARKER), exist_ok=True)
    ok = set_autostart(True)
    try:
        with open(MACOS_AUTOSTART_MARKER, "w", encoding="utf-8") as f:
            f.write("1\n")
    except Exception:
        pass
    if not ok and parent is not None:
        box = QMessageBox(parent)
        box.setWindowTitle("Start UnMusic on Login")
        box.setText("Add UnMusic to macOS Login Items so it starts automatically after reboot.")
        open_btn = box.addButton("Open Login Items", QMessageBox.AcceptRole)
        box.addButton("Later", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() == open_btn:
            subprocess.Popen(
                ["open", "x-apple.systempreferences:com.apple.LoginItems-Settings.extension"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )


class EngineSignals(QObject):
    progress = Signal(str, float)
    ready = Signal(bool)
    status = Signal(str)
    driver_missing = Signal(str)
    update_available = Signal(str)
    error = Signal(str)


class UnMusicWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("UnMusic")
        self.setMinimumSize(340, 460)
        self.resize(480, 600)

        icon_png = os.path.join(ICONS_DIR, "unmusic.png")
        if os.path.exists(icon_png):
            self.setWindowIcon(QIcon(icon_png))

        self.dark_mode = False
        self.active = False
        self.engine_ready = False
        self.has_gpu = False
        self.latency_sec = None
        self.selected_device = "auto"
        self.venv_python = None
        self.engine_proc = None
        self.missing_driver = None

        self.signals = EngineSignals()
        self.signals.progress.connect(self._on_progress)
        self.signals.ready.connect(self._on_ready)
        self.signals.status.connect(self._on_status)
        self.signals.driver_missing.connect(self._on_driver_missing)
        self.signals.update_available.connect(self._on_update_available)
        self.signals.error.connect(self._on_error)

        self._build_ui()
        self._build_tray()
        self._apply_theme()

        for seq, handler in (
            (QKeySequence(Qt.Key_Space), self._toggle_active),
            (QKeySequence("Alt+U"), self._toggle_active),
            (QKeySequence("T"), self._toggle_tone_filter),
        ):
            sc = QShortcut(seq, self, handler)
            sc.setContext(Qt.WindowShortcut)

        self.global_hotkey = GlobalHotkeyManager(QApplication.instance(), self._toggle_active)
        self.global_hotkey.register()

        threading.Thread(target=self._init_runtime_and_engine, daemon=True).start()

    def _build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)

        layout = QVBoxLayout(root)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(14)

        # Top header bar
        header = QHBoxLayout()
        header.setSpacing(8)

        self.status_pill = QLabel("Starting...")
        self.status_pill.setObjectName("statusPill")
        header.addWidget(self.status_pill)

        header.addStretch()

        logo_lbl = QLabel()
        icon_png = os.path.join(ICONS_DIR, "unmusic.png")
        if os.path.exists(icon_png):
            pix = QPixmap(icon_png).scaled(22, 22, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            logo_lbl.setPixmap(pix)
            header.addWidget(logo_lbl)

        title_lbl = QLabel("UnMusic")
        title_lbl.setObjectName("title")
        header.addWidget(title_lbl)

        header.addStretch()

        self.theme_btn = QPushButton("◐")
        self.theme_btn.setObjectName("themeBtn")
        self.theme_btn.setFocusPolicy(Qt.NoFocus)
        self.theme_btn.setToolTip("Switch Light / Dark theme")
        self.theme_btn.clicked.connect(self._toggle_theme)
        header.addWidget(self.theme_btn)

        layout.addLayout(header)

        # Optional missing audio driver banner (VB-Cable on Windows / BlackHole on macOS)
        self.driver_banner = QFrame()
        self.driver_banner.setObjectName("banner")
        db_lay = QVBoxLayout(self.driver_banner)
        db_lay.setContentsMargins(12, 10, 12, 10)
        db_lay.setSpacing(8)
        self.driver_msg = QLabel("")
        self.driver_msg.setWordWrap(True)
        self.driver_msg.setObjectName("sectionLabel")
        db_lay.addWidget(self.driver_msg)

        db_btns = QHBoxLayout()
        self.driver_dl_btn = QPushButton("Install Audio Driver")
        self.driver_dl_btn.setObjectName("linkBtn")
        self.driver_dl_btn.clicked.connect(self._open_driver_download)
        db_btns.addWidget(self.driver_dl_btn)

        self.driver_retry_btn = QPushButton("Recheck")
        self.driver_retry_btn.setObjectName("segIdle")
        self.driver_retry_btn.clicked.connect(self._restart_engine)
        db_btns.addWidget(self.driver_retry_btn)
        db_lay.addLayout(db_btns)
        self.driver_banner.hide()
        layout.addWidget(self.driver_banner)

        # Optional update banner
        self.update_banner = QFrame()
        self.update_banner.setObjectName("banner")
        ub_lay = QHBoxLayout(self.update_banner)
        ub_lay.setContentsMargins(12, 8, 12, 8)
        self.update_lbl = QLabel("")
        self.update_lbl.setObjectName("sectionLabel")
        ub_lay.addWidget(self.update_lbl)
        self.update_banner.hide()
        layout.addWidget(self.update_banner)

        # First-run setup progress bar
        self.setup_box = QWidget()
        sb_lay = QVBoxLayout(self.setup_box)
        sb_lay.setContentsMargins(0, 0, 0, 0)
        sb_lay.setSpacing(6)
        self._spinner_frames = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
        self._spinner_idx = 0
        self._setup_msg = "Preparing local AI runtime..."
        self._spinner_timer = QTimer(self)
        self._spinner_timer.setInterval(120)
        self._spinner_timer.timeout.connect(self._tick_setup_spinner)
        self.setup_lbl = QLabel(self._setup_msg)
        self.setup_lbl.setObjectName("subtitle")
        self.setup_lbl.setAlignment(Qt.AlignCenter)
        self.setup_bar = QProgressBar()
        self.setup_bar.setRange(0, 100)
        self.setup_bar.setTextVisible(False)
        self.setup_bar.setFixedHeight(6)
        sb_lay.addWidget(self.setup_lbl)
        sb_lay.addWidget(self.setup_bar)
        self.setup_box.hide()
        layout.addWidget(self.setup_box)

        layout.addStretch()

        # Center Power Orb
        orb_row = QHBoxLayout()
        orb_row.addStretch()
        self.orb_btn = QPushButton("Tap to start")
        self.orb_btn.setObjectName("orbOff")
        self.orb_btn.setFixedSize(156, 156)
        self.orb_btn.setEnabled(False)
        self.orb_btn.clicked.connect(self._toggle_active)
        orb_row.addWidget(self.orb_btn)
        orb_row.addStretch()
        layout.addLayout(orb_row)

        self.subtitle_lbl = QLabel("Space to toggle")
        self.subtitle_lbl.setObjectName("subtitle")
        self.subtitle_lbl.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.subtitle_lbl)

        layout.addStretch()

        # Engine selector card (hidden completely on CPU-only PCs)
        self.engine_card = QFrame()
        self.engine_card.setObjectName("card")
        ec_lay = QHBoxLayout(self.engine_card)
        ec_lay.setContentsMargins(14, 10, 14, 10)
        ec_lbl = QLabel("Engine")
        ec_lbl.setObjectName("sectionLabel")
        ec_lay.addWidget(ec_lbl)
        ec_lay.addStretch()

        self.gpu_btn = QPushButton("GPU")
        self.gpu_btn.setObjectName("segActive")
        self.gpu_btn.clicked.connect(lambda: self._switch_device("auto"))
        self.cpu_btn = QPushButton("CPU")
        self.cpu_btn.setObjectName("segIdle")
        self.cpu_btn.clicked.connect(lambda: self._switch_device("cpu"))
        ec_lay.addWidget(self.gpu_btn)
        ec_lay.addWidget(self.cpu_btn)
        self.engine_card.hide()
        layout.addWidget(self.engine_card)

        # Sliders card
        sliders_card = QFrame()
        sliders_card.setObjectName("card")
        sc_lay = QVBoxLayout(sliders_card)
        sc_lay.setContentsMargins(14, 12, 14, 12)
        sc_lay.setSpacing(10)

        # Voice Isolation
        iso_head = QHBoxLayout()
        iso_lbl = QLabel("Voice Isolation")
        iso_lbl.setObjectName("sectionLabel")
        self.iso_val = QLabel("100%")
        self.iso_val.setObjectName("valLabel")
        iso_head.addWidget(iso_lbl)
        iso_head.addStretch()
        iso_head.addWidget(self.iso_val)
        sc_lay.addLayout(iso_head)

        self.iso_slider = QSlider(Qt.Horizontal)
        self.iso_slider.setRange(0, 100)
        self.iso_slider.setValue(100)
        self.iso_slider.valueChanged.connect(self._on_mix_changed)
        sc_lay.addWidget(self.iso_slider)

        # Volume (0% = Muted, 100% = Normal, 115% = Default Boost)
        boost_head = QHBoxLayout()
        boost_lbl = QLabel("Volume")
        boost_lbl.setObjectName("sectionLabel")
        self.boost_val = QLabel("115%")
        self.boost_val.setObjectName("valLabel")
        boost_head.addWidget(boost_lbl)
        boost_head.addStretch()
        boost_head.addWidget(self.boost_val)
        sc_lay.addLayout(boost_head)

        self.boost_slider = QSlider(Qt.Horizontal)
        self.boost_slider.setRange(0, 220)
        self.boost_slider.setValue(115)
        self.boost_slider.valueChanged.connect(self._on_gain_changed)
        sc_lay.addWidget(self.boost_slider)

        # Tone Filter (3-mode: Off / 50% / 100%)
        tone_row = QHBoxLayout()
        tone_lbl = QLabel("Tone Filter")
        tone_lbl.setObjectName("sectionLabel")
        tone_lbl.setToolTip(
            "Suppresses flutes and whistles (Min, Medium, Max). May slightly soften sustained singing notes."
        )
        tone_row.addWidget(tone_lbl)
        tone_row.addStretch()

        self.tone_mode = 0.0
        self.tone_btns = {}
        for label, val in (("Min", 0.0), ("Medium", 0.5), ("Max", 1.0)):
            btn = QPushButton(label)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setObjectName("segActive" if val == 0.0 else "segIdle")
            btn.clicked.connect(lambda _c=False, v=val: self._set_tone_mode(v))
            tone_row.addWidget(btn)
            self.tone_btns[val] = btn
        sc_lay.addLayout(tone_row)

        layout.addWidget(sliders_card)

    def _build_tray(self):
        ensure_default_macos_autostart(self)
        self.tray = QSystemTrayIcon(self)
        self._update_tray_icon()

        menu = QMenu()
        self.tray_toggle_act = QAction("Turn ON", self)
        self.tray_toggle_act.triggered.connect(self._toggle_active)
        menu.addAction(self.tray_toggle_act)

        vol_menu = menu.addMenu("Volume")
        for lbl, pct in (
            ("Mute (0%)", 0),
            ("50%", 50),
            ("100%", 100),
            ("115% (Default)", 115),
            ("150%", 150),
            ("200%", 200),
        ):
            act = QAction(lbl, self)
            act.triggered.connect(lambda _checked=False, p=pct: self.boost_slider.setValue(p))
            vol_menu.addAction(act)

        menu.addSeparator()

        show_act = QAction("Show / Hide Window", self)
        show_act.triggered.connect(self._toggle_window_visibility)
        menu.addAction(show_act)

        self.tray_autostart_act = QAction("Start on Startup", self)
        self.tray_autostart_act.setCheckable(True)
        self.tray_autostart_act.setChecked(is_autostart_enabled())
        self.tray_autostart_act.toggled.connect(set_autostart)
        menu.addAction(self.tray_autostart_act)

        menu.addSeparator()

        quit_act = QAction("Quit UnMusic", self)
        quit_act.triggered.connect(self._quit_app)
        menu.addAction(quit_act)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _update_tray_icon(self):
        if IS_MACOS:
            path = os.path.join(ICONS_DIR, "unmusic-macos-template.svg")
            if os.path.exists(path):
                icon = QIcon(path)
                icon.setIsMask(True)
                self.tray.setIcon(icon)
                return
        if self.active:
            path = os.path.join(ICONS_DIR, "unmusic-on.svg")
        else:
            path = os.path.join(ICONS_DIR, "unmusic-off.svg")
        if os.path.exists(path):
            self.tray.setIcon(QIcon(path))
        elif os.path.exists(os.path.join(ICONS_DIR, "unmusic.png")):
            self.tray.setIcon(QIcon(os.path.join(ICONS_DIR, "unmusic.png")))

    def _apply_theme(self):
        self.setStyleSheet(DARK_QSS if self.dark_mode else LIGHT_QSS)

    def _toggle_theme(self):
        self.dark_mode = not self.dark_mode
        self._apply_theme()

    def _init_runtime_and_engine(self):
        try:
            py = resolve_venv_python(ROOT_DIR)
            if not py:
                self.signals.status.emit("First setup...")
                py = bootstrap_runtime(lambda msg, pct: self.signals.progress.emit(msg, pct))
            self.venv_python = py
            self._start_engine_process()

            has_upd, _cur, latest = check_minor_major_update(py)
            if has_upd and latest:
                self.signals.update_available.emit(latest)
        except Exception as exc:
            self.signals.error.emit(str(exc))

    def _start_engine_process(self):
        self._stop_engine_process()
        self.signals.status.emit("Loading AI...")

        cmd = [
            self.venv_python,
            ENGINE_SCRIPT,
            "--backend",
            "sounddevice",
            "--device",
            self.selected_device,
        ]
        kwargs = {
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.STDOUT,
            "text": True,
            "bufsize": 1,
            "env": venv_env(),
        }
        if IS_WINDOWS and hasattr(subprocess, "CREATE_NO_WINDOW"):
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

        self.engine_proc = subprocess.Popen(cmd, **kwargs)
        has_gpu = False
        self.latency_sec = None
        for line in self.engine_proc.stdout:
            line = line.strip()
            if line.startswith("GPU_AVAILABLE:"):
                has_gpu = line.endswith("1")
            elif line.startswith("AUDIO_DRIVER_MISSING:"):
                missing = line.split(":", 1)[1]
                self.signals.driver_missing.emit(missing)
                return
            elif line.startswith("LOADING_MODEL:"):
                dev = line.split(":", 1)[1].upper()
                self.signals.status.emit(f"Loading ({dev})...")
            elif line.startswith("LATENCY_SEC:"):
                try:
                    self.latency_sec = float(line.split(":", 1)[1].strip())
                except ValueError:
                    self.latency_sec = None
            elif line == "READY":
                self.signals.ready.emit(has_gpu)
                break

    def _stop_engine_process(self):
        if self.engine_proc and self.engine_proc.poll() is None:
            try:
                self.engine_proc.stdin.write("QUIT\n")
                self.engine_proc.stdin.flush()
                self.engine_proc.wait(timeout=2.0)
            except Exception:
                try:
                    self.engine_proc.terminate()
                except Exception:
                    pass
        self.engine_proc = None

    def _send_cmd(self, cmd):
        if self.engine_proc and self.engine_proc.poll() is None:
            try:
                self.engine_proc.stdin.write(cmd + "\n")
                self.engine_proc.stdin.flush()
            except Exception:
                pass

    def _tick_setup_spinner(self):
        self._spinner_idx = (self._spinner_idx + 1) % len(self._spinner_frames)
        self.setup_lbl.setText(f"{self._spinner_frames[self._spinner_idx]} {self._setup_msg}")

    def _on_progress(self, msg, pct):
        self._setup_msg = msg
        self.setup_box.show()
        if not self._spinner_timer.isActive():
            self._spinner_timer.start()
        self.setup_lbl.setText(f"{self._spinner_frames[self._spinner_idx]} {self._setup_msg}")
        self.setup_bar.setValue(int(pct * 100))

    def _on_status(self, text):
        self.status_pill.setText(text)

    def _latency_label(self):
        sec = self.latency_sec
        if sec is None or sec <= 0:
            return ""
        if sec < 1.0:
            val = round(sec, 1)
            return "~1s" if val >= 1.0 else f"~{val:.1f}s"
        val = round(sec * 2) / 2
        return f"~{int(val)}s" if val == int(val) else f"~{val:.1f}s"

    def _subtitle_with_latency(self, base_text):
        lat = self._latency_label()
        return f"{base_text} · {lat} delay" if lat else base_text

    def _on_ready(self, has_gpu):
        self._spinner_timer.stop()
        self.setup_box.hide()
        self.driver_banner.hide()
        self.has_gpu = has_gpu
        self.engine_ready = True
        self.orb_btn.setEnabled(True)

        if has_gpu:
            self.engine_card.show()
            mode = "CPU" if self.selected_device == "cpu" else "GPU"
            self.status_pill.setText(f"Ready · {mode}")
        else:
            self.engine_card.hide()
            self.status_pill.setText("Ready")
        self.subtitle_lbl.setText(self._subtitle_with_latency("Space to toggle"))

        self._on_mix_changed(self.iso_slider.value())
        self._on_gain_changed(self.boost_slider.value())
        self._send_cmd(f"TONE:{self.tone_mode:.2f}")

    def _on_driver_missing(self, driver_code):
        self._spinner_timer.stop()
        self.setup_box.hide()
        self.missing_driver = driver_code
        self.engine_ready = False
        self.orb_btn.setEnabled(False)
        self.status_pill.setText("Audio setup needed")
        if driver_code == "VBCABLE":
            self.driver_msg.setText(
                "One-time setup: Install free VB-Cable so UnMusic can capture system audio, "
                "then set Windows output to CABLE Input."
            )
            self.driver_dl_btn.setText("Download VB-Cable")
        else:
            self.driver_msg.setText(
                "One-time setup: Install free BlackHole 2ch so UnMusic can capture system audio, "
                "then set macOS Sound Output to BlackHole 2ch."
            )
            self.driver_dl_btn.setText("Download BlackHole 2ch")
        self.driver_banner.show()

    def _open_driver_download(self):
        if self.missing_driver == "VBCABLE":
            webbrowser.open("https://vb-audio.com/Cable/")
        else:
            webbrowser.open("https://existential.audio/blackhole/")

    def _on_update_available(self, _latest):
        self.update_lbl.setText("An update is available")
        self.update_banner.show()

    def _on_error(self, _err):
        self._spinner_timer.stop()
        self.setup_box.hide()
        self.status_pill.setText("No internet")
        self.subtitle_lbl.setText("Connect to the internet and reopen UnMusic.")

    def _toggle_active(self):
        if not self.engine_ready:
            return
        self.active = not self.active
        self._send_cmd("ON" if self.active else "OFF")
        if self.active:
            self.orb_btn.setText("Voice only")
            self.orb_btn.setObjectName("orbOn")
            self.subtitle_lbl.setText(self._subtitle_with_latency("Instruments removed"))
            self.tray_toggle_act.setText("Turn OFF")
            self.tray.showMessage("UnMusic ON", "Pure voice active", self.tray.icon(), 1800)
        else:
            self.orb_btn.setText("Tap to start")
            self.orb_btn.setObjectName("orbOff")
            self.subtitle_lbl.setText(self._subtitle_with_latency("Space to toggle"))
            self.tray_toggle_act.setText("Turn ON")
            self.tray.showMessage("UnMusic OFF", "Normal audio restored", self.tray.icon(), 1800)
        self._apply_theme()
        self._update_tray_icon()

    def _switch_device(self, dev):
        if dev == self.selected_device:
            return
        self.selected_device = dev
        self.gpu_btn.setObjectName("segActive" if dev == "auto" else "segIdle")
        self.cpu_btn.setObjectName("segActive" if dev == "cpu" else "segIdle")
        self._apply_theme()
        self._restart_engine()

    def _restart_engine(self):
        self.active = False
        self.engine_ready = False
        self.orb_btn.setEnabled(False)
        self.orb_btn.setText("Tap to start")
        self.orb_btn.setObjectName("orbOff")
        self._apply_theme()
        self._update_tray_icon()
        threading.Thread(target=self._start_engine_process, daemon=True).start()

    def _on_mix_changed(self, value):
        self.iso_val.setText(f"{value}%")
        self._send_cmd(f"MIX:{value / 100.0:.2f}")

    def _on_gain_changed(self, value):
        gain = value / 100.0
        self.boost_val.setText("Muted" if value == 0 else f"{value}%")
        self._send_cmd(f"GAIN:{gain:.2f}")

    def _set_tone_mode(self, val):
        self.tone_mode = val
        for v, btn in self.tone_btns.items():
            btn.setObjectName("segActive" if v == val else "segIdle")
        self._apply_theme()
        self._send_cmd(f"TONE:{val:.2f}")

    def _toggle_tone_filter(self):
        order = (0.0, 0.5, 1.0)
        nxt = order[(order.index(self.tone_mode) + 1) % len(order)]
        self._set_tone_mode(nxt)

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self._toggle_window_visibility()

    def _toggle_window_visibility(self):
        if self.isVisible():
            self.hide()
        else:
            self._show_window()

    def _show_window(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        event.ignore()
        self.hide()

    def _quit_app(self):
        self.global_hotkey.unregister()
        self._stop_engine_process()
        self.tray.hide()
        QApplication.quit()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("UnMusic")
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)
    win = UnMusicWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
