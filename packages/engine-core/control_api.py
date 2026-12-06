#!/usr/bin/env python3
"""
UnMusic CLI & Local IPC (Unix domain socket, zero network ports, zero external deps).
Provides `unmusic -h`, `status`, `on`, `off`, `toggle`, `set`, and `quit`.
"""

import argparse
import json
import os
import socket
import sys
import threading

SOCK_PATH = os.path.expanduser("~/.cache/unmusic.sock")
TONE_NAME_TO_VAL = {"min": 0.0, "medium": 0.5, "max": 1.0}
TONE_VAL_TO_NAME = {0.0: "min", 0.5: "medium", 1.0: "max"}


def _remove_sock():
    try:
        if os.path.exists(SOCK_PATH):
            os.unlink(SOCK_PATH)
    except OSError:
        pass


class LocalIPCServer:
    """Private per-user Unix socket server so the `unmusic` CLI can control the running app."""

    def __init__(self, handler_fn):
        self._handler_fn = handler_fn
        self._sock = None
        self._stop = threading.Event()

    def start(self):
        os.makedirs(os.path.dirname(SOCK_PATH), exist_ok=True)
        _remove_sock()
        try:
            srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            srv.bind(SOCK_PATH)
            os.chmod(SOCK_PATH, 0o600)
            srv.listen(8)
            srv.settimeout(0.5)
            self._sock = srv
        except OSError:
            return False

        def _serve():
            while not self._stop.is_set():
                try:
                    conn, _ = srv.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                threading.Thread(target=self._handle_conn, args=(conn,), daemon=True).start()

        threading.Thread(target=_serve, daemon=True).start()
        return True

    def _handle_conn(self, conn):
        try:
            conn.settimeout(5.0)
            buf = b""
            while b"\n" not in buf and len(buf) < 65536:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                buf += chunk
            line = buf.split(b"\n", 1)[0].decode("utf-8", errors="replace").strip()
            req = json.loads(line) if line else {}
            action = req.get("action", "status")
            body = req.get("params") or {}
            ok, data = self._handler_fn(action, body)
            resp = {"ok": ok, **data}
            conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))
        except Exception as exc:
            try:
                conn.sendall((json.dumps({"ok": False, "error": str(exc)}) + "\n").encode("utf-8"))
            except Exception:
                pass
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def stop(self):
        self._stop.set()
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None
        _remove_sock()


def _ipc_request(action, params=None, timeout=12.0):
    if not os.path.exists(SOCK_PATH):
        return None
    try:
        cli = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        cli.settimeout(timeout)
        cli.connect(SOCK_PATH)
        req = json.dumps({"action": action, "params": params or {}}) + "\n"
        cli.sendall(req.encode("utf-8"))
        buf = b""
        while b"\n" not in buf and len(buf) < 65536:
            chunk = cli.recv(4096)
            if not chunk:
                break
            buf += chunk
        cli.close()
        line = buf.split(b"\n", 1)[0].decode("utf-8", errors="replace").strip()
        return json.loads(line) if line else None
    except Exception:
        return None


def _print_status(data, as_json=False):
    if as_json:
        out = {k: v for k, v in data.items() if k != "ok"}
        print(json.dumps(out, indent=2))
        return
    state = "ON" if data.get("active") else ("Ready (OFF)" if data.get("ready") else "Starting")
    dev = data.get("device", "?")
    lat = data.get("latency_label", "")
    lat_part = f" ({lat} delay)" if lat else ""
    print(f"UnMusic:   {state}")
    print(f"Engine:    {dev}{lat_part}")
    print(f"Isolation: {data.get('isolation', 100)}%")
    print(f"Volume:    {data.get('volume', 115)}%")
    print(f"Tone:      {data.get('tone', 'min')}")


def build_cli_parser():
    parser = argparse.ArgumentParser(
        prog="unmusic",
        description="UnMusic: Real-time local AI vocal isolation.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  unmusic                                   Launch the desktop app\n"
            "  unmusic status                            Show current status and latency\n"
            "  unmusic status --json                     Machine-readable status for scripts\n"
            "  unmusic on | off | toggle                 Control vocal isolation\n"
            "  unmusic set --device gpu --volume 120     Switch engine and adjust volume\n"
            "  unmusic set --isolation 100 --tone max    Adjust isolation and tone filter\n"
            "  unmusic quit                              Quit the running app\n"
        ),
    )
    parser.add_argument("--device", default="auto", choices=("auto", "cuda", "gpu", "mps", "cpu"), help="Engine device when launching the app")
    parser.add_argument("--minimized", action="store_true", help="Launch hidden in the system tray")
    parser.add_argument("--toggle", action="store_true", help="Toggle a running UnMusic instance ON/OFF")

    sub = parser.add_subparsers(dest="command", metavar="<command>")

    p_status = sub.add_parser("status", help="Show running UnMusic state, engine, and latency")
    p_status.add_argument("--json", action="store_true", help="Output JSON for scripts and automation")

    p_on = sub.add_parser("on", help="Turn vocal isolation ON")
    p_on.add_argument("--json", action="store_true", help="Output JSON")

    p_off = sub.add_parser("off", help="Turn vocal isolation OFF")
    p_off.add_argument("--json", action="store_true", help="Output JSON")

    p_toggle = sub.add_parser("toggle", help="Toggle vocal isolation ON/OFF")
    p_toggle.add_argument("--json", action="store_true", help="Output JSON")

    p_set = sub.add_parser("set", help="Change live settings (device, isolation, volume, tone)")
    p_set.add_argument("--device", choices=("gpu", "cuda", "cpu"), help="Switch AI engine (gpu or cpu)")
    p_set.add_argument("--isolation", type=int, metavar="0-100", help="Voice isolation percentage (0 to 100)")
    p_set.add_argument("--volume", type=int, metavar="0-220", help="Voice volume percentage (0 to 220)")
    p_set.add_argument("--tone", choices=("min", "medium", "max"), help="Tone filter level (min, medium, max)")
    p_set.add_argument("--json", action="store_true", help="Output JSON")

    sub.add_parser("quit", help="Cleanly quit the running UnMusic app")
    return parser


def run_cli_command(args):
    """Execute a CLI subcommand against the running app via local IPC. Returns exit code."""
    cmd = args.command
    as_json = getattr(args, "json", False)

    if cmd == "status":
        data = _ipc_request("status", timeout=3.0)
    elif cmd in ("on", "off", "toggle"):
        data = _ipc_request(cmd, timeout=12.0)
    elif cmd == "quit":
        data = _ipc_request("quit", timeout=5.0)
        if data is None:
            print("UnMusic is not running.", file=sys.stderr)
            return 1
        print("UnMusic stopped.")
        return 0
    elif cmd == "set":
        params = {}
        if args.device is not None:
            params["device"] = "cuda" if args.device == "gpu" else args.device
        if args.isolation is not None:
            if not (0 <= args.isolation <= 100):
                print("Error: --isolation must be between 0 and 100.", file=sys.stderr)
                return 2
            params["isolation"] = args.isolation
        if args.volume is not None:
            if not (0 <= args.volume <= 220):
                print("Error: --volume must be between 0 and 220.", file=sys.stderr)
                return 2
            params["volume"] = args.volume
        if args.tone is not None:
            params["tone"] = args.tone
        if not params:
            print("Nothing to change. Run 'unmusic set -h' for options.", file=sys.stderr)
            return 2
        data = _ipc_request("set", params=params, timeout=15.0)
    else:
        return 2

    if data is None:
        if as_json:
            print(json.dumps({"running": False, "error": "UnMusic is not running"}))
        else:
            print("UnMusic is not running. Start it with: unmusic &", file=sys.stderr)
        return 1

    if not data.get("ok", True):
        if as_json:
            print(json.dumps({k: v for k, v in data.items() if k != "ok"}))
        else:
            print(f"Error: {data.get('error', 'Request failed')}", file=sys.stderr)
        return 1

    _print_status(data, as_json=as_json)
    return 0
