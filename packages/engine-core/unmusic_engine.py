#!/usr/bin/env python3
"""
UnMusic - Real-Time Local AI Vocal Isolation Engine (Linux, Windows, macOS).
Uses ONNX Runtime + UVR MDX-Net (UVR_MDXNET_1_9703.onnx, ~28 MB) with pure NumPy DSP:
  - Lightweight (~60 MB total runtime + model, no PyTorch or CUDA bloat)
  - Real-time streaming overlap-add on CPU, DirectML (Windows), or CoreML (macOS)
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
import onnxruntime as ort

if hasattr(ort, "preload_dlls"):
    ort.preload_dlls()

from audio_backends import PipeWireBackend, SoundDeviceBackend, find_sounddevice_pair
from audio_dsp import CHANNELS, SR, apply_tone_filter, make_fade, transparent_limit
from bootstrap import CPU_MODEL_PATH, MODEL_PATH, ensure_model

IS_LINUX = platform.system() == "Linux"
IS_WINDOWS = platform.system() == "Windows"

MICRO = int(SR * 0.05)  # 50 ms micro-block

# Official UVR5 MDX-Net model specs:
#   - gpu: UVR-MDX-NET-Voc_FT.onnx (~64 MB, highest vocal quality, ~0.14s/pass on GPU)
#   - cpu: UVR_MDXNET_1_9703.onnx (~28 MB, 2.6x faster on CPU for <2s latency)
MDX_SPECS = {
    "gpu": {
        "path": MODEL_PATH,
        "n_fft": 7680,
        "hop": 1024,
        "dim_f": 3072,
        "dim_t": 256,
        "compensate": 1.021,
    },
    "cpu": {
        "path": CPU_MODEL_PATH,
        "n_fft": 6144,
        "hop": 1024,
        "dim_f": 2048,
        "dim_t": 256,
        "compensate": 1.03,
    },
}

# Streaming overlap-add config: (hop_frames, lookahead_sec, xfade_sec)
# hop is an exact multiple of MDX hop (1024) so STFT frames can be shifted incrementally
GPU_CFG = (14, 0.22, 0.12)  # 14 * 1024 = 0.325s hop, smooth crossfade (~1s total latency)
CPU_CFG = (42, 0.14, 0.08)  # 42 * 1024 = 0.975s hop (~2s total latency on CPU)

GPU_PROVIDERS = ("CUDAExecutionProvider", "DmlExecutionProvider", "CoreMLExecutionProvider")


def _build_mdx_runtime(kind):
    base = MDX_SPECS["cpu" if kind == "cpu" else "gpu"]
    n_fft = base["n_fft"]
    hop = base["hop"]
    dim_t = base["dim_t"]
    win = np.hanning(n_fft + 1)[:-1].astype(np.float32)
    return {
        **base,
        "kind": "cpu" if kind == "cpu" else "gpu",
        "chunk": hop * (dim_t - 1),
        "win": win,
        "win_sq": win * win,
    }


def _select_providers(requested):
    avail = ort.get_available_providers()
    if requested == "cpu":
        return ["CPUExecutionProvider"], "cpu"
    if requested == "cuda" and "CUDAExecutionProvider" in avail:
        return ["CUDAExecutionProvider", "CPUExecutionProvider"], "cuda"
    if requested == "mps" and "CoreMLExecutionProvider" in avail:
        return ["CoreMLExecutionProvider", "CPUExecutionProvider"], "mps"
    for prov in GPU_PROVIDERS:
        if prov in avail:
            label = "mps" if prov == "CoreMLExecutionProvider" else "cuda"
            return [prov, "CPUExecutionProvider"], label
    return ["CPUExecutionProvider"], "cpu"


def _mdx_stft_update(wav, spec_buf, hop_frames, mdx):
    """Incrementally update (1, 4, dim_f, dim_t) STFT buffer after ring shifted by hop_frames."""
    n_fft, hop, dim_f, dim_t, win = mdx["n_fft"], mdx["hop"], mdx["dim_f"], mdx["dim_t"], mdx["win"]
    pad = n_fft // 2
    padded = np.pad(wav, ((0, 0), (pad, pad)), mode="reflect")
    # Shift valid interior frames left by hop_frames
    spec_buf[:, :, :, :-hop_frames] = spec_buf[:, :, :, hop_frames:]

    def _fill_frames(f_start, f_end):
        s_start = f_start * hop
        s_end = (f_end - 1) * hop + n_fft
        frames = np.lib.stride_tricks.sliding_window_view(
            padded[:, s_start:s_end], n_fft, axis=1
        )[:, ::hop, :]
        spec = np.fft.rfft(frames * win, axis=-1)
        spec = np.transpose(spec[:, :, :dim_f], (0, 2, 1))
        spec_buf[0, 0, :, f_start:f_end] = spec[0].real
        spec_buf[0, 1, :, f_start:f_end] = spec[0].imag
        spec_buf[0, 2, :, f_start:f_end] = spec[1].real
        spec_buf[0, 3, :, f_start:f_end] = spec[1].imag

    # Recompute left reflect boundary (4 frames covers N_FFT <= 7680) + new tail + right boundary
    _fill_frames(0, 4)
    tail_start = max(4, dim_t - hop_frames - 4)
    _fill_frames(tail_start, dim_t)
    return spec_buf


def _mdx_istft_slice(spec4, slice_start, slice_end, mdx):
    """Reconstruct only [slice_start:slice_end] from (1, 4, dim_f, dim_t) MDX-Net output."""
    n_fft, hop, dim_f, dim_t = mdx["n_fft"], mdx["hop"], mdx["dim_f"], mdx["dim_t"]
    win, win_sq, compensate = mdx["win"], mdx["win_sq"], mdx["compensate"]
    pad = n_fft // 2
    p_start = slice_start + pad
    p_end = slice_end + pad
    # Only compute irfft for frames that overlap [p_start, p_end)
    f_start = max(0, (p_start - n_fft) // hop + 1)
    f_end = min(dim_t, (p_end - 1) // hop + 1)
    n_frames = f_end - f_start

    n_bins = n_fft // 2 + 1
    full = np.zeros((2, n_bins, n_frames), dtype=np.complex64)
    full[0, :dim_f] = spec4[0, 0, :, f_start:f_end] + 1j * spec4[0, 1, :, f_start:f_end]
    full[1, :dim_f] = spec4[0, 2, :, f_start:f_end] + 1j * spec4[0, 3, :, f_start:f_end]

    frames = np.fft.irfft(np.transpose(full, (0, 2, 1)), n=n_fft, axis=-1).astype(np.float32)
    frames *= win

    origin = f_start * hop
    buf_len = (n_frames - 1) * hop + n_fft
    out = np.zeros((2, buf_len), dtype=np.float32)
    win_sq_acc = np.zeros(buf_len, dtype=np.float32)
    for i in range(n_frames):
        s = i * hop
        out[:, s:s + n_fft] += frames[:, i, :]
        win_sq_acc[s:s + n_fft] += win_sq

    rel_s = p_start - origin
    rel_e = p_end - origin
    seg = out[:, rel_s:rel_e] / np.maximum(win_sq_acc[rel_s:rel_e], 1e-8)
    return (seg * compensate).astype(np.float32)


def _cpu_intra_threads():
    logical = os.cpu_count() or 4
    # Avoid hyperthreading oversubscription which slows ONNX Runtime CPU conv kernels
    physical_est = max(1, logical // 2) if logical >= 8 else logical
    return min(12, physical_est)


def _load_and_warmup_model(providers, dev_label, mdx):
    model_path = mdx["path"]
    if not os.path.exists(model_path):
        model_path = ensure_model(kind=mdx["kind"])

    opts = ort.SessionOptions()
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    opts.inter_op_num_threads = 1
    opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    if dev_label == "cpu":
        opts.intra_op_num_threads = _cpu_intra_threads()

    print(f"LOADING_MODEL:{dev_label}", flush=True)
    sess = ort.InferenceSession(model_path, sess_options=opts, providers=providers)
    inp_name = sess.get_inputs()[0].name
    dummy = np.zeros((1, 4, mdx["dim_f"], mdx["dim_t"]), dtype=np.float32)
    # First run compiles GPU/CPU kernels; second run measures steady-state inference speed
    sess.run(None, {inp_name: dummy})
    t0 = time.monotonic()
    sess.run(None, {inp_name: dummy})
    infer_sec = time.monotonic() - t0
    return sess, inp_name, infer_sec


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
                            state["gain"] = max(0.0, min(3.0, float(upper.split(":", 1)[1])))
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
        while not stop_event.is_set():
            try:
                if not active_event.is_set():
                    primed = False
                    _drain_queue(out_q)
                    time.sleep(0.02)
                    continue

                if not primed:
                    if out_q.qsize() < 1:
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
                except (BrokenPipeError, OSError, ValueError):
                    if active_event.is_set():
                        primed = False
                        time.sleep(0.05)
            except Exception:
                primed = False
                time.sleep(0.05)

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
    audio_q = queue.Queue(maxsize=160)
    out_q = queue.Queue(maxsize=40)
    backend = None

    def cleanup(*_args):
        stop_event.set()
        if backend:
            backend.close()

    signal.signal(signal.SIGINT, cleanup)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, cleanup)

    avail = ort.get_available_providers()
    has_gpu = any(p in avail for p in GPU_PROVIDERS)
    print(f"GPU_AVAILABLE:{1 if has_gpu else 0}", flush=True)

    providers, dev_label = _select_providers(args.device)
    mdx = _build_mdx_runtime("cpu" if dev_label == "cpu" else "gpu")
    hop_frames, look_sec, xfade_sec = CPU_CFG if dev_label == "cpu" else GPU_CFG
    win = mdx["chunk"]

    sd_info = None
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
        sd_info = (sd_mod, in_idx, out_idx)

    sess, inp_name, infer_sec = _load_and_warmup_model(providers, dev_label, mdx)
    # Keep hop comfortably above steady-state inference time on both GPU and CPU to prevent gaps
    headroom = 1.18 if dev_label == "cpu" else 1.35
    needed_frames = int(np.ceil((infer_sec * headroom) * SR / mdx["hop"]))
    max_frames = mdx["dim_t"] - int(np.ceil((look_sec + xfade_sec) * SR / mdx["hop"])) - 8
    hop_frames = max(hop_frames, min(needed_frames, max_frames))
    hop, lookahead, xfade = hop_frames * mdx["hop"], int(SR * look_sec), int(SR * xfade_sec)

    if sd_info is not None:
        sd_mod, in_idx, out_idx = sd_info
        backend = SoundDeviceBackend(sd_mod, in_idx, out_idx, MICRO, hop, audio_q, active_event, stop_event)
    else:
        backend = PipeWireBackend(args.target_sink, MICRO, audio_q, active_event, stop_event)

    backend.start()
    _start_cmd_thread(backend, state, state_lock, active_event, stop_event, audio_q, out_q)
    _start_playback_thread(backend, out_q, active_event, stop_event)

    ring = np.zeros((CHANNELS, win), dtype=np.float32)
    spec_buf = np.zeros((1, 4, mdx["dim_f"], mdx["dim_t"]), dtype=np.float32)
    pending, pending_samples = [], 0
    prev_tail = np.zeros((CHANNELS, xfade), dtype=np.float32)
    fade_in, fade_out = make_fade(xfade)
    slice_start, slice_end = win - lookahead - hop - xfade, win - lookahead
    was_active = False
    hop_sec = hop / SR
    slow_streak = 0
    high_load_reported = False

    est_latency_sec = hop_sec + infer_sec + look_sec + xfade_sec + (0.22 if args.backend == "pipewire" else 0.08)
    print(f"LATENCY_SEC:{est_latency_sec:.2f}", flush=True)
    if dev_label == "cpu" and est_latency_sec >= 4.0:
        high_load_reported = True
        print("HIGH_LOAD", flush=True)
    print("READY", flush=True)

    try:
        while not stop_event.is_set():
            if not active_event.is_set():
                if was_active:
                    ring.fill(0.0)
                    spec_buf.fill(0.0)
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

            if gain <= 1e-4 or float(np.sqrt(np.mean(ring * ring))) < 1e-5:
                spec_buf.fill(0.0)
                out_block = np.zeros((CHANNELS, hop), dtype=np.float32)
                out_block[:, :xfade] = prev_tail * fade_out
                prev_tail.fill(0.0)
            else:
                t_proc = time.monotonic()
                spec_in = _mdx_stft_update(ring, spec_buf, hop_frames, mdx)
                spec_out = sess.run(None, {inp_name: spec_in})[0]
                v_seg = _mdx_istft_slice(spec_out, slice_start, slice_end, mdx)
                proc_sec = time.monotonic() - t_proc
                if dev_label == "cpu" and not high_load_reported:
                    if proc_sec > hop_sec * 0.95:
                        slow_streak += 1
                        if slow_streak >= 3:
                            high_load_reported = True
                            print("HIGH_LOAD", flush=True)
                    else:
                        slow_streak = 0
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
