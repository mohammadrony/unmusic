"""
Global Alt+U (Windows) / Option+U (macOS) Hotkey Manager.
Active only while UnMusic is running; automatically unregisters on quit.
"""

import ctypes
import platform

from PySide6.QtCore import QAbstractNativeEventFilter

IS_WINDOWS = platform.system() == "Windows"
IS_MACOS = platform.system() == "Darwin"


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


class GlobalHotkeyManager:
    """Registers Alt+U (Win) / Option+U (Mac) only while UnMusic runs."""

    def __init__(self, app, callback):
        self._app = app
        self._callback = callback
        self._win_filter = None
        self._mac_hotkey_ref = None
        self._mac_handler_cb = None

    def register(self):
        if IS_WINDOWS:
            try:
                MOD_ALT, VK_U = 0x0001, 0x55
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
                    kVK_ANSI_U, optionKey, hk_id, ctypes.c_void_p(target), 0, ctypes.byref(hk_ref)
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
