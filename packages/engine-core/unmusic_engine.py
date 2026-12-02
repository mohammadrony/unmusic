#!/usr/bin/env python3
"""
UnMusic - Real-Time Local AI Vocal Isolation Engine (Linux, Windows, macOS).
Uses Meta's open-source Hybrid Demucs (HDEMUCS_HIGH_MUSDB_PLUS):
  - GPU (CUDA / MPS): 7.8s context, 0.30s hop, 0.35s lookahead
  - CPU (bfloat16):   4.0s context, 0.50s hop, 0.35s lookahead
"""

import argparse
import os
import platform
import queue
import signal
import sys
import threading
import time

import numpy as np
import torch
import torchaudio

from audio_backends import PipeWireBackend, SoundDeviceBackend, find_sounddevice_pair
from audio_dsp import CHANNELS, SR, apply_tone_filter, make_fade, transparent_limit

IS_LINUX = platform.system() == "Linux"
IS_WINDOWS = platform.system() == "Windows"

MICRO = int(SR * 0.05)  # 50 ms micro-block
GPU_CFG = (7.8, 0.30, 0.35, 0.12)  # win, hop, lookahead, xfade
CPU_CFG = (4.0, 0.50, 0.35, 0.15)


def _select_device(requested):
    if requested == "auto":
        if torch.cuda.is_available():
            return torch.device("cuda")
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return torch.device("mps")
        return torch.device("cpu")
    return torch.device(requested)


def _load_and_warmup_model(device, win):
    use_cpu_bf16 = device.type == "cpu"
    if use_cpu_bf16:
        torch.set_num_threads(min(12, max(4, (os.cpu_count() or 8) // 2)))

    print(f"LOADING_MODEL:{device}", flush=True)
    model = torchaudio.pipelines.HDEMUCS_HIGH_MUSDB_PLUS.get_model().to(device).eval()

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
    return model, use_cpu_bf16


def _drain_queue(q):
    while not q.empty():
        try:
            q.get_nowait()
        except queue.Empty:
            break


def _start_cmd_thread(backend, state, state_lock, active_event, stop_event, audio_q, out_q):
    def cmd_loop():
        try:
            for line in sys.stdin:
                raw = line.strip()
                if not raw:
                    continue
                upper = raw.upper()
                if upper == "ON" or upper.startswith("ON:"):
                    target = raw.split(":", 1)[1].strip() if ":" in raw else None
                    _drain_queue(audio_q)
                    _drain_queue(out_q)
                    sid = backend.activate(target_sink=target or None)
                    if sid:
                        active_event.set()
                        print(f"ACTIVE:{sid}", flush=True)
                    else:
                        active_event.clear()
                        print("ACTIVATE_FAILED", flush=True)
                elif upper == "OFF":
                    active_event.clear()
                    _drain_queue(audio_q)
                    _drain_queue(out_q)
                    backend.deactivate()
                    print("INACTIVE", flush=True)
                elif upper.startswith("GAIN:"):
                    try:
                        with state_lock:
                            state["gain"] = max(0.5, min(3.0, float(upper.split(":", 1)[1])))
                    except ValueError:
                        pass
                elif upper.startswith("MIX:"):
                    try:
                        with state_lock:
                            state["mix"] = max(0.0, min(1.0, float(upper.split(":", 1)[1])))
                    except ValueError:
                        pass
                elif upper.startswith("TONE:") or upper.startswith("WHISTLE:"):
                    try:
                        with state_lock:
                            state["tone"] = max(0.0, min(1.0, float(upper.split(":", 1)[1])))
                    except ValueError:
                        pass
                elif upper == "QUIT":
                    active_event.clear()
                    stop_event.set()
                    break
        except Exception:
            pass

    threading.Thread(target=cmd_loop, daemon=True).start()


def _start_playback_thread(backend, out_q, active_event, stop_event):
    def playback_loop():
        primed = False
        try:
            while not stop_event.is_set():
                if not active_event.is_set():
                    primed = False
                    _drain_queue(out_q)
                    time.sleep(0.02)
                    continue

                if not primed:
                    if out_q.qsize() < 2:
                        time.sleep(0.01)
                        continue
                    primed = True

                try:
                    chunk = out_q.get(timeout=0.1)
                except queue.Empty:
                    continue

                if not active_event.is_set():
                    continue

                try:
                    backend.write(chunk)
                except (BrokenPipeError, OSError):
                    if active_event.is_set():
                        primed = False
                        time.sleep(0.05)
        except Exception:
            pass

    threading.Thread(target=playback_loop, daemon=True).start()


def main():
    default_backend = "pipewire" if IS_LINUX else "sounddevice"
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", default=default_backend, choices=("pipewire", "sounddevice"))
    parser.add_argument("--target-sink", default=None, help="Real PipeWire output sink (Linux)")
    parser.add_argument("--input-device", default=None, help="Virtual audio input name (Win/Mac)")
    parser.add_argument("--output-device", default=None, help="Real speaker output name (Win/Mac)")
    parser.add_argument("--device", default="auto", choices=("auto", "cuda", "mps", "cpu"))
    args = parser.parse_args()

    if args.backend == "pipewire" and not args.target_sink:
        parser.error("--target-sink is required when using the pipewire backend.")

    stop_event = threading.Event()
    active_event = threading.Event()
    state_lock = threading.Lock()
    state = {"gain": 1.15, "mix": 1.0, "tone": 0.0}
    audio_q = queue.Queue(maxsize=100)
    out_q = queue.Queue(maxsize=40)
    backend = None

    def cleanup(*_args):
        stop_event.set()
        if backend:
            backend.close()

    signal.signal(signal.SIGINT, cleanup)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, cleanup)

    has_gpu = torch.cuda.is_available() or (
        hasattr(torch.backends, "mps") and torch.backends.mps.is_available()
    )
    print(f"GPU_AVAILABLE:{1 if has_gpu else 0}", flush=True)

    device = _select_device(args.device)
    win_sec, hop_sec, look_sec, xfade_sec = CPU_CFG if device.type == "cpu" else GPU_CFG
    win, hop, lookahead, xfade = (
        int(SR * win_sec),
        int(SR * hop_sec),
        int(SR * look_sec),
        int(SR * xfade_sec),
    )

    if args.backend == "sounddevice":
        import sounddevice as sd_mod

        in_idx, out_idx, in_name, out_name = find_sounddevice_pair(
            sd_mod, args.input_device, args.output_device
        )
        if in_idx is None:
            print(f"AUDIO_DRIVER_MISSING:{'VBCABLE' if IS_WINDOWS else 'BLACKHOLE'}", flush=True)
            sys.exit(2)
        if out_idx is None:
            print("AUDIO_OUTPUT_MISSING", flush=True)
            sys.exit(3)
        print(f"AUDIO_DEVICES:{in_name} -> {out_name}", flush=True)
        backend = SoundDeviceBackend(sd_mod, in_idx, out_idx, MICRO, hop, audio_q, active_event, stop_event)
    else:
        backend = PipeWireBackend(args.target_sink, MICRO, audio_q, active_event, stop_event)

    model, use_cpu_bf16 = _load_and_warmup_model(device, win)
    backend.start()
    _start_cmd_thread(backend, state, state_lock, active_event, stop_event, audio_q, out_q)
    _start_playback_thread(backend, out_q, active_event, stop_event)

    ring = np.zeros((CHANNELS, win), dtype=np.float32)
    pending, pending_samples = [], 0
    prev_tail = np.zeros((CHANNELS, xfade), dtype=np.float32)
    fade_in, fade_out = make_fade(xfade)
    slice_start, slice_end = win - lookahead - hop - xfade, win - lookahead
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
                    gain, mix, tone = state["gain"], state["mix"], state["tone"]

                if float(np.sqrt(np.mean(ring * ring))) < 1e-5:
                    out_block = np.zeros((CHANNELS, hop), dtype=np.float32)
                    out_block[:, :xfade] = prev_tail * fade_out
                    prev_tail.fill(0.0)
                else:
                    wav = torch.from_numpy(ring).to(device, non_blocking=True)
                    ref = wav.mean(dim=0)
                    mean, std = ref.mean(), ref.std() + 1e-8
                    norm_wav = (wav - mean) / std

                    if use_cpu_bf16:
                        with torch.autocast("cpu", dtype=torch.bfloat16):
                            sources = model(norm_wav.unsqueeze(0))[0].float()
                    else:
                        sources = model(norm_wav.unsqueeze(0))[0]
                    vocals = sources[3] * std + mean

                    v_seg = vocals[:, slice_start:slice_end].cpu().numpy()
                    orig_seg = ring[:, slice_start:slice_end]
                    v_seg = apply_tone_filter(v_seg, orig_seg, tone)
                    seg = mix * v_seg + (1.0 - mix) * orig_seg if mix < 0.999 else v_seg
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
