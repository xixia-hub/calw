"""
Practice #002 - CFAR detector comparison under multi-target / clutter-edge /
spread-target conditions (zero dependency, Python stdlib only)
========================================================================
Motivation: Practice #001 showed CA-CFAR fails when a spread target (or a
strong neighbour) pollutes the training cells. This practice makes that
failure quantitative and compares four detectors at the SAME design Pfa:

  CA-CFAR        cell averaging (analytic threshold factor)
  OS-CFAR        ordered statistic (analytic factor, k = rank)
  GO-CFAR        greatest-of leading/lagging windows (numerically calibrated)
  Clutter-map    per-bin slow-time background map (analytic factor)

Theory used for the analytic factors (exponential / square-law-detected
power, i.e. Rayleigh amplitude, homogeneous noise with N reference cells):

  CA : Pfa = (1 + alpha/N)^(-N)          -> alpha = N*(Pfa^(-1/N) - 1)
  OS : Pfa = prod_{i=0}^{k-1} (N-i)/(N-i+T)   -> T solved by bisection
  CM : Pfa = (1 + beta/M)^(-M)          -> beta = M*(Pfa^(-1/M) - 1)
       (M = number of historical frames used to build the map)

OS-CFAR Pfa expression and k=0.75N default are from the standard
OS-CFAR formulation (Rohling 1983); see the discussion in the weekly report.

ALL DATA ARE SYNTHETIC. No measured CIR or radar data are used.
Outputs: 002_result.json, 002_scenarios.png
Run: python 002_cfar_compare.py
"""

import json
import math
import os
import random
import struct
import zlib

# ---------------------------------------------------------------- parameters
N_PROF = 220          # 1-D range profile length (range bins)
TRAIN = 8             # training cells per side -> N = 16 reference cells
N_REF = 2 * TRAIN
GUARD = 2             # guard cells per side (default)
PFA = 1e-3            # design probability of false alarm
M_MAP = 32            # historical frames for clutter-map
SWERLING1 = True      # fluctuating target model for Pd curves
OUT_DIR = os.path.dirname(os.path.abspath(__file__))


# ------------------------------------------------------------ threshold maths
def ca_factor(pfa, n=N_REF):
    return n * (pfa ** (-1.0 / n) - 1.0)


def os_pfa(T, k, n=N_REF):
    p = 1.0
    for i in range(k):
        p *= (n - i) / (n - i + T)
    return p


def os_factor(pfa, k, n=N_REF):
    """Solve Pfa(T) = pfa by bisection (Pfa is strictly decreasing in T)."""
    lo, hi = 0.0, 1.0
    while os_pfa(hi, k, n) > pfa:
        hi *= 2.0
        if hi > 1e12:
            raise RuntimeError("OS-CFAR factor diverged")
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if os_pfa(mid, k, n) > pfa:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def cm_factor(pfa, m=M_MAP):
    return m * (pfa ** (-1.0 / m) - 1.0)


# ------------------------------------------------------------ reference cells
def ref_cells(profile, i, train=TRAIN, guard=GUARD):
    n = len(profile)
    lead, lag = [], []
    for d in range(guard + 1, guard + train + 1):
        j = i - d
        if 0 <= j < n:
            lead.append(profile[j])
        j = i + d
        if 0 <= j < n:
            lag.append(profile[j])
    return lead, lag


def valid_bins(train=TRAIN, guard=GUARD, n=N_PROF):
    """Bins where BOTH reference windows are complete (=> constant N)."""
    edge = train + guard
    return range(edge, n - edge)


# ------------------------------------------------------------------- detectors
def thr_ca(profile, i, alpha, train=TRAIN, guard=GUARD):
    lead, lag = ref_cells(profile, i, train, guard)
    if len(lead) + len(lag) < 4:
        return float("inf")
    return alpha * (sum(lead) + sum(lag)) / (len(lead) + len(lag))


def thr_os(profile, i, T, k, train=TRAIN, guard=GUARD):
    lead, lag = ref_cells(profile, i, train, guard)
    cells = lead + lag
    if len(cells) < 4:
        return float("inf")
    cells.sort()
    return T * cells[min(k, len(cells)) - 1]


def thr_go(profile, i, alpha_go, train=TRAIN, guard=GUARD):
    lead, lag = ref_cells(profile, i, train, guard)
    if len(lead) < 2 or len(lag) < 2:
        return float("inf")
    return alpha_go * max(sum(lead) / len(lead), sum(lag) / len(lag))


def detect(profile, thr_func, bins=None):
    if bins is None:
        bins = valid_bins()
    return [i for i in bins if profile[i] > thr_func(profile, i)]


# --------------------------------------------------------------- data models
def exp_power(rng, mean=1.0):
    """Exponential power sample == square-law detector on Rayleigh amplitude."""
    return rng.expovariate(1.0 / mean)


def homogeneous(rng, n=N_PROF, mean=1.0):
    return [exp_power(rng, mean) for _ in range(n)]


def add_target(profile, rng, bin_idx, snr_db, swerling=SWERLING1):
    """Swerling I: target+noise power ~ Exp(1+SNR); deterministic: +SNR."""
    snr = 10 ** (snr_db / 10.0)
    if swerling:
        profile[bin_idx] = rng.expovariate(1.0 / (1.0 + snr))
    else:
        profile[bin_idx] += snr


def clutter_edge(rng, split=110, low=1.0, high=100.0):
    return [exp_power(rng, low if k < split else high) for k in range(N_PROF)]


def spread_target(profile, rng, centre=110, width=9, snr_db=12.0):
    snr = 10 ** (snr_db / 10.0)
    for k in range(centre - width // 2, centre + width // 2 + 1):
        if 0 <= k < len(profile):
            profile[k] = rng.expovariate(1.0 / (1.0 + snr))


# ------------------------------------------------------- calibrations & tests
def measure_pfa(detector, thr_func, trials=250, seed=7001):
    """Empirical false-alarm rate on pure homogeneous noise."""
    rng = random.Random(seed)
    bins = list(valid_bins())
    fa = 0
    total = 0
    for _ in range(trials):
        p = homogeneous(rng)
        for i in bins:
            if p[i] > thr_func(p, i):
                fa += 1
            total += 1
    return fa / total


def calibrate_go(pfa=PFA, trials=900, seed=7100):
    """Numerically calibrate GO-CFAR factor to the design Pfa (no closed form).

    Common random numbers: every bisection step restarts the RNG at the same
    seed, so alpha values are compared on identical noise realisations. This
    keeps the calibration noise low enough for a 22-step bisection.
    """
    bins_lo = list(valid_bins())[:24]     # subset for speed, still homogeneous
    def empirical(alpha):
        rng = random.Random(seed)
        fa = 0
        tot = 0
        for _ in range(trials):
            p = homogeneous(rng)
            for i in bins_lo:
                if p[i] > thr_go(p, i, alpha):
                    fa += 1
                tot += 1
        return fa / tot
    lo, hi = 0.1, 200.0
    for _ in range(22):
        mid = math.sqrt(lo * hi)
        if empirical(mid) > pfa:
            lo = mid
        else:
            hi = mid
    a = math.sqrt(lo * hi)
    return a, empirical(a)


def clutter_map_realM_pfa(beta, trials=400, seed=7600):
    """Empirical Pfa when the map is ESTIMATED from M historical noise frames
    (instead of the ideal known-mean map). Exposes clutter-map calibration bias.
    """
    rng = random.Random(seed)
    bins = list(valid_bins())
    fa = tot = 0
    for _ in range(trials):
        p = homogeneous(rng)
        mp = [0.0] * N_PROF
        for _ in range(M_MAP):
            h = homogeneous(rng)
            for k in bins:
                mp[k] += h[k] / M_MAP
        for i in bins:
            if p[i] > beta * mp[i]:
                fa += 1
            tot += 1
    return fa / tot


def pd_curve(thr_func, snr_list, trials=400, seed=7200, target_bin=110):
    """Detection probability vs SNR for a single Swerling I target."""
    rng = random.Random(seed)
    out = {}
    for snr_db in snr_list:
        hits = 0
        for _ in range(trials):
            p = homogeneous(rng)
            add_target(p, rng, target_bin, snr_db)
            if p[target_bin] > thr_func(p, target_bin):
                hits += 1
        out[snr_db] = hits / trials
    return out


def pd_at_half(curve):
    """Interpolate SNR (dB) where Pd = 0.5."""
    xs = sorted(curve)
    for a, b in zip(xs, xs[1:]):
        ya, yb = curve[a], curve[b]
        if ya <= 0.5 <= yb and yb > ya:
            return a + (0.5 - ya) * (b - a) / (yb - ya)
    return None


# -------------------------------------------------------------- fixed scenes
def scene_multitarget(seed=7301):
    """Strong interferers at 60 and 66, weak target at 62 (between them)."""
    rng = random.Random(seed)
    p = homogeneous(rng)
    add_target(p, rng, 60, 20.0, swerling=False)
    add_target(p, rng, 66, 20.0, swerling=False)
    add_target(p, rng, 62, 12.0, swerling=False)
    return p


def scene_edge(seed=7401):
    return clutter_edge(random.Random(seed))


def scene_spread(seed=7501):
    rng = random.Random(seed)
    p = homogeneous(rng)
    spread_target(p, rng)
    return p


def masking_rate(thr_func, trials=300, seed=7302, weak_bin=62):
    """How often the weak target between two strong interferers is detected."""
    rng = random.Random(seed)
    hits = 0
    for _ in range(trials):
        p = homogeneous(rng)
        add_target(p, rng, 60, 20.0, swerling=False)
        add_target(p, rng, 66, 20.0, swerling=False)
        add_target(p, rng, weak_bin, 12.0, swerling=False)
        if p[weak_bin] > thr_func(p, weak_bin):
            hits += 1
    return hits / trials


def edge_false_alarms(thr_func, trials=300, seed=7402):
    """False alarms on the LOW-clutter side near the edge (classic OS-CFAR pain)."""
    rng = random.Random(seed)
    low_side, high_side = 0, 0
    for _ in range(trials):
        p = clutter_edge(rng)
        for i in range(100, 110):
            if p[i] > thr_func(p, i):
                low_side += 1
        for i in range(110, 125):
            if p[i] > thr_func(p, i):
                high_side += 1
    return {"fa_low_side_per_frame": low_side / trials / 10,
            "fa_high_side_per_frame": high_side / trials / 15}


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


class Canvas:
    def __init__(self, w, h, bg=(250, 250, 252)):
        self.w, self.h = w, h
        self.buf = [list(bg) * w for _ in range(h)]

    def px(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.buf[y][3 * x:3 * x + 3] = list(c)

    def line(self, x0, y0, x1, y1, c, width=1):
        steps = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
        for s in range(steps + 1):
            x = x0 + (x1 - x0) * s / steps
            y = y0 + (y1 - y0) * s / steps
            for dx in range(width):
                for dy in range(width):
                    self.px(int(x) + dx, int(y) + dy, c)

    def vline(self, x, c, width=1):
        for y in range(self.h):
            for dx in range(width):
                self.px(x + dx, y, c)

    def text_marks(self, marks, c):
        for x in marks:
            self.vline(x, c)

    def save(self, path):
        rows = [r for row in self.buf for r in [row]]
        write_png_rgb(path, self.w, self.h, rows)


def plot_scene(profile, curves, path, title_marks=()):
    """curves: list of (name, colour, list_of_thresholds_over_bins)."""
    W, H = 900, 300
    cv = Canvas(W, H)
    bins = list(valid_bins())
    db = [10 * math.log10(max(v, 1e-12)) for v in profile]
    lo, hi = min(db), max(db) + 3
    rng = max(hi - lo, 1.0)
    def y_of(v):
        return H - 20 - int((v - lo) / rng * (H - 40))
    def x_of(i):
        return 40 + int((i - bins[0]) / (bins[-1] - bins[0]) * (W - 60))
    # grid
    for g in range(0, int(hi) + 20, 20):
        if lo <= g <= hi:
            yy = y_of(g)
            cv.line(40, yy, W - 20, yy, (225, 228, 234))
    cv.line(40, 0, 40, H, (60, 60, 60))
    cv.line(40, H - 20, W - 20, H - 20, (60, 60, 60))
    for m, c in title_marks:
        cv.vline(x_of(m), (210, 210, 215))
    # profile
    for a, b in zip(bins, bins[1:]):
        cv.line(x_of(a), y_of(db[a]), x_of(b), y_of(db[b]), (30, 40, 70), 2)
    # thresholds
    for name, colour, ths in curves:
        for a, b in zip(bins, bins[1:]):
            ia, ib = a - bins[0], b - bins[0]
            if ia < len(ths) and ib < len(ths) and math.isfinite(ths[ia]) and math.isfinite(ths[ib]):
                va = 10 * math.log10(max(ths[ia], 1e-12))
                vb = 10 * math.log10(max(ths[ib], 1e-12))
                if lo <= va <= hi and lo <= vb <= hi:
                    cv.line(x_of(a), y_of(va), x_of(b), y_of(vb), colour)
    cv.save(path)


# ---------------------------------------------------------------------- main
def main():
    alpha_ca = ca_factor(PFA)
    T_os = {k: os_factor(PFA, k) for k in (8, 10, 12, 14, 16)}
    beta_cm = cm_factor(PFA)
    alpha_go, go_pfa = calibrate_go(PFA)
    cm_real_pfa = clutter_map_realM_pfa(beta_cm)

    ca = lambda p, i: thr_ca(p, i, alpha_ca)
    os12 = lambda p, i: thr_os(p, i, T_os[12], 12)
    go = lambda p, i: thr_go(p, i, alpha_go)
    cm = lambda p, i: beta_cm * 1.0   # homogeneous map estimate -> constant thr

    detectors = {"CA": ca, "OS(k=12)": os12, "GO": go, "ClutterMap": cm}

    # 1) Pfa verification on homogeneous noise
    pfa_meas = {name: measure_pfa(name, f) for name, f in detectors.items()}

    # 2) Pd curves + CFAR loss
    snr_grid = [0, 3, 6, 9, 12, 15, 18, 21, 24]
    pd = {name: pd_curve(f, snr_grid) for name, f in detectors.items()}
    pd50 = {name: pd_at_half(c) for name, c in pd.items()}
    cfar_loss_os_db = (pd50["OS(k=12)"] - pd50["CA"]) if None not in (pd50["OS(k=12)"], pd50["CA"]) else None

    # 3) multi-target masking
    masking = {name: masking_rate(f) for name, f in detectors.items()}
    p_mt = scene_multitarget()
    det_mt = {name: detect(p_mt, f, range(50, 80)) for name, f in detectors.items()}

    # 4) clutter edge
    edge_fa = {name: edge_false_alarms(f) for name, f in detectors.items()}
    p_edge = scene_edge()

    # 5) spread target + guard sensitivity (echo of Practice #001)
    p_spread = scene_spread()
    guard_sens = {}
    for g in (2, 4, 6, 8):
        a = ca_factor(PFA)
        tos = os_factor(PFA, 12)
        fca = lambda p, i, a=a, g=g: thr_ca(p, i, a, guard=g)
        fos = lambda p, i, t=tos, g=g: thr_os(p, i, t, 12, guard=g)
        vb = list(valid_bins(guard=g))
        guard_sens[str(g)] = {
            "CA_detected_near_target": [i for i in vb if 100 <= i <= 120 and p_spread[i] > fca(p_spread, i)],
            "OS_detected_near_target": [i for i in vb if 100 <= i <= 120 and p_spread[i] > fos(p_spread, i)],
        }

    # 6) OS rank sensitivity (masking vs edge FA vs Pd50)
    k_sens = {}
    for k in (8, 10, 12, 14, 16):
        T = T_os[k]
        f = lambda p, i, T=T, k=k: thr_os(p, i, T, k)
        efa = edge_false_alarms(f)
        k_sens[str(k)] = {
            "T_factor": round(T, 4),
            "design_Pfa_check": round(os_pfa(T, k), 8),
            "masking_weak_target_Pd": round(masking_rate(f), 4),
            "edge_low_side_FA_per_frame": round(efa["fa_low_side_per_frame"], 4),
            "edge_high_side_FA_per_frame": round(efa["fa_high_side_per_frame"], 4),
        }

    # 7) design-Pfa sensitivity (does the analytic factor hold?)
    pfa_sens = {}
    for pfa in (1e-2, 1e-3, 1e-4):
        f = lambda p, i, a=ca_factor(pfa): thr_ca(p, i, a)
        fos = lambda p, i, T=os_factor(pfa, 12): thr_os(p, i, T, 12)
        pfa_sens[str(pfa)] = {"CA_measured": round(measure_pfa("CA", f, trials=150), 6),
                              "OS_measured": round(measure_pfa("OS", fos, trials=150), 6)}

    # ---- PNG: multi-target scene with CA / OS thresholds
    bins = list(valid_bins())
    th_ca = [ca(p_mt, i) for i in bins]
    th_os = [os12(p_mt, i) for i in bins]
    plot_scene(p_mt,
               [("CA", (220, 60, 45), th_ca), ("OS", (20, 140, 200), th_os)],
               os.path.join(OUT_DIR, "002_scenarios.png"),
               title_marks=[(60, None), (62, None), (66, None)])

    result = {
        "practice_id": "002",
        "topic": "CA / OS / GO / clutter-map CFAR comparison at equal design Pfa",
        "dependencies": "Python standard library only (no numpy/scipy/matplotlib)",
        "data_note": "ALL DATA SYNTHETIC. Exponential power = square-law detection of Rayleigh amplitude. No measured CIR/radar data.",
        "parameters": {
            "N_profile_bins": N_PROF, "train_per_side": TRAIN, "N_reference_cells": N_REF,
            "guard_per_side": GUARD, "design_Pfa": PFA, "clutter_map_frames_M": M_MAP,
            "target_model": "Swerling I (fluctuating) for Pd curves; deterministic +SNR for masking scenes",
        },
        "calibration": {
            "CA_alpha": round(alpha_ca, 6),
            "OS_T_factors": {str(k): round(v, 6) for k, v in T_os.items()},
            "GO_alpha_numerically_calibrated": round(alpha_go, 6),
            "GO_empirical_Pfa": round(go_pfa, 6),
            "ClutterMap_beta": round(beta_cm, 6),
            "ClutterMap_empirical_Pfa_with_real_M_frame_map": round(cm_real_pfa, 6),
            "formulas": {
                "CA": "alpha = N*(Pfa^(-1/N)-1)",
                "OS": "Pfa = prod_{i=0}^{k-1} (N-i)/(N-i+T), T by bisection",
                "ClutterMap": "Pfa = (1+beta/M)^(-M); homogeneous map -> constant threshold",
                "GO": "no closed form used; alpha calibrated by Monte-Carlo to design Pfa",
            },
        },
        "metrics": {
            "empirical_Pfa_homogeneous": {k: round(v, 6) for k, v in pfa_meas.items()},
            "Pd_vs_SNR_dB": {k: {str(s): round(v, 4) for s, v in c.items()} for k, c in pd.items()},
            "SNR_for_Pd_0p5_dB": {k: (round(v, 3) if v is not None else None) for k, v in pd50.items()},
            "OS_CFAR_loss_vs_CA_dB_at_Pd_0p5": round(cfar_loss_os_db, 3) if cfar_loss_os_db is not None else None,
            "multi_target_scene": {
                "setup": "strong interferers at bin 60 and 66 (20 dB), weak target at bin 62 (12 dB)",
                "weak_target_detection_rate": {k: round(v, 4) for k, v in masking.items()},
                "detected_bins_50_to_79_single_realisation": det_mt,
            },
            "clutter_edge_scene": {
                "setup": "bins 0-109 power mean 1, bins 110-219 power mean 100 (20 dB step)",
                "false_alarm_rates": edge_fa,
            },
            "spread_target_guard_sensitivity": guard_sens,
            "OS_rank_sensitivity": k_sens,
            "design_Pfa_sensitivity": pfa_sens,
        },
        "notes": [
            "Synthetic exponential power (Rayleigh amplitude / square-law). This is NOT the K-distributed heavy-tailed sea clutter used in the AVITEC 2026 paper (DOI 10.28989/avitec.v8i1.3737), so the 2-3 dB SCR advantage of OS-CFAR reported there at Pd=0.8 CANNOT be compared directly with the dB numbers here. Different clutter statistic, different operating point, 1-D profile vs range-Doppler map.",
            "CA-CFAR alpha and OS-CFAR T are derived for homogeneous exponential noise; the empirical Pfa check verifies the implementation, not the robustness claim.",
            "GO-CFAR factor was calibrated numerically (22 bisection steps x Monte-Carlo with common random numbers) because its closed-form Pfa involves the joint distribution of two half-window means; residual calibration error is visible in GO_empirical_Pfa.",
            "IMPORTANT fairness caveat: beta is solved from (1+beta/M)^(-M)=Pfa, which is the Pfa averaged over a map ESTIMATED from M noise frames. With a REAL M=32-frame estimated map the empirical Pfa is 0.001012 (on target). In the 4-detector comparison the clutter-map instead uses the IDEAL known-mean map (constant beta*map, M->infinity): Pfa then equals exp(-beta)=4.5e-4, i.e. more conservative than designed AND it enjoys a known-noise-power prior that CA/OS/GO do not have. Its slightly better Pd@0.5 (10.137 dB) is therefore an upper bound, not an engineering result. Do not rank it above CA on this basis.",
            "The clutter-map's 0.926 high-side FA/frame in the clutter-edge scene is the flip side of the same issue: a static map that is not updated when clutter power steps by 20 dB declares almost every high-clutter bin a target. Clutter-map needs drift detection / recursive re-estimation, and a persistent target across the historical frames contaminates the map (self-masking) - not exercised here.",
            "OS-CFAR tolerates up to N-k interfering reference cells by design (N=16, k=12 -> 4 interferers). k < N/2 is known to inflate false alarms at clutter edges; the k-sensitivity table is included to expose this trade-off.",
            "Guard-cell sensitivity echoes Practice #001: with guard=2 the CA/OS training window overlaps the 9-bin spread target, so the threshold is raised; widening guard recovers detection. This is the quantitative version of the #001 note 'guard=2/train=4 detected nothing'.",
            "Next step: replace the synthetic profile with a real CIR-derived range profile from hyojun01/UWB-RTI-Experimental-Dataset (FPSS/CIR) or JCSantamariaP/uwb-cir-evaluation, and re-run the same four detectors.",
        ],
    }
    with open(os.path.join(OUT_DIR, "002_result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print("== Practice #002 ==")
    print("design Pfa                      : %g" % PFA)
    print("CA alpha / OS T(k=12) / CM beta : %.4f / %.4f / %.4f" % (alpha_ca, T_os[12], beta_cm))
    print("GO alpha (calibrated)           : %.4f (empirical Pfa %.5f)" % (alpha_go, go_pfa))
    print("empirical Pfa homogeneous       : %s" % {k: round(v, 5) for k, v in pfa_meas.items()})
    print("SNR@Pd=0.5 (dB)                : %s" % {k: (round(v, 2) if v else None) for k, v in pd50.items()})
    print("OS CFAR loss vs CA (dB)        : %s" % (round(cfar_loss_os_db, 3) if cfar_loss_os_db else None))
    print("weak-target Pd (masking)       : %s" % {k: round(v, 3) for k, v in masking.items()})
    print("edge FA (low/high per frame)   : %s" % {k: (round(v['fa_low_side_per_frame'], 3), round(v['fa_high_side_per_frame'], 3)) for k, v in edge_fa.items()})
    print("outputs: 002_result.json, 002_scenarios.png")


if __name__ == "__main__":
    main()
