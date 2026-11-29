#!/usr/bin/env python3
"""
UnMusic - Audio DSP helpers (crossfade, transparent peak limiter, Tone Filter).
Pure NumPy + PyTorch STFT with zero extra dependencies.
"""

import numpy as np
import torch

SR = 44100
CHANNELS = 2
BYTES_PER_FRAME = CHANNELS * 4  # float32 stereo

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


def suppress_whistles(wav_np, strength=1.0):
    """
    Pure-tone Hz suppressor for:
      1) High whistles (1.1 - 4.2 kHz narrowband sine peaks)
      2) Solo flutes / bansuris (340 - 1200 Hz pure 1-2 tone peaks without chest/formant body)
    strength in [0.0, 1.0] controls suppression depth (0.0 = bypass).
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

    # 2. Solo flute / bansuri detector (340 - 1200 Hz pure tonal energy)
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
