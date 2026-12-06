#!/usr/bin/env python3
"""
UnMusic - OS Audio I/O Backends:
  - PipeWire (Linux): virtual null sink "UnMusic (AI)" + pw-cat record/playback
  - sounddevice (Windows / macOS): VB-Cable / BlackHole 2ch -> real speakers
"""

import platform
import queue
import re
import subprocess
import threading
import time

import numpy as np

from audio_dsp import BYTES_PER_FRAME, CHANNELS, SR

IS_LINUX = platform.system() == "Linux"
IS_WINDOWS = platform.system() == "Windows"
VIRTUAL_OUT_KEYWORDS = ("cable input", "vb-audio", "blackhole", "unmusic")
_PW_CAT_RAW_ARGS = None


def _pw_cat_raw_args():
    """Return ['--raw'] when pw-cat supports raw mode (PipeWire >= 1.2), else []."""
    global _PW_CAT_RAW_ARGS
    if _PW_CAT_RAW_ARGS is None:
        try:
            res = subprocess.run(
                ["pw-cat", "--help"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            help_text = (res.stdout or "") + "\n" + (res.stderr or "")
            _PW_CAT_RAW_ARGS = ["--raw"] if "--raw" in help_text else []
        except Exception:
            _PW_CAT_RAW_ARGS = []
    return list(_PW_CAT_RAW_ARGS)


def find_unmusic_sink_id():
    res = subprocess.run(["wpctl", "status"], capture_output=True, text=True, check=False)
    for line in res.stdout.splitlines():
        if "UnMusic (AI)" in line:
            m = re.search(r"(\d+)\.\s+UnMusic \(AI\)", line)
            if m:
                return m.group(1)
    return None


def find_sink_id_by_name(node_name):
    if not node_name:
        return None
    res = subprocess.run(["wpctl", "status"], capture_output=True, text=True, check=False)
    in_audio = False
    in_sinks = False
    candidate_ids = []
    for line in res.stdout.splitlines():
        if re.match(r"^Audio\b", line):
            in_audio = True
            continue
        if in_audio and re.match(r"^(Video|Settings)\b", line):
            break
        if in_audio and "Sinks:" in line:
            in_sinks = True
            continue
        if in_sinks and ("Sources:" in line or "Filters:" in line or "Streams:" in line):
            in_sinks = False
            continue
        if in_sinks:
            m = re.search(r"(\d+)\.\s+", line)
            if m:
                candidate_ids.append(m.group(1))
    for sid in candidate_ids:
        insp = subprocess.run(["wpctl", "inspect", sid], capture_output=True, text=True, check=False)
        if f'node.name = "{node_name}"' in insp.stdout:
            return sid
    return None


def _get_wpctl_volume(sink_id):
    res = subprocess.run(["wpctl", "get-volume", sink_id], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return None
    m = re.search(r"Volume:\s*([0-9.]+)", res.stdout)
    if not m:
        return None
    muted = "[MUTED]" in res.stdout
    return m.group(1), muted


def _set_wpctl_volume(sink_id, vol_str, muted):
    subprocess.run(
        ["wpctl", "set-volume", sink_id, vol_str],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    subprocess.run(
        ["wpctl", "set-mute", sink_id, "1" if muted else "0"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def destroy_unmusic_sinks():
    if not IS_LINUX:
        return
    while True:
        sid = find_unmusic_sink_id()
        if not sid:
            break
        subprocess.run(
            ["pw-cli", "destroy", sid],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        time.sleep(0.05)


def _read_exact(stream, nbytes):
    chunks = []
    remaining = nbytes
    while remaining > 0:
        data = stream.read(remaining)
        if not data:
            return b""
        chunks.append(data)
        remaining -= len(data)
    return b"".join(chunks)


def find_sounddevice_pair(sd, input_hint=None, output_hint=None):
    """Locate virtual loopback input (VB-Cable / BlackHole) and real hardware output."""
    devices = sd.query_devices()

    in_idx = None
    if input_hint:
        for i, d in enumerate(devices):
            if d["max_input_channels"] >= 2 and input_hint.lower() in d["name"].lower():
                in_idx = i
                break
    else:
        wanted = ("cable output",) if IS_WINDOWS else ("blackhole 2ch", "blackhole")
        for kw in wanted:
            for i, d in enumerate(devices):
                if d["max_input_channels"] >= 2 and kw in d["name"].lower():
                    in_idx = i
                    break
            if in_idx is not None:
                break

    if in_idx is None:
        return None, None, None, None

    out_idx = None
    if output_hint:
        for i, d in enumerate(devices):
            if d["max_output_channels"] >= 2 and output_hint.lower() in d["name"].lower():
                out_idx = i
                break
    else:
        default_out = sd.default.device[1]
        if (
            default_out is not None
            and 0 <= default_out < len(devices)
            and devices[default_out]["max_output_channels"] >= 2
            and not any(k in devices[default_out]["name"].lower() for k in VIRTUAL_OUT_KEYWORDS)
        ):
            out_idx = default_out
        else:
            for i, d in enumerate(devices):
                if d["max_output_channels"] >= 2 and not any(
                    k in d["name"].lower() for k in VIRTUAL_OUT_KEYWORDS
                ):
                    out_idx = i
                    break

    if out_idx is None:
        return in_idx, None, devices[in_idx]["name"], None
    return in_idx, out_idx, devices[in_idx]["name"], devices[out_idx]["name"]


class PipeWireBackend:
    """Linux PipeWire virtual sink + pw-cat capture and playback (active only while ON)."""

    def __init__(self, target_sink, micro, audio_q, active_event, stop_event):
        self.target_sink = target_sink
        self.micro = micro
        self.audio_q = audio_q
        self.active_event = active_event
        self.stop_event = stop_event
        self._lock = threading.Lock()
        self.procs = []
        self.rec_proc = None
        self.play_proc = None
        self.sink_id = None
        self._session_id = 0

    def start(self):
        # Clean up any stale virtual sinks left over from a previous crash,
        # but do NOT create unmusic_sink until the user turns UnMusic ON.
        destroy_unmusic_sinks()

    def activate(self, target_sink=None):
        """Create UnMusic (AI) sink and start fresh pw-cat record/playback streams."""
        with self._lock:
            self._stop_streams_locked()
            if target_sink:
                self.target_sink = target_sink
            self._session_id += 1
            session_id = self._session_id

            destroy_unmusic_sinks()
            subprocess.run(
                [
                    "pw-cli", "create-node", "adapter",
                    '{ factory.name=support.null-audio-sink node.name=unmusic_sink '
                    'node.description="UnMusic (AI)" media.class=Audio/Sink '
                    'object.linger=true audio.position=[FL FR] }',
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )

            sid = None
            for _ in range(30):
                sid = find_unmusic_sink_id()
                if sid:
                    break
                time.sleep(0.05)

            if not sid:
                return None

            self.sink_id = sid
            hw_sid = find_sink_id_by_name(self.target_sink)
            init_vol = _get_wpctl_volume(hw_sid) if hw_sid else None
            if init_vol:
                _set_wpctl_volume(sid, init_vol[0], init_vol[1])
            else:
                _set_wpctl_volume(sid, "1.0", False)

            raw_args = _pw_cat_raw_args()

            rec_proc = subprocess.Popen(
                [
                    "pw-cat", "--record", *raw_args,
                    "--target", "unmusic_sink",
                    "-P", "stream.capture.sink=true",
                    "-P", "node.dont-reconnect=true",
                    "--rate", str(SR),
                    "--channels", str(CHANNELS),
                    "--format", "f32",
                    "--latency", "20ms",
                    "-",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )

            play_proc = subprocess.Popen(
                [
                    "pw-cat", "--playback", *raw_args,
                    "--target", self.target_sink,
                    "-P", f"target.object={self.target_sink}",
                    "-P", "node.dont-reconnect=true",
                    "--rate", str(SR),
                    "--channels", str(CHANNELS),
                    "--format", "f32",
                    "--latency", "120ms",
                    "-",
                ],
                stdin=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )

            self.rec_proc = rec_proc
            self.play_proc = play_proc
            self.procs = [rec_proc, play_proc]

            time.sleep(0.05)
            if rec_proc.poll() is not None or play_proc.poll() is not None:
                self._stop_streams_locked()
                return None

            micro_bytes = self.micro * BYTES_PER_FRAME

            def reader_loop():
                while not self.stop_event.is_set() and self._session_id == session_id:
                    raw = _read_exact(rec_proc.stdout, micro_bytes)
                    if not raw:
                        break
                    if not self.active_event.is_set():
                        continue
                    block = np.frombuffer(raw, dtype=np.float32).reshape(self.micro, CHANNELS).T.copy()
                    if self.audio_q.full():
                        try:
                            self.audio_q.get_nowait()
                        except queue.Empty:
                            pass
                    self.audio_q.put(block)

            threading.Thread(target=reader_loop, daemon=True).start()

            if hw_sid:
                def volume_sync_loop():
                    last_state = _get_wpctl_volume(sid)
                    while not self.stop_event.is_set() and self._session_id == session_id:
                        time.sleep(0.15)
                        cur = _get_wpctl_volume(sid)
                        if cur is None:
                            break
                        if cur != last_state:
                            _set_wpctl_volume(hw_sid, cur[0], cur[1])
                            last_state = cur

                threading.Thread(target=volume_sync_loop, daemon=True).start()

            return sid

    def deactivate(self):
        """Stop pw-cat streams and destroy UnMusic (AI) sink so normal audio is untouched."""
        with self._lock:
            self._session_id += 1
            self._stop_streams_locked()

    def _stop_streams_locked(self):
        procs = list(self.procs)
        self.procs = []
        self.rec_proc = None
        self.play_proc = None
        self.sink_id = None
        for p in procs:
            try:
                if p.stdin:
                    p.stdin.close()
            except Exception:
                pass
            try:
                p.terminate()
            except Exception:
                pass
        for p in procs:
            try:
                p.wait(timeout=1.0)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        destroy_unmusic_sinks()

    def write(self, chunk):
        with self._lock:
            play_proc = self.play_proc
            session_id = self._session_id
        if not play_proc or play_proc.poll() is not None or not play_proc.stdin:
            return
        n_frames = chunk.shape[0]
        for start in range(0, n_frames, self.micro):
            if not self.active_event.is_set() or self._session_id != session_id:
                return
            play_proc.stdin.write(chunk[start:start + self.micro].tobytes())
        if self.active_event.is_set() and self._session_id == session_id:
            play_proc.stdin.flush()

    def close(self):
        self.deactivate()


class SoundDeviceBackend:
    """Windows / macOS WASAPI / CoreAudio backend via sounddevice."""

    def __init__(self, sd_mod, in_idx, out_idx, micro, hop, audio_q, active_event, stop_event):
        self.sd_mod = sd_mod
        self.in_idx = in_idx
        self.out_idx = out_idx
        self.micro = micro
        self.hop = hop
        self.audio_q = audio_q
        self.active_event = active_event
        self.stop_event = stop_event
        self.streams = []
        self.out_stream = None

    def start(self):
        def sd_callback(indata, _frames, _time_info, _status):
            if self.stop_event.is_set() or not self.active_event.is_set():
                return
            block = np.ascontiguousarray(indata.T, dtype=np.float32)
            if self.audio_q.full():
                try:
                    self.audio_q.get_nowait()
                except queue.Empty:
                    pass
            self.audio_q.put(block)

        in_stream = self.sd_mod.InputStream(
            device=self.in_idx,
            samplerate=SR,
            channels=CHANNELS,
            dtype="float32",
            blocksize=self.micro,
            callback=sd_callback,
        )
        self.out_stream = self.sd_mod.OutputStream(
            device=self.out_idx,
            samplerate=SR,
            channels=CHANNELS,
            dtype="float32",
            blocksize=self.hop,
        )
        in_stream.start()
        self.out_stream.start()
        self.streams = [in_stream, self.out_stream]

    def activate(self, target_sink=None):
        return "sounddevice"

    def deactivate(self):
        pass

    def write(self, chunk):
        self.out_stream.write(chunk)

    def close(self):
        for s in self.streams:
            try:
                s.stop()
                s.close()
            except Exception:
                pass
