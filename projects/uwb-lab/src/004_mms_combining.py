"""
Practice #004 - IEEE 802.15.4ab MMS fragment-combining trade-off
================================================================
Monte-Carlo comparison of coherent / incoherent / hybrid CIR combining
for Multi-Millisecond (MMS) UWB ranging.

Reference context (vendor white-paper level, NOT a claim of conformance):
  Calterah, "IEEE 802.15.4ab MMS UWB joint ranging", 2025:
  a ranging exchange is split into repeated 1 ms fragments; the receiver
  accumulates CIRs across fragments to improve link budget and robustness.
  RSF = ranging sequence fragment, RIF = ranging integrity fragment.
  The paper does NOT publish a coherent/non-coherent combining curve, so
  this script fills that gap with an explicit, reproducible signal model.

Model per fragment k = 0..K-1 (complex baseband):
    z_k = a_k * exp(j*phi_k) + w_k,     w_k ~ CN(0, sigma^2)
  sigma^2 = 1, so single-fragment SNR = a_k^2 (linear).

Detectors (H0 threshold calibrated by Monte Carlo at Pfa = 1e-3):
  single      : |z_0|^2
  coherent    : |sum_k z_k|^2
  incoherent  : sum_k |z_k|^2
  hybrid_g    : sum_groups |sum_{k in group} z_k|^2

Scenarios:
  ideal       : a_k = A, phi_k = 0
  phase20     : phi_k ~ N(0, 20 deg^2)
  fade25      : each fragment independently deep-faded to 0.1*A with p=0.25
  nlos20      : each fragment independently adds a wrong-path complex
                component of amplitude 0.8*A and uniform phase with p=0.20

Run:
  python 004_mms_combining.py
Outputs:
  004_result.json, 004_pd_curves.csv, 004_pd_ideal.png,
  004_pd_phase20.png, 004_pd_fade25.png, 004_pd_nlos20.png,
  004_gain_vs_fragments.png

Zero third-party dependencies (Python standard library only).
"""

import csv
import json
import math
import os
import random
import struct
import zlib

OUT_DIR = os.path.dirname(os.path.abspath(__file__))

K = 16
PFA = 1e-3
N_TRIALS = 10000
SNR_DB = [-10.0, -7.5, -5.0, -2.5, 0.0, 2.5, 5.0, 7.5, 10.0]
SEED = 20261223

STRATEGIES = [
    ("single", 1),
    ("coherent", K),
    ("incoherent", K),
    ("hybrid4", K),
    ("hybrid8", K),
]
GROUP_SIZE = {"hybrid4": 4, "hybrid8": 8}

SCENARIOS = ["ideal", "phase20", "fade25", "nlos20"]

COLORS = {
    "single": (120, 120, 120),
    "coherent": (210, 55, 45),
    "incoherent": (35, 120, 190),
    "hybrid4": (40, 165, 120),
    "hybrid8": (240, 175, 40),
}


# ------------------------------------------------------------------ utilities
def cn(rng):
    """Circularly symmetric complex Gaussian noise with E|w|^2 = 1."""
    return complex(rng.gauss(0.0, math.sqrt(0.5)),
                   rng.gauss(0.0, math.sqrt(0.5)))


def stats(zs, strategy):
    if strategy == "single":
        return abs(zs[0]) ** 2
    if strategy == "coherent":
        return abs(sum(zs)) ** 2
    if strategy == "incoherent":
        return sum(abs(z) ** 2 for z in zs)
    g = GROUP_SIZE[strategy]
    return sum(abs(sum(zs[i:i + g])) ** 2 for i in range(0, len(zs), g))


def percentile(sorted_vals, q):
    """Linear-interpolated quantile of an already sorted list."""
    if not sorted_vals:
        raise ValueError("empty sample")
    pos = q * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    f = pos - lo
    return sorted_vals[lo] * (1 - f) + sorted_vals[hi] * f


def make_fragments(rng, amp, scenario):
    """Generate K fragment observations under H1 or H0 (amp=0 -> H0)."""
    zs = []
    for _ in range(K):
        a = amp
        phi = 0.0
        if amp > 0:
            if scenario == "phase20":
                phi = rng.gauss(0.0, math.radians(20.0))
            elif scenario == "fade25" and rng.random() < 0.25:
                a *= 0.1
            elif scenario == "nlos20" and rng.random() < 0.20:
                phi += rng.uniform(-math.pi, math.pi)
                a *= 0.8
        z = a * complex(math.cos(phi), math.sin(phi)) + cn(rng)
        zs.append(z)
    return zs


def calibrate_threshold(strategy, n=N_TRIALS, seed=SEED):
    rng = random.Random(seed)
    null = sorted(stats(make_fragments(rng, 0.0, "ideal"), strategy)
                  for _ in range(n))
    return percentile(null, 1.0 - PFA)


def detection_probability(strategy, snr_db, scenario, threshold,
                          n=N_TRIALS, seed=SEED):
    rng = random.Random(seed)
    amp = math.sqrt(10.0 ** (snr_db / 10.0))
    hit = 0
    for _ in range(n):
        if stats(make_fragments(rng, amp, scenario), strategy) > threshold:
            hit += 1
    return hit / n


def pd50(curve):
    """curve = [(snr_db, pd), ...]; linear interpolation of first Pd>=0.5."""
    for (s0, p0), (s1, p1) in zip(curve, curve[1:]):
        if p0 < 0.5 <= p1 and p1 > p0:
            return s0 + (0.5 - p0) * (s1 - s0) / (p1 - p0)
    if curve and curve[0][1] >= 0.5:
        return curve[0][0]
    return None


# ---------------------------------------------------------------- PNG plotting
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


def new_canvas(w=820, h=520, bg=(255, 255, 255)):
    return [[bg[0], bg[1], bg[2]] * w for _ in range(h)]


def put(rows, x, y, color):
    h, w = len(rows), len(rows[0]) // 3
    if 0 <= x < w and 0 <= y < h:
        o = x * 3
        rows[y][o:o + 3] = list(color)


def line(rows, x0, y0, x1, y1, color, width=2):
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


def plot_pd(curves, path, title_note=""):
    """curves: list of (strategy, [(snr_db, pd), ...])."""
    w, h = 820, 520
    left, right, top, bottom = 70, 790, 45, 455
    rows = new_canvas(w, h)
    grid = (225, 228, 232)
    axis = (70, 75, 82)
    # y grid: Pd 0..1
    for i in range(6):
        pd = i / 5.0
        y = bottom - int(pd * (bottom - top))
        line(rows, left, y, right, y, grid, 1)
    # x grid: SNR -10..10
    for s in SNR_DB:
        x = left + int((s - SNR_DB[0]) / (SNR_DB[-1] - SNR_DB[0]) * (right - left))
        line(rows, x, top, x, bottom, grid, 1)
    line(rows, left, top, left, bottom, axis, 2)
    line(rows, left, bottom, right, bottom, axis, 2)
    # curves
    for name, curve in curves:
        pts = []
        for s, p in curve:
            x = left + int((s - SNR_DB[0]) / (SNR_DB[-1] - SNR_DB[0]) * (right - left))
            y = bottom - int(p * (bottom - top))
            pts.append((x, y))
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            line(rows, x0, y0, x1, y1, COLORS[name], 3)
        for x, y in pts:
            for ox in range(-3, 4):
                for oy in range(-3, 4):
                    put(rows, x + ox, y + oy, COLORS[name])
    # legend swatches (labels live in JSON / report to keep renderer dependency-free)
    for i, (name, _) in enumerate(curves):
        x = left + 20 + i * 140
        line(rows, x, 485, x + 24, 485, COLORS[name], 4)
    write_png_rgb(path, w, h, rows)


def plot_gain(gain_curve, path):
    """K vs Pd50 SNR (dB), with the ideal 10log10(K) reference."""
    w, h = 820, 520
    left, right, top, bottom = 70, 790, 45, 455
    rows = new_canvas(w, h)
    grid, axis = (225, 228, 232), (70, 75, 82)
    ks = [r["K"] for r in gain_curve]
    xmap = {k: left + int((math.log2(k) / math.log2(max(ks))) * (right - left)) for k in ks}
    ymin, ymax = -6.0, 10.0
    def ymap(v):
        return bottom - int((v - ymin) / (ymax - ymin) * (bottom - top))
    for v in range(-6, 11, 2):
        y = ymap(v)
        line(rows, left, y, right, y, grid, 1)
    for k in ks:
        line(rows, xmap[k], top, xmap[k], bottom, grid, 1)
    line(rows, left, top, left, bottom, axis, 2)
    line(rows, left, bottom, right, bottom, axis, 2)
    # ideal reference: single-fragment Pd50 - 10log10(K)
    base = gain_curve[0]["coherent_pd50_snr_db"]
    ref = [(xmap[r["K"]], ymap(base - r["ideal_10log10K_dB"])) for r in gain_curve]
    for a, b in zip(ref, ref[1:]):
        line(rows, a[0], a[1], b[0], b[1], (150, 150, 150), 2)
    for key, color in (("coherent_pd50_snr_db", COLORS["coherent"]),
                       ("incoherent_pd50_snr_db", COLORS["incoherent"])):
        pts = [(xmap[r["K"]], ymap(r[key])) for r in gain_curve]
        for a, b in zip(pts, pts[1:]):
            line(rows, a[0], a[1], b[0], b[1], color, 3)
        for x, y in pts:
            for ox in range(-3, 4):
                for oy in range(-3, 4):
                    put(rows, x + ox, y + oy, color)
    for i, (name, color) in enumerate((("coherent", COLORS["coherent"]),
                                        ("incoherent", COLORS["incoherent"]),
                                        ("10log10K_ref", (150, 150, 150)))):
        x = left + 20 + i * 230
        line(rows, x, 485, x + 25, 485, color, 4)
    write_png_rgb(path, w, h, rows)


# ---------------------------------------------------------------------- main
def main():
    thresholds = {name: calibrate_threshold(name) for name, _ in STRATEGIES}
    results = {}
    for scenario in SCENARIOS:
        results[scenario] = {}
        for name, _ in STRATEGIES:
            curve = []
            for snr in SNR_DB:
                pd = detection_probability(name, snr, scenario, thresholds[name],
                                           seed=SEED + int((snr + 10) * 10))
                curve.append((snr, pd))
            s50 = pd50(curve)
            results[scenario][name] = {
                "threshold": thresholds[name],
                "pd_curve": [{"snr_db": s, "pd": p} for s, p in curve],
                "pd50_snr_db": None if s50 is None else round(s50, 3),
            }

    # Ideal-AWGN gain vs number of fragments (coherent and incoherent)
    gain_curve = []
    for k in (1, 2, 4, 8, 16):
        # Inline small-K variant to avoid changing the global model.
        rng = random.Random(SEED + k)
        null = sorted(abs(sum(cn(rng) for _ in range(k))) ** 2 for _ in range(N_TRIALS))
        th_coh = percentile(null, 1 - PFA)
        null2 = sorted(sum(abs(cn(rng)) ** 2 for _ in range(k)) for _ in range(N_TRIALS))
        th_inc = percentile(null2, 1 - PFA)
        # Pd50 found by bisection at SNR in [-15, 15] dB
        def p50(which, th):
            lo, hi = -15.0, 15.0
            for _ in range(10):
                mid = (lo + hi) / 2
                amp = math.sqrt(10 ** (mid / 10))
                hits = 0
                for _ in range(3000):
                    zs = [amp + cn(rng) for _ in range(k)]
                    v = abs(sum(zs)) ** 2 if which == "coherent" else sum(abs(z) ** 2 for z in zs)
                    hits += v > th
                if hits / 3000.0 >= 0.5:
                    hi = mid
                else:
                    lo = mid
            return (lo + hi) / 2
        gain_curve.append({
            "K": k,
            "ideal_10log10K_dB": round(10 * math.log10(k), 3),
            "coherent_pd50_snr_db": round(p50("coherent", th_coh), 3),
            "incoherent_pd50_snr_db": round(p50("incoherent", th_inc), 3),
        })

    out = {
        "practice_id": "004",
        "topic": "MMS CIR combining: coherent vs incoherent vs hybrid",
        "model": {
            "K_fragments": K, "Pfa": PFA, "MC_trials": N_TRIALS,
            "snr_definition": "single-fragment SNR = |a|^2 / sigma^2, sigma^2=1",
            "scenarios": SCENARIOS,
            "strategies": [s for s, _ in STRATEGIES],
            "caveat": "Complex-baseband single-path detection model. Not an 802.15.4ab "
                      "conformance test; RSF/RIF timing, STS, synchronization and ranging "
                      "bias are deliberately excluded.",
        },
        "results": results,
        "ideal_gain_vs_K": gain_curve,
        "notes": [
            "Non-coherent energy detection DOES gain with K (diversity), but loses "
            "phase information; do not confuse it with 'no integration gain'.",
            "The relevant question is detection Pd at fixed Pfa, not raw post-combining "
            "SNR, because detectors have different threshold distributions.",
            "Phase noise primarily attacks full coherent combining; group size is the "
            "engineering knob between coherence loss and integration gain.",
            "Deep fading and NLOS are modeled as independent fragment impairments; a "
            "correlated blockage event over the whole MMS exchange would look different.",
            "Monte Carlo precision: at Pfa=1e-3 with 10,000 null trials only about 10 "
            "exceedances estimate the threshold, so Pd50 values carry roughly +/-0.2-0.5 dB "
            "uncertainty. Small differences between strategies should not be over-read.",
        ],
    }
    with open(os.path.join(OUT_DIR, "004_result.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    with open(os.path.join(OUT_DIR, "004_pd_curves.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f)
        wr.writerow(["scenario", "strategy", "snr_db", "pd", "threshold"])
        for sc in SCENARIOS:
            for name, _ in STRATEGIES:
                r = results[sc][name]
                for pt in r["pd_curve"]:
                    wr.writerow([sc, name, pt["snr_db"], pt["pd"], r["threshold"]])

    for sc in SCENARIOS:
        curves = [(name, [(p["snr_db"], p["pd"]) for p in results[sc][name]["pd_curve"]])
                  for name, _ in STRATEGIES]
        plot_pd(curves, os.path.join(OUT_DIR, "004_pd_%s.png" % sc))

    # Gain-vs-K plot: true axes (K vs Pd50 SNR in dB)
    plot_gain(gain_curve, os.path.join(OUT_DIR, "004_gain_vs_fragments.png"))

    print("== Practice #004: MMS combining ==")
    for sc in SCENARIOS:
        print("\n[%s] Pd50 SNR (dB), lower is better" % sc)
        base = results[sc]["single"]["pd50_snr_db"]
        for name, _ in STRATEGIES:
            v = results[sc][name]["pd50_snr_db"]
            gain = None if v is None or base is None else base - v
            print("  %-11s pd50=%6.2f  gain=%s" %
                  (name, v, "n/a" if gain is None else "%6.2f dB" % gain))
    print("\n[ideal] gain vs K")
    for r in gain_curve:
        print("  K=%2d  coherent=%6.2f dB  incoherent=%6.2f dB  theory=%5.2f dB" %
              (r["K"], r["coherent_pd50_snr_db"],
               r["incoherent_pd50_snr_db"], r["ideal_10log10K_dB"]))
    print("\noutputs: 004_result.json, 004_pd_curves.csv, 004_pd_*.png, 004_gain_vs_fragments.png")


if __name__ == "__main__":
    main()
