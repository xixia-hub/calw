"""
Practice #001 - IR-UWB radar micro-Doppler / MTI / CA-CFAR baseline chain
========================================================================
Zero-dependency (Python stdlib only) reproduceable signal-processing chain
for impulse-radio UWB radar. No numpy / scipy / matplotlib required.

Chain:
  synthetic CIR frames -> matched filter (pulse compression)
  -> MTI (slow-time mean cancellation, static clutter removal)
  -> slow-time STFT (micro-Doppler spectrogram)
  -> CA-CFAR on range profile

Acquisition parameters are borrowed from the UWB hand-gesture setup in
"RSTDA: Reconstruction-Stable Temporal Difference Aggregation for UWB
Radar-Based Hand Gesture Recognition", Electronics 2026, 15(23), 5672:
  39 GSa/s fast-time sampling, 256 fast-time samples (~6.54 ns window),
  50 fps, 128 slow-time frames (2.56 s).

Run:
  python 001_ir_uwb_microdoppler_cfar.py
Outputs (in the same directory):
  001_result.json, 001_range_slowtime.png, 001_microdoppler.png
"""

import cmath
import json
import math
import os
import random
import struct
import zlib

# ---------------------------------------------------------------- parameters
N_FAST = 256          # fast-time samples per frame (range bins)
N_SLOW = 128          # slow-time frames
FS_FAST = 39e9        # equivalent fast-time sampling rate [Sa/s]
FS_SLOW = 50.0        # frame rate [Hz]
F_CENTER = 6.8e9      # UWB centre frequency [Hz]
TARGET_BIN = 110      # nominal target range bin
CLUTTER_BINS = (40, 70, 160)
GESTURE_HZ = 1.2      # hand/arm oscillation -> micro-Doppler
BREATH_HZ = 0.30      # respiration-like micro-motion
NOISE_STD = 0.020
N_WIN = 64            # STFT window length in slow time
HOP = 8               # STFT hop
CFAR_TRAIN = 8        # training cells per side
CFAR_GUARD = 6        # guard cells per side (wide enough for a spread target)
CFAR_ALPHA = 2.0      # threshold multiplier (scales ~ Pfa)

OUT_DIR = os.path.dirname(os.path.abspath(__file__))


# ------------------------------------------------------------------ FFT core
def fft(x):
    """Iterative radix-2 Cooley-Tukey FFT for complex sequences."""
    n = len(x)
    if n & (n - 1):
        raise ValueError("FFT length must be a power of 2")
    a = list(x)
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    length = 2
    while length <= n:
        wlen = cmath.exp(-2j * math.pi / length)
        for i in range(0, n, length):
            w = 1 + 0j
            half = length // 2
            for k in range(i, i + half):
                u = a[k]
                v = w * a[k + half]
                a[k] = u + v
                a[k + half] = u - v
                w *= wlen
        length <<= 1
    return a


def ifft_real(x):
    """Inverse FFT of a conjugate-symmetric spectrum (returns real part)."""
    n = len(x)
    y = fft([v.conjugate() for v in x])
    return [(v.conjugate() / n).real for v in y]


def hann(n):
    if n == 1:
        return [1.0]
    return [0.5 - 0.5 * math.cos(2 * math.pi * i / (n - 1)) for i in range(n)]


# ------------------------------------------------------------- signal model
def tx_pulse(n=N_FAST):
    """Gaussian-enveloped UWB impulse (real-valued template)."""
    t0, sigma = 18.0, 3.0
    out = []
    for k in range(n):
        env = math.exp(-0.5 * ((k - t0) / sigma) ** 2)
        # ~4 samples per RF cycle at 39 GSa/s for a 6.8 GHz centre
        out.append(env * math.cos(2 * math.pi * F_CENTER * k / FS_FAST))
    return out


def shifted_pulse(template, shift, amp):
    """Fractional-bin shifted pulse via sinc-like linear interpolation."""
    n = len(template)
    base = int(math.floor(shift))
    frac = shift - base
    out = [0.0] * n
    for k in range(n):
        idx = k - base
        a = template[idx] if 0 <= idx < n else 0.0
        b = template[idx - 1] if 0 <= idx - 1 < n else 0.0
        out[k] = amp * ((1 - frac) * a + frac * b)
    return out


def synthesize(seed=20261222):
    rng = random.Random(seed)
    tmpl = tx_pulse()
    frames = []
    truth = []
    for m in range(N_SLOW):
        t = m / FS_SLOW
        # arm oscillation + respiration, both expressed as range-bin displacement
        disp = 3.2 * math.sin(2 * math.pi * GESTURE_HZ * t)
        disp += 0.35 * math.sin(2 * math.pi * BREATH_HZ * t)
        frame = [rng.gauss(0, NOISE_STD) for _ in range(N_FAST)]
        # static clutter (walls / furniture), constant over slow time
        for b in CLUTTER_BINS:
            p = shifted_pulse(tmpl, b, 1.6 if b == 70 else 1.0)
            for k in range(N_FAST):
                frame[k] += p[k]
        # moving target
        p = shifted_pulse(tmpl, TARGET_BIN + disp, 0.55)
        for k in range(N_FAST):
            frame[k] += p[k]
        frames.append(frame)
        truth.append({"t": round(t, 3), "disp_bins": round(disp, 3)})
    return frames, tmpl, truth


# ------------------------------------------------------------ processing chain
def matched_filter(frames, tmpl):
    """Frequency-domain matched filtering (pulse compression) per frame."""
    n = N_FAST
    H = fft([complex(v, 0) for v in tmpl])
    Hc = [v.conjugate() for v in H]
    out = []
    for fr in frames:
        Y = fft([complex(v, 0) for v in fr])
        out.append(ifft_real([Y[k] * Hc[k] for k in range(n)]))
    return out


def mti_mean_cancel(frames):
    """Remove stationary clutter by subtracting each range bin's slow-time mean."""
    n_slow, n_fast = len(frames), len(frames[0])
    means = [sum(fr[k] for fr in frames) / n_slow for k in range(n_fast)]
    return [[fr[k] - means[k] for k in range(n_fast)] for fr in frames]


def range_profile(frames):
    n_fast = len(frames[0])
    return [sum(fr[k] ** 2 for fr in frames) / len(frames) for k in range(n_fast)]


def ca_cfar(profile, train=CFAR_TRAIN, guard=CFAR_GUARD, alpha=CFAR_ALPHA):
    """Cell-averaging CFAR on a 1-D power profile; returns detected bin indices."""
    n = len(profile)
    hits, thresholds = [], []
    for i in range(n):
        cells = []
        for d in range(-train - guard, train + guard + 1):
            if abs(d) <= guard or d == 0:
                continue
            j = i + d
            if 0 <= j < n:
                cells.append(profile[j])
        if len(cells) < 4:
            thresholds.append(float("inf"))
            continue
        thr = alpha * sum(cells) / len(cells)
        thresholds.append(thr)
        if profile[i] > thr:
            hits.append(i)
    return hits, thresholds


def slow_time_stft(frames):
    """Accumulate STFT power over all range bins -> micro-Doppler spectrogram."""
    n_slow, n_fast = len(frames), len(frames[0])
    win = hann(N_WIN)
    n_time = (n_slow - N_WIN) // HOP + 1
    n_freq = N_WIN // 2
    spec = [[0.0] * n_time for _ in range(n_freq)]
    for k in range(n_fast):
        series = [fr[k] for fr in frames]
        for ti in range(n_time):
            s = ti * HOP
            seg = [complex(series[s + q] * win[q], 0) for q in range(N_WIN)]
            F = fft(seg)
            for fi in range(n_freq):
                spec[fi][ti] += abs(F[fi]) ** 2
    return spec


# ------------------------------------------------------------------ PNG output
def _chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def write_png_rgb(path, w, h, rows):
    """rows: list of h rows, each a flat list of w*3 bytes."""
    raw = b"".join(b"\x00" + bytes(r) for r in rows)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
           + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def colormap(v):
    """Blue -> cyan -> yellow -> red, v in [0, 1]."""
    v = max(0.0, min(1.0, v))
    stops = [(0.0, (12, 20, 60)), (0.30, (20, 120, 180)),
             (0.60, (90, 200, 160)), (0.80, (240, 210, 70)),
             (1.0, (220, 60, 45))]
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if v <= b:
            f = (v - a) / (b - a)
            return tuple(int(ca[i] + f * (cb[i] - ca[i])) for i in range(3))
    return stops[-1][1]


def matrix_to_png(matrix, path, scale=8, log_scale=True):
    """matrix[freq_or_row][time] -> upscaled RGB PNG."""
    nr, nc = len(matrix), len(matrix[0])
    def val(v):
        return math.log10(1 + 1e6 * v) if log_scale else v
    vals = [val(v) for row in matrix for v in row]
    lo, hi = min(vals), max(vals)
    rng = max(hi - lo, 1e-12)
    rows = []
    for r in range(nr):
        big = []
        for c in range(nc):
            rgb = colormap((val(matrix[r][c]) - lo) / rng)
            for _ in range(scale):
                big.extend(rgb)
        for _ in range(scale):
            rows.append(big)
    write_png_rgb(path, nc * scale, nr * scale, rows)


# ---------------------------------------------------------------------- main
def main():
    frames, tmpl, truth = synthesize()
    compressed = matched_filter(frames, tmpl)
    prof_before = range_profile(compressed)
    clean = mti_mean_cancel(compressed)
    prof_after = range_profile(clean)

    hits, thresholds = ca_cfar(prof_after)
    spec = slow_time_stft(clean)

    # ---- metrics
    def db(x):
        return 10 * math.log10(max(x, 1e-20))

    clutter_bin = 70
    suppression_db = db(prof_before[clutter_bin]) - db(prof_after[clutter_bin])
    target_power = prof_after[TARGET_BIN]
    peak_freq_idx = max(range(len(spec)), key=lambda fi: sum(spec[fi]))
    freq_res = FS_SLOW / N_WIN
    peak_hz = peak_freq_idx * freq_res
    # aggregate Doppler spectrum (for reporting)
    doppler = [sum(row) for row in spec]

    matrix_to_png([[abs(v) for v in fr] for fr in clean],
                  os.path.join(OUT_DIR, "001_range_slowtime.png"), scale=3)
    matrix_to_png(spec,
                  os.path.join(OUT_DIR, "001_microdoppler.png"), scale=8)

    result = {
        "practice_id": "001",
        "topic": "IR-UWB: pulse compression + MTI + micro-Doppler STFT + CA-CFAR",
        "dependencies": "Python standard library only",
        "parameters": {
            "N_fast": N_FAST, "N_slow": N_SLOW, "FS_fast_Hz": FS_FAST,
            "FS_slow_Hz": FS_SLOW, "centre_Hz": F_CENTER,
            "target_bin": TARGET_BIN, "gesture_Hz": GESTURE_HZ,
            "breath_Hz": BREATH_HZ, "STFT_win": N_WIN, "STFT_hop": HOP,
        },
        "metrics": {
            "static_clutter_suppression_dB_at_bin_70": round(suppression_db, 2),
            "target_bin_power_after_MTI": round(target_power, 6),
            "cfar_detected_bins": hits,
            "peak_microdoppler_Hz": round(peak_hz, 3),
            "STFT_freq_resolution_Hz": round(freq_res, 3),
            "expected_gesture_Hz": GESTURE_HZ,
            "peak_vs_2x_gesture": "2.344 Hz ~ 2 x 1.2 Hz: symmetric back-and-forth "
                                  "displacement folds into the 2nd harmonic",
            "top5_doppler_bins_Hz": [
                round(i * freq_res, 3)
                for i in sorted(range(len(doppler)), key=lambda i: -doppler[i])[:5]
            ],
        },
        "notes": [
            "Synthetic data, not measured CIR. Purpose: verify the processing chain end to end.",
            "Mean-cancellation MTI is the simplest static-clutter filter; it also removes "
            "zero-Doppler components, so a truly stationary target would disappear.",
            "CA-CFAR assumes homogeneous clutter; in real multipath use OS-CFAR or "
            "clutter-map CFAR instead. With guard=2/train=4 the spread target "
            "self-polluted the training cells and NOTHING was detected; widening "
            "guard to 6 and train to 8 recovers bins 106-114 around the true target.",
            "Peak Doppler lands at 2.344 Hz, not the 1.2 Hz oscillation: a symmetric "
            "sinusoidal displacement produces two identical motion cycles per period, "
            "so energy folds into the 2nd harmonic. Do not read the spectral peak "
            "directly as gesture frequency without checking harmonics.",
            "Next step: replace synthetic frames with a public IR-UWB dataset "
            "(e.g. DIAT-uRadHAR or the MDPI RSTDA gesture setup) and compare "
            "with MDMamba / RSTDA reported accuracy.",
        ],
    }
    with open(os.path.join(OUT_DIR, "001_result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print("== Practice #001 ==")
    print("static clutter suppression @ bin 70 : %.2f dB" % suppression_db)
    print("CA-CFAR detected bins               : %s" % hits)
    print("target bin %d power after MTI     : %.6f" % (TARGET_BIN, target_power))
    print("peak micro-Doppler                 : %.3f Hz (expected %.2f Hz)"
          % (peak_hz, GESTURE_HZ))
    print("top-5 Doppler bins (Hz)            : %s" % result["metrics"]["top5_doppler_bins_Hz"])
    print("outputs: 001_result.json, 001_range_slowtime.png, 001_microdoppler.png")


if __name__ == "__main__":
    main()
