#!/usr/bin/env python3
"""
UnMusic v1.0.0 - Native Desktop App for Windows and macOS (PySide6 / Qt6).
Shares the exact AI engine and bootstrapper in packages/engine-core/.
"""

__version__ = "1.0.0"

import ctypes
import os
import platform
import subprocess
import sys
import threading
import webbrowser

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Qt, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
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

from bootstrap import bootstrap_runtime, check_minor_major_update, resolve_venv_python  # noqa: E402


LIGHT_QSS = """
QMainWindow, QWidget#root {
    background-color: #f6f4ef;
    color: #162621;
    font-family: -apple-system, "SF Pro Text", "Segoe UI", sans-serif;
}
QLabel#title {
    font-size: 15px;
    font-weight: 700;
    color: #0d6b50;
}
QLabel#statusPill {
    font-size: 11px;
    font-weight: 600;
    color: #0d6b50;
    background-color: #eae5da;
    border: 1px solid #0d6b50;
    border-radius: 12px;
    padding: 4px 10px;
}
QPushButton#themeBtn {
    background-color: #eae5da;
    color: #162621;
    border: 1px solid #d5cfc2;
    border-radius: 12px;
    font-size: 13px;
    min-width: 28px;
    max-width: 28px;
    min-height: 24px;
    max-height: 24px;
}
QPushButton#orbOff {
    background-color: #ebe6db;
    color: #0d6b50;
    border: 2px solid #0d6b50;
    border-radius: 78px;
    font-size: 15px;
    font-weight: 700;
}
QPushButton#orbOff:hover {
    background-color: #e2dcd0;
}
QPushButton#orbOn {
    background-color: #0d6b50;
    color: #ffffff;
    border: 2px solid #0a523d;
    border-radius: 78px;
    font-size: 15px;
    font-weight: 700;
}
QLabel#subtitle {
    color: #5d6d66;
    font-size: 12px;
}
QFrame#card {
    background-color: #efece4;
    border: 1px solid #dfd9cb;
    border-radius: 14px;
}
QLabel#sectionLabel {
    color: #3d4f48;
    font-size: 12px;
    font-weight: 600;
}
QLabel#valLabel {
    color: #0d6b50;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#segActive {
    background-color: #0d6b50;
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 5px 14px;
    font-weight: 600;
    font-size: 12px;
}
QPushButton#segIdle {
    background-color: transparent;
    color: #4f615a;
    border: 1px solid #d5cfc2;
    border-radius: 8px;
    padding: 5px 14px;
    font-weight: 600;
    font-size: 12px;
}
QFrame#banner {
    background-color: #e8f3ee;
    border: 1px solid #b8d9ca;
    border-radius: 12px;
}
QPushButton#linkBtn {
    background-color: #0d6b50;
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
}
"""

DARK_QSS = """
QMainWindow, QWidget#root {
    background-color: #071310;
    color: #f0f5f2;
    font-family: -apple-system, "SF Pro Text", "Segoe UI", sans-serif;
}
QLabel#title {
    font-size: 15px;
    font-weight: 700;
    color: #d4af37;
}
QLabel#statusPill {
    font-size: 11px;
    font-weight: 600;
    color: #d4af37;
    background-color: #0f241e;
    border: 1px solid #d4af37;
    border-radius: 12px;
    padding: 4px 10px;
}
QPushButton#themeBtn {
    background-color: #0f241e;
    color: #d4af37;
    border: 1px solid #1e3d33;
    border-radius: 12px;
    font-size: 13px;
    min-width: 28px;
    max-width: 28px;
    min-height: 24px;
    max-height: 24px;
}
QPushButton#orbOff {
    background-color: #0d211b;
    color: #d4af37;
    border: 2px solid #d4af37;
    border-radius: 78px;
    font-size: 15px;
    font-weight: 700;
}
QPushButton#orbOff:hover {
    background-color: #132e26;
}
QPushButton#orbOn {
    background-color: #0d6b50;
    color: #ffffff;
    border: 2px solid #d4af37;
    border-radius: 78px;
    font-size: 15px;
    font-weight: 700;
}
QLabel#subtitle {
    color: #8aa097;
    font-size: 12px;
}
QFrame#card {
    background-color: #0d1f1a;
    border: 1px solid #1a352c;
    border-radius: 14px;
}
QLabel#sectionLabel {
    color: #b7c9c1;
    font-size: 12px;
    font-weight: 600;
}
QLabel#valLabel {
    color: #d4af37;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#segActive {
    background-color: #d4af37;
    color: #071310;
    border: none;
    border-radius: 8px;
    padding: 5px 14px;
    font-weight: 700;
    font-size: 12px;
}
QPushButton#segIdle {
    background-color: transparent;
    color: #8aa097;
    border: 1px solid #1f3c32;
    border-radius: 8px;
    padding: 5px 14px;
    font-weight: 600;
    font-size: 12px;
}
QFrame#banner {
    background-color: #10261f;
    border: 1px solid #2b5446;
    border-radius: 12px;
}
QPushButton#linkBtn {
    background-color: #d4af37;
    color: #071310;
    border: none;
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 700;
}
"""


class _WinHotkeyFilter(QAbstractNativeEventFilter):
    """Catches Windows WM_HOTKEY (Alt+U) globally while UnMusic is running."""

    WM_HOTKEY = 0x0312
    HOTKEY_ID = 0x554D  # 'UM'

    def __init__(self, callback):
        super().__init__()
        self._callback = callback

    def nativeEventFilter(self, event_type, message):
        try:
            if event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                class _MSG(ctypes.Structure):
                    _fields_ = [
                        ("hwnd", ctypes.c_void_p),
                        ("message", ctypes.c_uint),
                        ("wParam", ctypes.c_size_t),
                        ("lParam", ctypes.c_ssize_t),
                        ("time", ctypes.c_uint),
                        ("pt_x", ctypes.c_long),
                        ("pt_y", ctypes.c_long),
                    ]
                msg = _MSG.from_address(int(message))
                if msg.message == self.WM_HOTKEY and msg.wParam == self.HOTKEY_ID:
                    self._callback()
                    return True, 0
        except Exception:
            pass
        return False, 0


class _GlobalHotkeyManager:
    """
    Registers global Alt+U (Windows) / Option+U (macOS) ONLY while UnMusic is running.
    Automatically unregisters on quit so normal OS/app shortcuts apply.
    """

    def __init__(self, app, callback):
        self._app = app
        self._callback = callback
        self._win_filter = None
        self._mac_hotkey_ref = None
        self._mac_handler_cb = None

    def register(self):
        if IS_WINDOWS:
            try:
                MOD_ALT = 0x0001
                VK_U = 0x55
                if ctypes.windll.user32.RegisterHotKey(None, _WinHotkeyFilter.HOTKEY_ID, MOD_ALT, VK_U):
                    self._win_filter = _WinHotkeyFilter(self._callback)
                    self._app.installNativeEventFilter(self._win_filter)
            except Exception:
                pass
        elif IS_MACOS:
            try:
                carbon = ctypes.cdll.LoadLibrary(
                    "/System/Library/Frameworks/Carbon.framework/Carbon"
                )
                kEventClassKeyboard = 0x6B657962  # 'keyb'
                kEventHotKeyPressed = 5
                optionKey = 0x0800
                kVK_ANSI_U = 0x20

                class _EventTypeSpec(ctypes.Structure):
                    _fields_ = [("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32)]

                class _EventHotKeyID(ctypes.Structure):
                    _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]

                HANDLER = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)

                def _on_mac_hotkey(_next_handler, _event, _user_data):
                    self._callback()
                    return 0

                self._mac_handler_cb = HANDLER(_on_mac_hotkey)
                spec = _EventTypeSpec(kEventClassKeyboard, kEventHotKeyPressed)
                carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
                target = carbon.GetApplicationEventTarget()
                carbon.InstallEventHandler(
                    ctypes.c_void_p(target),
                    self._mac_handler_cb,
                    1,
                    ctypes.byref(spec),
                    None,
                    None,
                )
                hk_id = _EventHotKeyID(0x554D5343, 1)  # 'UMSC'
                hk_ref = ctypes.c_void_p()
                res = carbon.RegisterEventHotKey(
                    kVK_ANSI_U,
                    optionKey,
                    hk_id,
                    ctypes.c_void_p(target),
                    0,
                    ctypes.byref(hk_ref),
                )
                if res == 0:
                    self._mac_hotkey_ref = (carbon, hk_ref)
            except Exception:
                pass

    def unregister(self):
        if IS_WINDOWS and self._win_filter:
            try:
                ctypes.windll.user32.UnregisterHotKey(None, _WinHotkeyFilter.HOTKEY_ID)
                self._app.removeNativeEventFilter(self._win_filter)
            except Exception:
                pass
            self._win_filter = None
        elif IS_MACOS and self._mac_hotkey_ref:
            try:
                carbon, hk_ref = self._mac_hotkey_ref
                carbon.UnregisterEventHotKey(hk_ref)
            except Exception:
                pass
            self._mac_hotkey_ref = None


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
        self.setWindowTitle(f"UnMusic")
        self.setFixedSize(360, 535)

        icon_png = os.path.join(ICONS_DIR, "unmusic.png")
        if os.path.exists(icon_png):
            self.setWindowIcon(QIcon(icon_png))

        self.dark_mode = False
        self.active = False
        self.engine_ready = False
        self.has_gpu = False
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

        self.global_hotkey = _GlobalHotkeyManager(QApplication.instance(), self._toggle_active)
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
        self.setup_lbl = QLabel("Preparing local AI runtime...")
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

        # Voice Boost
        boost_head = QHBoxLayout()
        boost_lbl = QLabel("Voice Boost")
        boost_lbl.setObjectName("sectionLabel")
        self.boost_val = QLabel("1.15x")
        self.boost_val.setObjectName("valLabel")
        boost_head.addWidget(boost_lbl)
        boost_head.addStretch()
        boost_head.addWidget(self.boost_val)
        sc_lay.addLayout(boost_head)

        self.boost_slider = QSlider(Qt.Horizontal)
        self.boost_slider.setRange(80, 240)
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
        self.tray = QSystemTrayIcon(self)
        self._update_tray_icon()

        menu = QMenu()
        self.tray_toggle_act = QAction("Turn ON", self)
        self.tray_toggle_act.triggered.connect(self._toggle_active)
        menu.addAction(self.tray_toggle_act)

        show_act = QAction("Show Window", self)
        show_act.triggered.connect(self._show_window)
        menu.addAction(show_act)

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
        }
        if IS_WINDOWS and hasattr(subprocess, "CREATE_NO_WINDOW"):
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

        self.engine_proc = subprocess.Popen(cmd, **kwargs)
        has_gpu = False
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

    def _on_progress(self, msg, pct):
        self.setup_box.show()
        self.setup_lbl.setText(msg)
        self.setup_bar.setValue(int(pct * 100))

    def _on_status(self, text):
        self.status_pill.setText(text)

    def _on_ready(self, has_gpu):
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

        self._on_mix_changed(self.iso_slider.value())
        self._on_gain_changed(self.boost_slider.value())
        self._send_cmd(f"TONE:{self.tone_mode:.2f}")

    def _on_driver_missing(self, driver_code):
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

    def _on_update_available(self, latest):
        self.update_lbl.setText(f"AI engine update available (torchaudio {latest})")
        self.update_banner.show()

    def _on_error(self, err):
        self.status_pill.setText("Setup error")
        self.subtitle_lbl.setText(err[:60])

    def _toggle_active(self):
        if not self.engine_ready:
            return
        self.active = not self.active
        self._send_cmd("ON" if self.active else "OFF")
        if self.active:
            self.orb_btn.setText("Voice only")
            self.orb_btn.setObjectName("orbOn")
            self.subtitle_lbl.setText("Instruments removed")
            self.tray_toggle_act.setText("Turn OFF")
            self.tray.showMessage("UnMusic ON", "Pure voice active", self.tray.icon(), 1800)
        else:
            self.orb_btn.setText("Tap to start")
            self.orb_btn.setObjectName("orbOff")
            self.subtitle_lbl.setText("Space to toggle")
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
        self.boost_val.setText(f"{gain:.2f}x")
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
