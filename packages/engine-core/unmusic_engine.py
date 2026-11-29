#!/usr/bin/env python3
"""
UnMusic - Real-Time Local AI Vocal Isolation Engine (Linux, Windows, macOS).
Uses Meta's open-source Hybrid Demucs (HDEMUCS_HIGH_MUSDB_PLUS):
  - GPU (CUDA / MPS): full 7.8s context, 0.25s hop (~0.45s latency)
  - CPU (bfloat16):   3.5s context, 0.50s hop (~1.0s latency, 0% GPU)

Audio backends:
  - pipewire    (Linux):   creates virtual sink "UnMusic (AI)" and routes to hardware sink
  - sounddevice (Win/Mac): reads from VB-Cable (Windows) or BlackHole 2ch (macOS)
                           and outputs clean voice to real speakers/headphones
"""

import argparse
import os
import platform
import queue
import re
import signal
import subprocess
import sys
import threading
import time

import numpy as np
import torch
import torchaudio

SR = 44100
CHANNELS = 2
BYTES_PER_FRAME = CHANNELS * 4  # float32 stereo

MICRO_SEC = 0.05
MICRO = int(SR * MICRO_SEC)

GPU_CFG = (7.8, 0.30, 0.35, 0.12)  # win, hop, lookahead, xfade (350ms future context for clear voice)
CPU_CFG = (4.0, 0.50, 0.35, 0.15)  # optimized for CPU bfloat16


def transparent_limit(x, knee=0.85, ceiling=0.98):
    """100% linear below knee (zero distortion on normal speech), smooth soft-knee above."""
    mag = np.abs(x)
    over = mag > knee
    if not np.any(over):
        return x
    out = x.copy()
    headroom = ceiling - knee
    excess = (mag[over] - knee) / headroom
    limited = knee + headroom * np.tanh(excess)
    out[over] = np.sign(x[over]) * limited
    return out


_STFT_NFFT = 2048
_STFT_HOP = 512
_WHISTLE_LO = int(1100 * _STFT_NFFT / SR)  # ~1100 Hz
_WHISTLE_HI = int(4200 * _STFT_NFFT / SR)  # ~4200 Hz
_FLUTE_LO = int(340 * _STFT_NFFT / SR)     # ~340 Hz (flute/bansuri fundamental)
_FLUTE_HI = int(1200 * _STFT_NFFT / SR)    # ~1200 Hz (flute 2nd harmonic)
_CHEST_LO = int(85 * _STFT_NFFT / SR)      # ~85 Hz (human chest voice)
_CHEST_HI = int(320 * _STFT_NFFT / SR)     # ~320 Hz
_SPEECH_LO = int(100 * _STFT_NFFT / SR)    # ~100 Hz
_SPEECH_HI = int(850 * _STFT_NFFT / SR)    # ~850 Hz
_FORMANT_LO = int(1400 * _STFT_NFFT / SR)  # ~1400 Hz (human speech formants/consonants)
_FORMANT_HI = int(4000 * _STFT_NFFT / SR)  # ~4000 Hz


def suppress_whistles(wav_np, strength=1.0):
    """
    Lightweight pure-tone Hz suppressor for:
      1) High whistles (1.1 - 4.2 kHz narrowband sine peaks)
      2) Solo flutes / bansuris (340 - 1200 Hz pure 1-2 tone peaks with no speech chest/formants)
    strength in [0.0, 1.0] smoothly controls suppression depth (0.0 = bypass).
    """
    strength = max(0.0, min(1.0, float(strength)))
    if strength <= 0.01:
        return wav_np
    t = torch.from_numpy(wav_np)
    window = torch.hann_window(_STFT_NFFT, dtype=t.dtype)
    spec = torch.stft(t, n_fft=_STFT_NFFT, hop_length=_STFT_HOP, window=window, return_complex=True)
    mag = spec.abs()  # (C, F, T)
    power = mag * mag

    # 1. High-band whistle detector (1.1 - 4.2 kHz) using local frequency median
    mag_pad = torch.nn.functional.pad(mag, (0, 0, 12, 12), mode="reflect")
    local_med = mag_pad.unfold(dimension=1, size=25, step=1).median(dim=-1).values + 1e-7

    prominence = mag / local_med
    speech_rms = mag[:, _SPEECH_LO:_SPEECH_HI, :].mean(dim=1, keepdim=True) + 1e-7
    whistle_band = mag[:, _WHISTLE_LO:_WHISTLE_HI, :]
    whistle_prom = prominence[:, _WHISTLE_LO:_WHISTLE_HI, :]

    solo_whistle = (whistle_prom > 10.0) & (whistle_band > speech_rms * 1.5)
    strong_whistle = (whistle_prom > 22.0) & (whistle_band > speech_rms * 0.5)
    is_whistle = (solo_whistle | strong_whistle).float()

    w_f = is_whistle.permute(0, 2, 1).reshape(-1, 1, is_whistle.shape[1])
    w_dil = torch.nn.functional.max_pool1d(w_f, kernel_size=7, stride=1, padding=3)
    w_dil = w_dil.reshape(is_whistle.shape[0], is_whistle.shape[2], is_whistle.shape[1]).permute(0, 2, 1)

    mask = torch.ones_like(mag)
    mask[:, _WHISTLE_LO:_WHISTLE_HI, :] = 1.0 - (0.96 * strength) * w_dil

    # 2. Solo flute / bansuri detector (340 - 1200 Hz pure tonal energy with near-zero chest & formant body)
    total_pow = power.sum(dim=1, keepdim=True) + 1e-9
    flute_pow = power[:, _FLUTE_LO:_FLUTE_HI, :].sum(dim=1, keepdim=True)
    chest_pow = power[:, _CHEST_LO:_CHEST_HI, :].sum(dim=1, keepdim=True)
    formant_pow = power[:, _FORMANT_LO:_FORMANT_HI, :].sum(dim=1, keepdim=True)
    top_pow = torch.topk(power, k=16, dim=1).values.sum(dim=1, keepdim=True)

    is_solo_flute = (
        (flute_pow / total_pow > 0.78)
        & (top_pow / total_pow > 0.80)
        & (chest_pow / total_pow < 0.06)
        & (formant_pow / total_pow < 0.08)
    ).float()
    flute_gate = torch.nn.functional.avg_pool1d(
        is_solo_flute.reshape(-1, 1, is_solo_flute.shape[-1]),
        kernel_size=5,
        stride=1,
        padding=2,
    ).reshape_as(is_solo_flute)
    mask = mask * (1.0 - (0.95 * strength) * flute_gate)

    cleaned = torch.istft(spec * mask, n_fft=_STFT_NFFT, hop_length=_STFT_HOP, window=window, length=t.shape[-1])
    return cleaned.numpy()

IS_LINUX = platform.system() == "Linux"
IS_WINDOWS = platform.system() == "Windows"
IS_MACOS = platform.system() == "Darwin"


def make_fade(xfade_samples):
    t = np.linspace(0.0, np.pi, xfade_samples, dtype=np.float32)
    fade_in = 0.5 * (1.0 - np.cos(t))
    return fade_in, 1.0 - fade_in


# ---------------------------------------------------------------------------
# Linux PipeWire helpers
# ---------------------------------------------------------------------------

def find_unmusic_sink_id():
    res = subprocess.run(["wpctl", "status"], capture_output=True, text=True, check=False)
    for line in res.stdout.splitlines():
        if "UnMusic (AI)" in line:
            m = re.search(r"(\d+)\.\s+UnMusic \(AI\)", line)
            if m:
                return m.group(1)
    return None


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


def read_exact(stream, nbytes):
    chunks = []
    remaining = nbytes
    while remaining > 0:
        data = stream.read(remaining)
        if not data:
            return b""
        chunks.append(data)
        remaining -= len(data)
    return b"".join(chunks)


# ---------------------------------------------------------------------------
# Windows & macOS sounddevice (WASAPI / CoreAudio) helpers
# ---------------------------------------------------------------------------

VIRTUAL_OUT_KEYWORDS = ("cable input", "vb-audio", "blackhole", "unmusic")


def _find_sounddevice_pair(sd, input_hint=None, output_hint=None):
    """Locate the virtual loopback input (VB-Cable / BlackHole) and real hardware output."""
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


def main():
    default_backend = "pipewire" if IS_LINUX else "sounddevice"
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", default=default_backend, choices=("pipewire", "sounddevice"))
    parser.add_argument("--target-sink", default=None, help="Real PipeWire output sink node.name (Linux)")
    parser.add_argument("--input-device", default=None, help="Virtual audio input name (Win/Mac)")
    parser.add_argument("--output-device", default=None, help="Real speaker output name (Win/Mac)")
    parser.add_argument("--device", default="auto", choices=("auto", "cuda", "mps", "cpu"))
    args = parser.parse_args()

    if args.backend == "pipewire" and not args.target_sink:
        parser.error("--target-sink is required when using the pipewire backend.")

    stop_event = threading.Event()
    active_event = threading.Event()
    state_lock = threading.Lock()
    state = {"gain": 1.15, "mix": 1.0, "whistle": 0.0}
    procs = []
    sd_streams = []

    def cleanup(*_args):
        stop_event.set()
        for s in sd_streams:
            try:
                s.stop()
                s.close()
            except Exception:
                pass
        for p in procs:
            try:
                p.terminate()
            except Exception:
                pass
        for p in procs:
            try:
                p.wait(timeout=1.5)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        if args.backend == "pipewire":
            destroy_unmusic_sinks()

    signal.signal(signal.SIGINT, cleanup)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, cleanup)

    has_gpu = torch.cuda.is_available() or (
        hasattr(torch.backends, "mps") and torch.backends.mps.is_available()
    )
    print(f"GPU_AVAILABLE:{1 if has_gpu else 0}", flush=True)

    if args.device == "auto":
        if torch.cuda.is_available():
            device = torch.device("cuda")
        elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            device = torch.device("mps")
        else:
            device = torch.device("cpu")
    else:
        device = torch.device(args.device)

    if device.type == "cpu":
        torch.set_num_threads(min(12, max(4, (os.cpu_count() or 8) // 2)))
        win_sec, hop_sec, look_sec, xfade_sec = CPU_CFG
        use_cpu_bf16 = True
    else:
        win_sec, hop_sec, look_sec, xfade_sec = GPU_CFG
        use_cpu_bf16 = False

    win = int(SR * win_sec)
    hop = int(SR * hop_sec)
    lookahead = int(SR * look_sec)
    xfade = int(SR * xfade_sec)

    # Pre-check audio driver on Windows / macOS before spending time loading model
    sd_mod = None
    sd_in_idx = None
    sd_out_idx = None
    if args.backend == "sounddevice":
        import sounddevice as sd_mod

        sd_in_idx, sd_out_idx, in_name, out_name = _find_sounddevice_pair(
            sd_mod, args.input_device, args.output_device
        )
        if sd_in_idx is None:
            missing = "VBCABLE" if IS_WINDOWS else "BLACKHOLE"
            print(f"AUDIO_DRIVER_MISSING:{missing}", flush=True)
            sys.exit(2)
        if sd_out_idx is None:
            print("AUDIO_OUTPUT_MISSING", flush=True)
            sys.exit(3)
        print(f"AUDIO_DEVICES:{in_name} -> {out_name}", flush=True)

    print(f"LOADING_MODEL:{device}", flush=True)
    bundle = torchaudio.pipelines.HDEMUCS_HIGH_MUSDB_PLUS
    model = bundle.get_model().to(device).eval()

    with torch.inference_mode():
        dummy = torch.zeros((1, CHANNELS, win), device=device, dtype=torch.float32)
        if use_cpu_bf16:
            try:
                with torch.autocast("cpu", dtype=torch.bfloat16):
                    _ = model(dummy)
            except Exception:
                use_cpu_bf16 = False
                _ = model(dummy)
        else:
            _ = model(dummy)
            if device.type == "cuda":
                torch.cuda.synchronize()

    audio_q = queue.Queue(maxsize=100)
    play_proc = None
    sd_out_stream = None

    if args.backend == "pipewire":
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
        for _ in range(25):
            if find_unmusic_sink_id():
                break
            time.sleep(0.05)

        rec_proc = subprocess.Popen(
            [
                "pw-cat", "--record", "--raw",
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
        procs.append(rec_proc)

        play_proc = subprocess.Popen(
            [
                "pw-cat", "--playback", "--raw",
                "--target", args.target_sink,
                "-P", f"target.object={args.target_sink}",
                "-P", "node.dont-reconnect=true",
                "--rate", str(SR),
                "--channels", str(CHANNELS),
                "--format", "f32",
                "--latency", "200ms",
                "-",
            ],
            stdin=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        procs.append(play_proc)

        micro_bytes = MICRO * BYTES_PER_FRAME

        def reader_loop():
            try:
                while not stop_event.is_set():
                    raw = read_exact(rec_proc.stdout, micro_bytes)
                    if not raw:
                        break
                    if not active_event.is_set():
                        continue
                    block = np.frombuffer(raw, dtype=np.float32).reshape(MICRO, CHANNELS).T.copy()
                    if audio_q.full():
                        try:
                            audio_q.get_nowait()
                        except queue.Empty:
                            pass
                    audio_q.put(block)
            finally:
                stop_event.set()

        threading.Thread(target=reader_loop, daemon=True).start()
    else:
        def sd_callback(indata, frames, _time_info, _status):
            if stop_event.is_set() or not active_event.is_set():
                return
            block = np.ascontiguousarray(indata.T, dtype=np.float32)
            if audio_q.full():
                try:
                    audio_q.get_nowait()
                except queue.Empty:
                    pass
            audio_q.put(block)

        sd_in_stream = sd_mod.InputStream(
            device=sd_in_idx,
            samplerate=SR,
            channels=CHANNELS,
            dtype="float32",
            blocksize=MICRO,
            callback=sd_callback,
        )
        sd_out_stream = sd_mod.OutputStream(
            device=sd_out_idx,
            samplerate=SR,
            channels=CHANNELS,
            dtype="float32",
            blocksize=hop,
        )
        sd_in_stream.start()
        sd_out_stream.start()
        sd_streams.extend([sd_in_stream, sd_out_stream])

    def cmd_loop():
        try:
            for line in sys.stdin:
                cmd = line.strip().upper()
                if cmd == "ON":
                    active_event.set()
                elif cmd == "OFF":
                    active_event.clear()
                    while not audio_q.empty():
                        try:
                            audio_q.get_nowait()
                        except queue.Empty:
                            break
                elif cmd.startswith("GAIN:"):
                    try:
                        val = float(cmd.split(":", 1)[1])
                        with state_lock:
                            state["gain"] = max(0.5, min(3.0, val))
                    except ValueError:
                        pass
                elif cmd.startswith("MIX:"):
                    try:
                        val = float(cmd.split(":", 1)[1])
                        with state_lock:
                            state["mix"] = max(0.0, min(1.0, val))
                    except ValueError:
                        pass
                elif cmd.startswith("TONE:") or cmd.startswith("WHISTLE:"):
                    try:
                        val = float(cmd.split(":", 1)[1])
                        with state_lock:
                            state["whistle"] = max(0.0, min(1.0, val))
                    except ValueError:
                        pass
                elif cmd == "QUIT":
                    stop_event.set()
                    break
        except Exception:
            pass

    out_q = queue.Queue(maxsize=40)

    def playback_loop():
        """Dedicated writer thread that streams steady chunks with a pre-buffer cushion."""
        primed = False
        try:
            while not stop_event.is_set():
                if not active_event.is_set():
                    primed = False
                    while not out_q.empty():
                        try:
                            out_q.get_nowait()
                        except queue.Empty:
                            break
                    time.sleep(0.02)
                    continue

                if not primed:
                    # Wait for 2 full hops in queue (~600ms cushion) so PipeWire never underruns
                    if out_q.qsize() < 2:
                        time.sleep(0.01)
                        continue
                    primed = True

                try:
                    chunk = out_q.get(timeout=0.1)
                except queue.Empty:
                    continue

                if args.backend == "pipewire":
                    try:
                        # Write in smooth 50ms slices so PipeWire never sees giant bursty writes
                        n_frames = chunk.shape[0]
                        for start in range(0, n_frames, MICRO):
                            sub = chunk[start:start + MICRO]
                            play_proc.stdin.write(sub.tobytes())
                        play_proc.stdin.flush()
                    except BrokenPipeError:
                        stop_event.set()
                        break
                else:
                    sd_out_stream.write(chunk)
        except Exception:
            pass

    threading.Thread(target=cmd_loop, daemon=True).start()
    threading.Thread(target=playback_loop, daemon=True).start()

    ring = np.zeros((CHANNELS, win), dtype=np.float32)
    pending = []
    pending_samples = 0
    prev_tail = np.zeros((CHANNELS, xfade), dtype=np.float32)
    fade_in, fade_out = make_fade(xfade)
    slice_start = win - lookahead - hop - xfade
    slice_end = win - lookahead
    was_active = False

    print("READY", flush=True)

    try:
        with torch.inference_mode():
            while not stop_event.is_set():
                if not active_event.is_set():
                    if was_active:
                        ring.fill(0.0)
                        pending.clear()
                        pending_samples = 0
                        prev_tail.fill(0.0)
                        was_active = False
                    time.sleep(0.05)
                    continue

                was_active = True
                try:
                    micro_block = audio_q.get(timeout=0.1)
                except queue.Empty:
                    continue

                pending.append(micro_block)
                pending_samples += micro_block.shape[1]
                if pending_samples < hop:
                    continue

                hop_block = np.concatenate(pending, axis=1)
                pending.clear()
                if hop_block.shape[1] > hop:
                    leftover = hop_block[:, hop:]
                    hop_block = hop_block[:, :hop]
                    pending.append(leftover)
                    pending_samples = leftover.shape[1]
                else:
                    pending_samples = 0

                ring[:, :-hop] = ring[:, hop:]
                ring[:, -hop:] = hop_block

                with state_lock:
                    gain = state["gain"]
                    mix = state["mix"]
                    whistle = state["whistle"]

                rms = float(np.sqrt(np.mean(ring * ring)))
                if rms < 1e-5:
                    out_block = np.zeros((CHANNELS, hop), dtype=np.float32)
                    out_block[:, :xfade] = prev_tail * fade_out
                    prev_tail.fill(0.0)
                else:
                    wav = torch.from_numpy(ring).to(device, non_blocking=True)
                    ref = wav.mean(dim=0)
                    mean = ref.mean()
                    std = ref.std() + 1e-8
                    norm_wav = (wav - mean) / std

                    if use_cpu_bf16:
                        with torch.autocast("cpu", dtype=torch.bfloat16):
                            sources = model(norm_wav.unsqueeze(0))[0].float()
                    else:
                        sources = model(norm_wav.unsqueeze(0))[0]
                    vocals = sources[3] * std + mean

                    v_seg = vocals[:, slice_start:slice_end].cpu().numpy()
                    orig_seg = ring[:, slice_start:slice_end]
                    if whistle > 0.01:
                        v_seg = suppress_whistles(v_seg, strength=whistle)
                        # Vocal-to-mix ratio gate: silences faint instrumental bleed when no voice is singing
                        v_rms = float(np.sqrt(np.mean(v_seg * v_seg)))
                        o_rms = float(np.sqrt(np.mean(orig_seg * orig_seg))) + 1e-7
                        ratio = v_rms / o_rms
                        # Medium (0.5): gate below ratio 0.15; Max (1.0): gate below ratio 0.24
                        thresh = 0.08 + 0.16 * whistle
                        if ratio < thresh or v_rms < (0.018 * whistle):
                            gate = max(0.0, min(1.0, (ratio / thresh) ** 3)) * (1.0 - 0.85 * whistle)
                            v_seg = v_seg * gate
                    if mix < 0.999:
                        seg = mix * v_seg + (1.0 - mix) * orig_seg
                    else:
                        seg = v_seg

                    seg = transparent_limit(seg * gain)

                    out_block = seg[:, :hop].copy()
                    out_block[:, :xfade] = prev_tail * fade_out + out_block[:, :xfade] * fade_in
                    prev_tail = seg[:, hop:hop + xfade].copy()

                interleaved = np.ascontiguousarray(out_block.T, dtype=np.float32)
                if out_q.full():
                    try:
                        out_q.get_nowait()
                    except queue.Empty:
                        pass
                out_q.put(interleaved)
    finally:
        cleanup()


if __name__ == "__main__":
    main()
