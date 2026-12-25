"""
Practice #005 - Mamba/SSM for radar HAR: reproducibility audit + core probe
=========================================================================
This is deliberately NOT a claim of reproducing MDMamba's 94.38% / 97.76%.
It does two honest things in an environment without torch/numpy:

  1) Records what a full reproduction requires (code, data, dependencies,
     split protocol, leakage risks).
  2) Implements the input-dependent S6 selective-scan recurrence in pure
     Python and probes whether it preserves class information in synthetic
     micro-Doppler-like sequences, compared with a fixed-dt SSM and simple
     statistics. Weights are random/fixed; this is a mechanism probe, not
     a trained accuracy benchmark.

Full-reproduction references:
  MDMamba: Digital Signal Processing (2026), 10.1016/j.dsp.2026.106523
  RadMamba official code: https://github.com/lab-emi/AIRHAR
  DIAT-muRadHAR: IEEE DataPort / OpenDataLab, CW 10 GHz, 6 classes,
                 3780 samples (paper protocol; subject labels unverified)

Run:
  python 005_mamba_scan_radar_har.py
Outputs:
  005_result.json, 005_scan_response.png, 005_classification.png
"""

import json
import math
import os
import random
import statistics
import struct
import zlib

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
T = 128
D = 4
N_SAMPLES = 60
CLASSES = ["walk", "jog", "crawl", "punch", "throw", "jump"]
SEED = 20261223


# --------------------------------------------------------------- S6 recurrence
def softplus(x):
    return math.log1p(math.exp(x)) if x < 30 else x


def scan_selective(xs, fixed_dt=None):
    """Scalar-state selective SSM, applied independently to each channel.

    h_t = exp(dt_t*A) * h_{t-1} + dt_t * B_t * x_t
    y_t = C_t * h_t
    dt_t = softplus(0.7*x_t + 0.15)  (input-dependent) unless fixed_dt given
    B_t = 0.35 + 0.20*tanh(x_t)
    C_t = 0.55 + 0.25*tanh(x_t)
    """
    A = -0.9
    h = [0.0] * D
    ys, dts, states = [], [], []
    for t in range(T):
        dt_row, y_row = [], []
        for d in range(D):
            x = xs[t][d]
            dt = fixed_dt if fixed_dt is not None else softplus(0.7 * x + 0.15)
            B = 0.35 + 0.20 * math.tanh(x)
            C = 0.55 + 0.25 * math.tanh(x)
            h[d] = math.exp(dt * A) * h[d] + dt * B * x
            y_row.append(C * h[d])
            dt_row.append(dt)
        ys.append(y_row)
        dts.append(dt_row)
        states.append(list(h))
    return ys, dts, states


def statistical_features(xs):
    flat = [v for row in xs for v in row]
    mean = statistics.fmean(flat)
    var = statistics.pvariance(flat)
    std = math.sqrt(var)
    zc = sum(1 for a, b in zip(flat, flat[1:]) if a * b < 0) / max(1, len(flat) - 1)
    kurt = sum((v - mean) ** 4 for v in flat) / max(1e-12, len(flat) * var ** 2)
    # channel energy ratio and temporal envelope skew
    energies = [sum(row[d] ** 2 for row in xs) for d in range(D)]
    etot = sum(energies) or 1.0
    band_ratio = max(energies) / etot
    env = [sum(v * v for v in row) for row in xs]
    emean = statistics.fmean(env)
    env_skew = sum((e - emean) ** 3 for e in env) / max(1e-12, len(env)) / max(1e-12, statistics.pvariance(env) ** 1.5)
    return [mean, std, zc, kurt, band_ratio, env_skew]


def scan_features(xs, fixed_dt=None):
    ys, dts, states = scan_selective(xs, fixed_dt=fixed_dt)
    flat_y = [v for row in ys for v in row]
    flat_dt = [v for row in dts for v in row]
    base = statistical_features(xs)
    extra = [
        statistics.fmean(flat_y),
        statistics.pstdev(flat_y),
        max(flat_y),
        min(flat_y),
        statistics.fmean(flat_dt),
        statistics.pstdev(flat_dt),
        states[-1][0],
        sum(states[-1]) / D,
    ]
    return base + extra


# --------------------------------------------------------- synthetic radar data
def base_signal(cls, rng):
    """Normalized slow-time micro-Doppler-like envelope, 128 samples."""
    fscale = rng.uniform(0.85, 1.15)
    phase = rng.uniform(0, 2 * math.pi)
    amp = rng.uniform(0.8, 1.2)
    sig = []
    for t in range(T):
        tn = t / T
        if cls == "walk":
            v = math.sin(2 * math.pi * 2 * fscale * tn + phase) + 0.4 * math.sin(4 * math.pi * 2 * fscale * tn)
        elif cls == "jog":
            v = math.sin(2 * math.pi * 4 * fscale * tn + phase) + 0.5 * math.sin(2 * math.pi * 8 * fscale * tn)
        elif cls == "crawl":
            v = math.sin(2 * math.pi * 0.7 * fscale * tn + phase) * (0.6 + 0.4 * tn)
        elif cls == "punch":
            period = max(10, int(16 * fscale))
            v = sum(math.exp(-((t - (p + phase * 3)) / 2.5) ** 2) for p in range(period, T, period))
        elif cls == "throw":
            c = int(80 + rng.uniform(-6, 6))
            v = math.exp(-((t - c) / 5.0) ** 2) + 0.25 * math.sin(2 * math.pi * tn + phase)
        elif cls == "jump":
            c = int(64 + rng.uniform(-4, 4))
            v = 1.4 * math.exp(-((t - c) / 9.0) ** 2) * math.sin(2 * math.pi * 5 * tn + phase)
        else:
            raise ValueError(cls)
        sig.append(amp * v + rng.gauss(0, 0.06))
    return sig


def make_sample(cls, rng):
    s = base_signal(cls, rng)
    xs = []
    for t in range(T):
        row = []
        for d in range(D):
            # Different Doppler/channel projections of the same envelope.
            if d % 2 == 0:
                row.append(s[t] * math.cos(2 * math.pi * (d + 1) * 0.03 * t))
            else:
                row.append(s[t] * math.sin(2 * math.pi * (d + 1) * 0.03 * t))
        xs.append(row)
    return xs


def stratified_split(samples, rng, frac=0.3):
    train, test = [], []
    for c in CLASSES:
        idx = list(range(N_SAMPLES))
        rng.shuffle(idx)
        ntest = int(N_SAMPLES * frac)
        for j, i in enumerate(idx):
            (test if j < ntest else train).append((c, samples[c][i]))
    return train, test


def standardize_fit(train_feats):
    nfeat = len(train_feats[0][1])
    means = [statistics.fmean(f[j] for _, f in train_feats) for j in range(nfeat)]
    stds = []
    for j in range(nfeat):
        sd = statistics.pstdev(f[j] for _, f in train_feats)
        stds.append(sd if sd > 1e-9 else 1.0)
    return means, stds


def apply_std(feats, means, stds):
    return [(v - m) / s for v, m, s in zip(feats, means, stds)]


def nearest_centroid(train, test):
    means, stds = standardize_fit(train)
    cents = {}
    for c in CLASSES:
        fs = [apply_std(f, means, stds) for label, f in train if label == c]
        cents[c] = [statistics.fmean(f[j] for f in fs) for j in range(len(fs[0]))]
    correct, total, preds = 0, 0, {c: [0, 0] for c in CLASSES}
    for label, f in test:
        v = apply_std(f, means, stds)
        dist = {c: sum((a - b) ** 2 for a, b in zip(v, cent)) for c, cent in cents.items()}
        pred = min(dist, key=dist.get)
        correct += pred == label
        total += 1
        preds[label][1] += 1
        preds[label][0] += pred == label
    return correct / total, {c: (preds[c][0] / preds[c][1]) for c in CLASSES}


# ------------------------------------------------------------------ PNG plot
def _chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def write_png_rgb(path, w, h, rows):
    raw = b"".join(b"\x00" + bytes(r) for r in rows)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
           + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def canvas(w=820, h=420):
    return [[255, 255, 255] * w for _ in range(h)]


def put(rows, x, y, color):
    if 0 <= x < len(rows[0]) // 3 and 0 <= y < len(rows):
        rows[y][x * 3:x * 3 + 3] = list(color)


def draw_line(rows, x0, y0, x1, y1, color, width=2):
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err = dx + dy
    while True:
        for ox in range(-(width // 2), width // 2 + 1):
            for oy in range(-(width // 2), width // 2 + 1):
                put(rows, x0 + ox, y0 + oy, color)
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def plot_series(path, series, ymin=None, ymax=None):
    """series = [(name, color, values)]."""
    w, h = 820, 420
    left, right, top, bottom = 65, 790, 35, 355
    rows = canvas(w, h)
    allv = [v for _, _, vals in series for v in vals]
    lo = min(allv) if ymin is None else ymin
    hi = max(allv) if ymax is None else ymax
    rng = max(hi - lo, 1e-9)
    for i in range(6):
        y = bottom - int(i / 5 * (bottom - top))
        draw_line(rows, left, y, right, y, (228, 231, 235), 1)
    for i, (name, color, vals) in enumerate(series):
        pts = []
        for j, v in enumerate(vals):
            x = left + int(j / max(1, len(vals) - 1) * (right - left))
            y = bottom - int((v - lo) / rng * (bottom - top))
            pts.append((x, y))
        for a, b in zip(pts, pts[1:]):
            draw_line(rows, a[0], a[1], b[0], b[1], color, 3)
        lx = left + 20 + i * 230
        draw_line(rows, lx, 385, lx + 25, 385, color, 4)
    write_png_rgb(path, w, h, rows)


# ---------------------------------------------------------------------- main
def main():
    rng = random.Random(SEED)
    samples = {c: [make_sample(c, rng) for _ in range(N_SAMPLES)] for c in CLASSES}
    feature_sets = {
        "selective": {c: [scan_features(x) for x in samples[c]] for c in CLASSES},
        "fixed_dt": {c: [scan_features(x, fixed_dt=0.7) for x in samples[c]] for c in CLASSES},
        "statistical": {c: [statistical_features(x) for x in samples[c]] for c in CLASSES},
    }
    method_scores = {m: [] for m in feature_sets}
    per_class = {m: {c: [] for c in CLASSES} for m in feature_sets}
    for seed in range(5):
        r = random.Random(1000 + seed)
        train_idx = {c: list(range(N_SAMPLES)) for c in CLASSES}
        for c in CLASSES:
            r.shuffle(train_idx[c])
        for method, fs in feature_sets.items():
            train = [(c, fs[c][i]) for c in CLASSES for i in train_idx[c][18:]]
            test = [(c, fs[c][i]) for c in CLASSES for i in train_idx[c][:18]]
            acc, pc = nearest_centroid(train, test)
            method_scores[method].append(acc)
            for c in CLASSES:
                per_class[method][c].append(pc[c])

    # Selectivity probe: background + one impulse. Compare selective vs fixed dt.
    probe = []
    for t in range(T):
        bg = 0.05 * math.sin(2 * math.pi * 0.7 * t / T)
        impulse = math.exp(-((t - 64) / 4.0) ** 2)
        probe.append([bg + impulse] + [bg + 0.5 * impulse] * (D - 1))
    y_sel, dt_sel, _ = scan_selective(probe)
    y_fix, _, _ = scan_selective(probe, fixed_dt=0.7)
    sel0 = [row[0] for row in y_sel]
    fix0 = [row[0] for row in y_fix]
    bg_rms = math.sqrt(statistics.fmean(v * v for v in sel0[:45]))
    event_peak = max(sel0[60:75])
    fixed_bg = math.sqrt(statistics.fmean(v * v for v in fix0[:45]))
    fixed_peak = max(fix0[60:75])

    summary = {}
    for m, scores in method_scores.items():
        summary[m] = {
            "accuracy_mean": round(statistics.fmean(scores), 4),
            "accuracy_std": round(statistics.pstdev(scores), 4),
            "per_class_recall_mean": {
                c: round(statistics.fmean(per_class[m][c]), 4) for c in CLASSES
            },
        }

    out = {
        "practice_id": "005",
        "topic": "Mamba/SSM radar HAR: reproducibility audit + selective-scan mechanism probe",
        "honesty_boundary": "Not a reproduction of MDMamba accuracy. Random/fixed weights, "
                            "synthetic micro-Doppler-like sequences, nearest-centroid readout. "
                            "The result tests whether the recurrence preserves discriminative "
                            "information, not whether a trained Mamba beats a trained CNN.",
        "reproducibility_audit": {
            "MDMamba": {
                "doi": "10.1016/j.dsp.2026.106523",
                "official_code_found": False,
                "search_date": "2026-12-23",
                "reported": "IR-UWB 94.38%, 1.23M params, 12.56M FLOPs; DIAT-uRadHAR 97.76%",
            },
            "RadMamba_official_code": {
                "url": "https://github.com/lab-emi/AIRHAR",
                "status": "Official PyTorch implementation; DIAT preprocessing and experiment scripts present",
                "tested_env": "PyTorch 2.5.1 / Ubuntu 24.04 LTS",
                "deps": ["numpy", "scipy", "pandas", "matplotlib", "tqdm", "adabound",
                         "einops", "h5py", "scikit-learn", "cv2", "torch"],
            },
            "DIAT_uRadHAR": {
                "radar": "X-band CW 10 GHz (paper protocol), not IR-UWB",
                "classes": 6,
                "samples": 3780,
                "subject_labels": "Unverified; community reproduction warns that subject-wise split "
                                  "may be impossible, making high accuracy optimistic",
                "download": "IEEE DataPort / OpenDataLab; not downloaded in this environment",
                "license": "Unknown / must be checked before redistribution",
            },
            "current_environment": "No torch, numpy, scipy, sklearn, cv2 installed",
            "verdict": "Full reproduction is feasible later in a separate CPU PyTorch environment, "
                       "but not in the zero-dependency runtime. Use RadMamba's official pipeline "
                       "as the SSM baseline; obtain MDMamba author code or reimplement from paper "
                       "before claiming a like-for-like comparison.",
        },
        "mechanism_probe": {
            "sequence_length": T,
            "channels": D,
            "classes": CLASSES,
            "samples_per_class": N_SAMPLES,
            "protocol": "5 repeated stratified 70/30 splits; feature standardization fit on train only; "
                        "nearest centroid; random/fixed SSM weights",
            "results": summary,
            "selectivity_probe": {
                "event_to_background_peak_ratio_selective": round(event_peak / max(bg_rms, 1e-12), 3),
                "event_to_background_peak_ratio_fixed_dt": round(fixed_peak / max(fixed_bg, 1e-12), 3),
                "mean_dt_background": round(statistics.fmean(v for row in dt_sel[:45] for v in row), 4),
                "mean_dt_event": round(statistics.fmean(v for row in dt_sel[60:75] for v in row), 4),
            },
            "complexity": {
                "Mamba_scan": "O(T*D*N), state memory O(D*N)",
                "self_attention": "O(T^2*D), KV memory O(T*D)",
                "T_values": [64, 128, 256, 512],
                "attention_to_scan_flop_ratio": [t for t in (64, 128, 256, 512)],
            },
        },
        "full_reproduction_plan": [
            "Create separate CPU environment: Python 3.11 + torch 2.5.1 + AIRHAR dependencies.",
            "Download DIAT-uRadHAR from IEEE DataPort; archive checksum, license and class counts.",
            "Run AIRHAR data_prepare.sh; log STFT/normalization, image size and split indices.",
            "Establish baselines: statistical+RF, small CNN, RadMamba official, MDMamba reimplementation.",
            "If subject labels are unavailable, report 5 random seeds mean+std and explicitly state "
            "that subject-wise generalization is unknown; do not compare 99%+ numbers naively.",
            "Report accuracy, macro-F1, params, FLOPs, CPU latency and memory together.",
            "Then port the best model to the same IR-UWB CIR / micro-Doppler domain as MDMamba; "
            "CW DIAT accuracy does not prove UWB transfer.",
        ],
        "notes": [
            "The important reproducibility risk is not the Mamba formula; it is dataset split, "
            "preprocessing and metric protocol.",
            "Input-dependent dt is the selection mechanism: large input -> large dt -> faster "
            "state update. A fixed-dt SSM is content-blind even if it has the same recurrence.",
            "Do not compare random-weight probe accuracy with trained-paper accuracy.",
        ],
    }
    with open(os.path.join(OUT_DIR, "005_result.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    plot_series(os.path.join(OUT_DIR, "005_scan_response.png"), [
        ("selective", (215, 60, 45), sel0),
        ("fixed_dt", (40, 120, 190), fix0),
    ])
    plot_series(os.path.join(OUT_DIR, "005_classification.png"), [
        ("selective", (215, 60, 45), method_scores["selective"]),
        ("fixed_dt", (40, 120, 190), method_scores["fixed_dt"]),
        ("statistical", (40, 165, 120), method_scores["statistical"]),
    ], ymin=0.0, ymax=1.0)

    print("== Practice #005: Mamba/SSM radar HAR ==")
    print("NOTE: mechanism probe only; NOT MDMamba reproduction")
    for m in feature_sets:
        r = summary[m]
        print("  %-11s accuracy %.3f +/- %.3f" %
              (m, r["accuracy_mean"], r["accuracy_std"]))
    p = out["mechanism_probe"]["selectivity_probe"]
    print("  event/background peak ratio: selective %.2f, fixed-dt %.2f" %
          (p["event_to_background_peak_ratio_selective"],
           p["event_to_background_peak_ratio_fixed_dt"]))
    print("  mean dt: background %.3f, event %.3f" %
          (p["mean_dt_background"], p["mean_dt_event"]))
    print("outputs: 005_result.json, 005_scan_response.png, 005_classification.png")


if __name__ == "__main__":
    main()
