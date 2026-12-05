#!/usr/bin/env python3
"""
UnMusic - Audio DSP helpers (crossfade, transparent peak limiter, Tone Filter).
Pure NumPy STFT with zero PyTorch or SciPy dependencies.
"""

import numpy as np

SR = 44100
CHANNELS = 2
BYTES_PER_FRAME = CHANNELS * 4  # float32 stereo

_STFT_NFFT = 2048
_STFT_HOP = 512
_STFT_WIN = np.hanning(_STFT_NFFT + 1)[:-1].astype(np.float32)
_STFT_WIN_SQ = _STFT_WIN * _STFT_WIN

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


def make_fade(xfade_samples):
    """Raised-cosine fade-in and fade-out curves for click-free overlap-add."""
    t = np.linspace(0.0, np.pi, xfade_samples, dtype=np.float32)
    fade_in = 0.5 * (1.0 - np.cos(t))
    return fade_in, 1.0 - fade_in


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


def _np_stft(wav_np):
    """Centered STFT for (C, N) float32 array -> (C, F, T) complex64."""
    pad = _STFT_NFFT // 2
    padded = np.pad(wav_np, ((0, 0), (pad, pad)), mode="reflect")
    frames = np.lib.stride_tricks.sliding_window_view(padded, _STFT_NFFT, axis=1)[:, ::_STFT_HOP, :]
    spec = np.fft.rfft(frames * _STFT_WIN, axis=-1)
    return np.transpose(spec, (0, 2, 1)).astype(np.complex64)


def _np_istft(spec, length):
    """Inverse centered STFT for (C, F, T) complex64 -> (C, length) float32."""
    c, _f, n_frames = spec.shape
    frames = np.fft.irfft(np.transpose(spec, (0, 2, 1)), n=_STFT_NFFT, axis=-1).astype(np.float32)
    frames *= _STFT_WIN
    out_len = (n_frames - 1) * _STFT_HOP + _STFT_NFFT
    out = np.zeros((c, out_len), dtype=np.float32)
    win_sq = np.zeros(out_len, dtype=np.float32)
    for i in range(n_frames):
        s = i * _STFT_HOP
        out[:, s:s + _STFT_NFFT] += frames[:, i, :]
        win_sq[s:s + _STFT_NFFT] += _STFT_WIN_SQ
    pad = _STFT_NFFT // 2
    return (out[:, pad:pad + length] / np.maximum(win_sq[pad:pad + length], 1e-8)).astype(np.float32)


def _max_pool_1d_axis1(arr, kernel_size=7):
    """Max-pool along axis 1 for (C, F, T) float32 array with same-size padding."""
    pad = kernel_size // 2
    padded = np.pad(arr, ((0, 0), (pad, pad), (0, 0)), mode="constant", constant_values=0.0)
    win = np.lib.stride_tricks.sliding_window_view(padded, kernel_size, axis=1)
    return win.max(axis=-1)


def _avg_pool_1d_axis2(arr, kernel_size=5):
    """Average-pool along axis 2 for (C, 1, T) float32 array with same-size padding."""
    pad = kernel_size // 2
    padded = np.pad(arr, ((0, 0), (0, 0), (pad, pad)), mode="constant", constant_values=0.0)
    win = np.lib.stride_tricks.sliding_window_view(padded, kernel_size, axis=2)
    return win.mean(axis=-1)


def suppress_whistles(wav_np, strength=1.0):
    """
    Pure-tone Hz suppressor for:
      1) High whistles (1.1 - 4.2 kHz narrowband sine peaks)
      2) Solo flutes / bansuris (340 - 1200 Hz pure 1-2 tone peaks without chest/formant body)
    strength in [0.0, 1.0] controls suppression depth (0.0 = bypass).
    """
    strength = max(0.0, min(1.0, float(strength)))
    if strength <= 0.01 or wav_np.shape[-1] < _STFT_NFFT:
        return wav_np

    spec = _np_stft(wav_np)
    mag = np.abs(spec)  # (C, F, T)
    power = mag * mag

    # 1. High-band whistle detector (1.1 - 4.2 kHz) using local frequency median
    mag_pad = np.pad(mag, ((0, 0), (12, 12), (0, 0)), mode="reflect")
    local_med = np.median(
        np.lib.stride_tricks.sliding_window_view(mag_pad, 25, axis=1),
        axis=-1,
    ) + 1e-7

    prominence = mag / local_med
    speech_rms = mag[:, _SPEECH_LO:_SPEECH_HI, :].mean(axis=1, keepdims=True) + 1e-7
    whistle_band = mag[:, _WHISTLE_LO:_WHISTLE_HI, :]
    whistle_prom = prominence[:, _WHISTLE_LO:_WHISTLE_HI, :]

    solo_whistle = (whistle_prom > 10.0) & (whistle_band > speech_rms * 1.5)
    strong_whistle = (whistle_prom > 22.0) & (whistle_band > speech_rms * 0.5)
    is_whistle = (solo_whistle | strong_whistle).astype(np.float32)

    w_dil = _max_pool_1d_axis1(is_whistle, kernel_size=7)

    mask = np.ones_like(mag)
    mask[:, _WHISTLE_LO:_WHISTLE_HI, :] = 1.0 - (0.96 * strength) * w_dil

    # 2. Solo flute / bansuri detector (340 - 1200 Hz pure tonal energy)
    total_pow = power.sum(axis=1, keepdims=True) + 1e-9
    flute_pow = power[:, _FLUTE_LO:_FLUTE_HI, :].sum(axis=1, keepdims=True)
    chest_pow = power[:, _CHEST_LO:_CHEST_HI, :].sum(axis=1, keepdims=True)
    formant_pow = power[:, _FORMANT_LO:_FORMANT_HI, :].sum(axis=1, keepdims=True)
    top_pow = np.partition(power, -16, axis=1)[:, -16:, :].sum(axis=1, keepdims=True)

    is_solo_flute = (
        (flute_pow / total_pow > 0.78)
        & (top_pow / total_pow > 0.80)
        & (chest_pow / total_pow < 0.06)
        & (formant_pow / total_pow < 0.08)
    ).astype(np.float32)
    flute_gate = _avg_pool_1d_axis2(is_solo_flute, kernel_size=5)
    mask = mask * (1.0 - (0.95 * strength) * flute_gate)

    return _np_istft(spec * mask, length=wav_np.shape[-1])


def apply_tone_filter(v_seg, orig_seg, strength):
    """Apply Tone Filter (pure-tone suppressor + vocal-to-mix instrumental bleed gate)."""
    if strength <= 0.01:
        return v_seg
    v_seg = suppress_whistles(v_seg, strength=strength)
    v_rms = float(np.sqrt(np.mean(v_seg * v_seg)))
    o_rms = float(np.sqrt(np.mean(orig_seg * orig_seg))) + 1e-7
    ratio = v_rms / o_rms
    thresh = 0.08 + 0.16 * strength
    if ratio < thresh or v_rms < (0.018 * strength):
        gate = max(0.0, min(1.0, (ratio / thresh) ** 3)) * (1.0 - 0.85 * strength)
        v_seg = v_seg * gate
    return v_seg
