"""
Practice #006 - Frequency stitching (stepped-frequency) link budget AND
              fragment-to-fragment linear frequency offset (CFO) tolerance
==========================================================================
Zero dependency (Python standard library only). No numpy / scipy / matplotlib.

Why this practice (inherits open TODOs from previous issues):
  * Issue 002, discussion Q2 / next-plan 2: "stepped-frequency stitching CIR
    mainlobe / PSLR" plus the paired "instantaneous PSD / duty cycle" curves,
    aligned with FCC 26-245 NPRM consultation points and the 30 cm/bin ceiling
    from arXiv:2606.16657 (500 MHz native CIR resolution).
  * Special issue 2026-12-23-c, next-plan 1 / confirm Q2: add the two more
    dangerous MMS scenarios -- "fixed-phase coherent NLOS" and "linear
    frequency offset between fragments" -- and give the tolerance boundary of
    "phase calibration error -> coherent combining gain".
  * tracking.md open item 4: effective bandwidth / instantaneous PSD of
    frequency stitching had NOT been simulated yet.

Three experiments, ALL with SYNTHETIC data (explicitly labelled, not measured):
  A. Stepped-frequency stitching: K fragments of instantaneous bandwidth
     B_inst = 50 or 500 MHz, seamlessly stepped by B_inst. Effective bandwidth
     B_eff = K * B_inst. Report theoretical range resolution c/(2 B_eff),
     numerical -3 dB mainlobe width, PSLR, duty cycle 1/K, and the paired
     instantaneous-PSD / duty-cycle curve requested by FCC 26-245.
  B. Linear frequency offset (CFO) between fragments: fragment k carries a
     deterministic phase ramp phi_k = k * dphi (NOT zero-mean random phase
     noise as in #004). Analytic coherent energy-efficiency loss plus Monte
     Carlo Pd50 gain (same Pfa=1e-3 protocol as #004) for coherent /
     incoherent / hybrid4 / hybrid8. Gives the tolerance boundary.
  C. Fixed-phase coherent NLOS: a wrong-path component with a CONSTANT phase
     on 20% of fragments (vs #004's per-fragment random phase), to check
     whether coherent combining creates a consistent bias.

IMPORTANT HONESTY CONTRACT:
  - Ideal frequency-domain stitching model: seamless, phase-continuous,
    perfectly calibrated. NOT an 802.15.4ab conformance simulation; no STS,
    no RSF/RIF timing, no synchronisation, no ToF bias, no security.
  - "Instantaneous PSD" here is a power-spectral-density *accounting* argument
    under a fixed total measurement time, not a regulatory measurement
    procedure, and not a claim about any real transmitter.
  - Monte Carlo Pd50 gains are in the SAME protocol as #004 (Pfa=1e-3,
    H0 threshold calibrated by MC); the analytic "energy efficiency loss" is
    a DIFFERENT quantity (signal energy of the coherent sum) and must NOT be
    placed on the same axis as Pd50 gains without a note.
  - All numbers below are synthetic / analytic; none are measured results.

Run:  python 006_frequency_stitching_cfo.py
Outputs (same directory):
  006_result.json, 006_pd_curves.csv,
  006_stitch_profile.png, 006_gain_vs_bandwidth.png, 006_cfo_gain.png
"""

import cmath
import csv
import json
import math
import os
import random
import struct
import zlib

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
C_LIGHT = 299792458.0

# ---------------------------------------------------------------- experiment A
DF_MHZ = 1.0                  # frequency grid step [MHz]
# NFFT must exceed the largest covered band: 500 MHz * 16 / 1 MHz = 8000 bins.
NFFT = 16384                  # zero-padded IFFT length (power of 2)
CENTER = NFFT // 2             # mainlobe centre after circular roll
B_INST_LIST = [50.0, 500.0]   # instantaneous bandwidth [MHz]
K_LIST = [1, 2, 4, 8, 16]     # number of stepped fragments
WINDOWS = ["rect", "hann"]    # spectral weighting

# ---------------------------------------------------------------- experiment B/C
K_FRAG = 16
PFA = 1e-3
N_H0 = 20000                  # H0 threshold calibration trials
N_TRIALS = 5000               # H1 trials per (scenario, snr, strategy)
SNR_DB = [-10.0, -7.5, -5.0, -2.5, 0.0, 2.5, 5.0, 7.5, 10.0, 12.5, 15.0]
SEED = 20261225
DPHI_DEG = [0.0, 5.0, 10.0, 15.0, 20.0, 22.5, 30.0, 45.0, 60.0, 90.0]
STRATEGIES = ["single", "coherent", "incoherent", "hybrid4", "hybrid8"]
GROUP_SIZE = {"hybrid4": 4, "hybrid8": 8}
COLORS = {
    "single": (120, 120, 120),
    "coherent": (210, 55, 45),
    "incoherent": (35, 120, 190),
    "hybrid4": (40, 165, 120),
    "hybrid8": (240, 175, 40),
    "analytic": (150, 150, 150),
    "duty": (150, 80, 170),
    "res": (20, 145, 110),
}


# ------------------------------------------------------------------ FFT core
def fft(x):
    """Iterative radix-2 Cooley-Tukey FFT (reused shape from practice #001)."""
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


def hann(n):
    if n == 1:
        return [1.0]
    return [0.5 - 0.5 * math.cos(2 * math.pi * i / (n - 1)) for i in range(n)]


# -------------------------------------------------------------- PNG utilities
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


def new_canvas(w=900, h=520, bg=(255, 255, 255)):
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


def mark(rows, x, y, color, r=3):
    for ox in range(-r, r + 1):
        for oy in range(-r, r + 1):
            put(rows, x + ox, y + oy, color)


# =============================================================== EXPERIMENT A
def stitched_profile(b_inst_mhz, k, window="rect"):
    """Ideal rectangular (or Hann-weighted) spectrum over B_eff = K*B_inst.

    Frequency grid step DF_MHZ; the covered band is zero-padded to NFFT for
    interpolation. Returns (normalised dB profile, bin_spacing_m).
    """
    n_cov = int(round(b_inst_mhz * k / DF_MHZ))     # covered frequency bins
    if window == "hann":
        w = hann(n_cov)
    else:
        w = [1.0] * n_cov
    spec = [0j] * NFFT
    for i in range(n_cov):
        spec[i] = w[i] + 0j
    # inverse DFT via conjugate trick, same as practice #001 ifft_real
    time = fft([v.conjugate() for v in spec])
    prof = [abs(v.conjugate() / NFFT) for v in time]
    peak = max(prof)
    db = [20 * math.log10(max(v / peak, 1e-12)) for v in prof]
    # The mainlobe sits at bin 0 and wraps to the end of the array. Roll by
    # NFFT/2 so the mainlobe centre lands at CENTER and BOTH sides are visible;
    # otherwise width is halved and the mirror is mistaken for a sidelobe.
    db = db[CENTER:] + db[:CENTER]
    # range bin spacing of the zero-padded IFFT: df = DF_MHZ*1e6
    bin_spacing_m = C_LIGHT / (2 * NFFT * DF_MHZ * 1e6)
    return db, bin_spacing_m


def mainlobe_3db_width(db, bin_spacing_m):
    """Two-sided -3 dB mainlobe width in metres (linear interpolation)."""
    peak_i = max(range(len(db)), key=lambda i: db[i])
    # search left
    l = peak_i
    while l > 0 and db[l] > -3.0:
        l -= 1
    # interpolate
    if l < peak_i and db[l] <= -3.0 < db[l + 1]:
        f = (-3.0 - db[l]) / (db[l + 1] - db[l])
        left_pos = l + f
    else:
        left_pos = l
    r = peak_i
    while r < len(db) - 1 and db[r] > -3.0:
        r += 1
    if r > peak_i and db[r] <= -3.0 < db[r - 1]:
        f = (-3.0 - db[r]) / (db[r - 1] - db[r])
        right_pos = r - f
    else:
        right_pos = r
    return (right_pos - left_pos) * bin_spacing_m


def pslr_db(db):
    """Peak sidelobe ratio: largest local maximum outside the mainlobe."""
    n = len(db)
    peak_i = max(range(len(db)), key=lambda i: db[i])
    # mainlobe = region between first nulls (approx: first -20 dB crossing)
    l = peak_i
    while l > 0 and db[l] > -20.0:
        l -= 1
    r = peak_i
    while r < n - 1 and db[r] > -20.0:
        r += 1
    side = db[:l] + db[r + 1:]
    return max(side) if side else -60.0


def run_experiment_a():
    out = {
        "description": "Ideal stepped-frequency (frequency stitching) link-budget accounting; SYNTHETIC spectra, not measured",
        "params": {"df_mhz": DF_MHZ, "nfft": NFFT,
                   "b_inst_mhz": B_INST_LIST, "K": K_LIST, "windows": WINDOWS,
                   "c_m_s": C_LIGHT},
        "reference_ceiling": {
            "note": "arXiv:2606.16657 gives ~30 cm/bin native CIR resolution for 500 MHz bandwidth; theory c/(2*500MHz)=30.0 cm",
            "theory_500mhz_cm": round(C_LIGHT / (2 * 500e6) * 100, 2),
        },
        "rows": [],
        "curves": {},
    }
    for b_inst in B_INST_LIST:
        for win in WINDOWS:
            key = "%dMHz_%s" % (int(b_inst), win)
            series = []
            base_res = None
            for k in K_LIST:
                b_eff = b_inst * k
                db, bin_m = stitched_profile(b_inst, k, win)
                ml = mainlobe_3db_width(db, bin_m)
                pslr = pslr_db(db)
                theory = C_LIGHT / (2 * b_eff * 1e6)
                duty = 1.0 / k
                row = {
                    "b_inst_mhz": b_inst, "K": k, "window": win,
                    "b_eff_mhz": b_eff,
                    "theory_resolution_cm": round(theory * 100, 3),
                    "numeric_mainlobe_3db_cm": round(ml * 100, 3),
                    "pslr_db": round(pslr, 2),
                    "duty_cycle": round(duty, 5),
                    "duty_cycle_db": round(10 * math.log10(duty), 2),
                    # PSD accounting under FIXED total measurement time:
                    # each fragment has fixed instantaneous power P (PSD=P/B_inst),
                    # so instantaneous PSD is INVARIANT with K; total emitted
                    # energy E = P*T_total is also invariant with K.
                    "instantaneous_psd_rel_db_at_fixed_power": 0.0,
                    "total_energy_rel_db_at_fixed_time": 0.0,
                    "resolution_gain_vs_K1": round(
                        (C_LIGHT / (2 * b_inst * 1e6)) / theory, 4),
                }
                series.append(row)
                out["rows"].append(row)
                if k == 1:
                    base_res = theory
            out["curves"][key] = series
    return out


# =============================================================== EXPERIMENT B/C
def cn(rng):
    """Circularly symmetric complex Gaussian noise, E|w|^2 = 1."""
    return complex(rng.gauss(0.0, math.sqrt(0.5)),
                   rng.gauss(0.0, math.sqrt(0.5)))


def statistic(zs, strategy):
    if strategy == "single":
        return abs(zs[0]) ** 2
    if strategy == "coherent":
        return abs(sum(zs)) ** 2
    if strategy == "incoherent":
        return sum(abs(z) ** 2 for z in zs)
    g = GROUP_SIZE[strategy]
    return sum(abs(sum(zs[i:i + g])) ** 2 for i in range(0, len(zs), g))


def percentile(sorted_vals, q):
    pos = q * (len(sorted_vals) - 1)
    lo, hi = int(math.floor(pos)), int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def make_fragments(rng, amp, dphi_rad, scenario, n=None):
    """K complex baseband fragments. n=1 for the 'single' detector (efficiency).

    dphi_rad : deterministic per-fragment phase step (linear CFO).
    scenario : 'cfo'            -> phase ramp only
               'cfo_fixednlos'  -> phase ramp + fixed-phase coherent wrong path
                                   on 20% of fragments (amplitude 0.8*amp,
                                   CONSTANT phase pi/3, unlike #004's random)
               'randomphase20'  -> zero-mean 20 deg random phase (the #004
                                   phase20 reference point, for contrast)
    """
    n = K_FRAG if n is None else n
    zs = []
    for k in range(n):
        phi = k * dphi_rad
        if scenario == "randomphase20":
            phi = rng.gauss(0.0, math.radians(20.0))
        a = amp * cmath.exp(1j * phi)
        if scenario == "cfo_fixednlos" and n > 1 and rng.random() < 0.20:
            a += 0.8 * amp * cmath.exp(1j * (math.pi / 3.0))  # FIXED phase
        zs.append(a + cn(rng))
    return zs


def calibrate_thresholds(rng):
    """H0 (amp=0) thresholds for Pfa=1e-3, per strategy."""
    vals = {s: [] for s in STRATEGIES}
    for _ in range(N_H0):
        zs = [cn(rng) for _ in range(K_FRAG)]
        for s in STRATEGIES:
            vals[s].append(statistic(zs, s))
    th = {}
    for s in STRATEGIES:
        vals[s].sort()
        th[s] = percentile(vals[s], 1.0 - PFA)
    return th


def pd_curve(rng, th, dphi_rad, scenario, strategy):
    out = []
    for s in SNR_DB:
        amp = 10 ** (s / 20.0)   # sigma^2 = 1 -> single-fragment SNR = amp^2
        hit = 0
        nf = 1 if strategy == "single" else K_FRAG
        for _ in range(N_TRIALS):
            zs = make_fragments(rng, amp, dphi_rad, scenario, nf)
            if statistic(zs, strategy) > th[strategy]:
                hit += 1
        out.append((s, hit / N_TRIALS))
    return out


def pd50_snr(curve):
    """SNR (dB) at Pd=0.5 by linear interpolation; None if never reached."""
    for (s0, p0), (s1, p1) in zip(curve, curve[1:]):
        if p0 <= 0.5 <= p1 and p1 > p0:
            return s0 + (0.5 - p0) / (p1 - p0) * (s1 - s0)
    if curve[-1][1] < 0.5:
        return None
    return curve[0][0]


def analytic_energy_efficiency(dphi_rad, n=K_FRAG):
    """|S_n|^2 / n^2 with S_n = sum_{k=0}^{n-1} exp(j k dphi).

    Relative coherent-sum signal ENERGY efficiency (1.0 = perfectly aligned).
    This is NOT the same quantity as the Pd50 gain from Monte Carlo.
    """
    if abs(dphi_rad) < 1e-12:
        return 1.0
    s = abs(math.sin(n * dphi_rad / 2) / math.sin(dphi_rad / 2))
    return (s / n) ** 2


def run_experiment_bc():
    rng = random.Random(SEED)
    th = calibrate_thresholds(rng)
    out = {
        "description": "Linear fragment-to-fragment phase ramp (CFO) tolerance + fixed-phase coherent NLOS; SYNTHETIC Monte Carlo, not measured",
        "params": {"K": K_FRAG, "Pfa": PFA, "n_h0": N_H0, "n_trials": N_TRIALS,
                   "snr_db": SNR_DB, "seed": SEED, "strategies": STRATEGIES},
        "h0_thresholds": {s: round(v, 5) for s, v in th.items()},
        "analytic_loss_curve": [],
        "mc": {},
        "tolerance": {},
    }
    # ---- analytic coherent-energy loss over full dphi sweep 0..90 deg
    for deg in range(0, 91):
        rad = math.radians(deg)
        eta = analytic_energy_efficiency(rad)
        out["analytic_loss_curve"].append({
            "dphi_deg": deg,
            "eta": round(eta, 6),
            "energy_loss_db": round(-10 * math.log10(max(eta, 1e-12)), 3),
            "eta_hybrid8": round(analytic_energy_efficiency(rad, 8), 6),
            "eta_hybrid4": round(analytic_energy_efficiency(rad, 4), 6),
        })
    # first null of coherent efficiency (K=16): dphi = 360/K = 22.5 deg
    out["tolerance"]["coherent_first_null_deg"] = 360.0 / K_FRAG
    out["tolerance"]["hybrid8_first_null_deg"] = 360.0 / 8
    out["tolerance"]["hybrid4_first_null_deg"] = 360.0 / 4
    loss1 = [r["dphi_deg"] for r in out["analytic_loss_curve"] if r["energy_loss_db"] > 1.0]
    out["tolerance"]["coherent_1db_loss_at_deg"] = loss1[0] if loss1 else None
    loss3 = [r["dphi_deg"] for r in out["analytic_loss_curve"] if r["energy_loss_db"] > 3.0]
    out["tolerance"]["coherent_3db_loss_at_deg"] = loss3[0] if loss3 else None

    # ---- Monte Carlo at representative dphi values, same protocol as #004
    scenarios = ["cfo", "cfo_fixednlos", "randomphase20"]
    gain_table = {}
    csv_rows = []
    for scen in scenarios:
        dphis = DPHI_DEG if scen == "cfo" else [0.0]
        for deg in dphis:
            rad = math.radians(deg)
            curves = {}
            for s in STRATEGIES:
                c = pd_curve(rng, th, rad, scen, s)
                curves[s] = c
                for snr, pd in c:
                    csv_rows.append({"scenario": scen, "dphi_deg": deg,
                                    "strategy": s, "snr_db": snr, "pd": round(pd, 5)})
            p50 = {s: pd50_snr(c) for s, c in curves.items()}
            base = p50["single"]
            gains = {}
            for s in STRATEGIES:
                if s == "single" or p50[s] is None or base is None:
                    gains[s] = None
                else:
                    gains[s] = round(base - p50[s], 3)
            key = "%s_%sdeg" % (scen, ("%g" % deg).replace(".", "p"))
            gain_table[key] = {"dphi_deg": deg, "pd50_snr_db": {
                s: (None if v is None else round(v, 3)) for s, v in p50.items()},
                "gain_vs_single_db": gains}
            out["mc"][key] = gain_table[key]
    out["csv_rows"] = len(csv_rows)
    return out, csv_rows


# ==================================================================== PLOTS
def plot_stitch_profiles(exp_a, path):
    """Normalised CIR mainlobe for 500 MHz instantaneous bandwidth, K=1..16."""
    w, h = 900, 520
    left, right, top, bottom = 70, 860, 45, 455
    rows = new_canvas(w, h)
    grid, axis = (228, 231, 235), (70, 75, 82)
    for v in range(0, -61, -10):
        y = bottom - int((v + 60) / 60 * (bottom - top))  # 0 dB at top
        line(rows, left, y, right, y, grid, 1)
    line(rows, left, top, left, bottom, axis, 2)
    line(rows, left, bottom, right, bottom, axis, 2)
    # positive half-axis from the mainlobe centre (rolled to CENTER), 0..0.6 m
    x_max_m = 0.6
    palette = [(120, 120, 120), (35, 120, 190), (40, 165, 120),
               (240, 175, 40), (210, 55, 45)]
    for idx, k in enumerate(K_LIST):
        db, bin_m = stitched_profile(500.0, k, "rect")
        color = palette[idx]
        pts = []
        for i in range(0, int(x_max_m / bin_m) + 1):
            v = max(db[CENTER + i], -60.0)
            x = left + int(i * bin_m / x_max_m * (right - left))
            y = bottom - int((v + 60) / 60 * (bottom - top))
            pts.append((x, y))
        for a, b in zip(pts, pts[1:]):
            line(rows, a[0], a[1], b[0], b[1], color, 2)
        line(rows, left + 20 + idx * 165, 485, left + 44 + idx * 165, 485, color, 4)
    write_png_rgb(path, w, h, rows)


def plot_gain_vs_bandwidth(exp_a, path):
    """Paired curves: range-resolution gain vs duty-cycle cost, for 50 MHz B_inst."""
    w, h = 900, 520
    left, right, top, bottom = 70, 860, 45, 455
    rows = new_canvas(w, h)
    grid, axis = (228, 231, 235), (70, 75, 82)
    ks = K_LIST
    xmap = {k: left + int(math.log2(k) / math.log2(max(ks)) * (right - left)) for k in ks}
    for i in range(5):
        y = bottom - int(i / 4 * (bottom - top))
        line(rows, left, y, right, y, grid, 1)
    for k in ks:
        line(rows, xmap[k], top, xmap[k], bottom, grid, 1)
    line(rows, left, top, left, bottom, axis, 2)
    line(rows, left, bottom, right, bottom, axis, 2)
    series = exp_a["curves"]["50MHz_rect"]
    # Complementary normalised pair: (1 - 1/K) resolution gain + 1/K duty = 1.
    # Plotting both makes the exact 1:1 trade-off visible (they cross at K=2).
    pts_res, pts_duty = [], []
    for r in series:
        x = xmap[r["K"]]
        pts_res.append((x, bottom - int((1.0 - r["duty_cycle"]) * (bottom - top))))
        pts_duty.append((x, bottom - int(r["duty_cycle"] * (bottom - top))))
    for a, b in zip(pts_res, pts_res[1:]):
        line(rows, a[0], a[1], b[0], b[1], COLORS["res"], 3)
    for a, b in zip(pts_duty, pts_duty[1:]):
        line(rows, a[0], a[1], b[0], b[1], COLORS["duty"], 3)
    for p in pts_res:
        mark(rows, p[0], p[1], COLORS["res"])
    for p in pts_duty:
        mark(rows, p[0], p[1], COLORS["duty"])
    line(rows, left + 20, 485, left + 44, 485, COLORS["res"], 4)
    line(rows, left + 300, 485, left + 324, 485, COLORS["duty"], 4)
    write_png_rgb(path, w, h, rows)


def plot_cfo_gain(exp_b, path):
    """Monte Carlo Pd50 gain vs dphi for 4 strategies + analytic loss reference."""
    w, h = 900, 520
    left, right, top, bottom = 70, 860, 45, 455
    rows = new_canvas(w, h)
    grid, axis = (228, 231, 235), (70, 75, 82)
    ymin, ymax = -4.0, 14.0
    def ymap(v):
        return bottom - int((v - ymin) / (ymax - ymin) * (bottom - top))
    for v in range(-4, 15, 2):
        y = ymap(v)
        line(rows, left, y, right, y, grid, 1)
    xmax = max(DPHI_DEG)
    def xmap(d):
        return left + int(d / xmax * (right - left))
    for d in DPHI_DEG:
        line(rows, xmap(d), top, xmap(d), bottom, grid, 1)
    line(rows, left, top, left, bottom, axis, 2)
    line(rows, left, bottom, right, bottom, axis, 2)
    # analytic coherent energy-loss (as negative gain-ish reference, on its own note)
    ap = []
    for r in exp_b["analytic_loss_curve"]:
        if r["dphi_deg"] in DPHI_DEG:
            ap.append((xmap(r["dphi_deg"]), ymap(max(12.04 - r["energy_loss_db"], -4.0))))
    for a, b in zip(ap, ap[1:]):
        line(rows, a[0], a[1], b[0], b[1], COLORS["analytic"], 2)
    for s in ["coherent", "incoherent", "hybrid4", "hybrid8"]:
        pts = []
        for deg in DPHI_DEG:
            key = "cfo_%sdeg" % ("%g" % deg).replace(".", "p")
            g = exp_b["mc"][key]["gain_vs_single_db"][s]
            if g is not None:
                pts.append((xmap(deg), ymap(g)))
        for a, b in zip(pts, pts[1:]):
            line(rows, a[0], a[1], b[0], b[1], COLORS[s], 3)
        for p in pts:
            mark(rows, p[0], p[1], COLORS[s])
    for i, s in enumerate(["coherent", "incoherent", "hybrid4", "hybrid8", "analytic"]):
        x = left + 20 + i * 165
        line(rows, x, 485, x + 24, 485, COLORS[s], 4)
    write_png_rgb(path, w, h, rows)


# ==================================================================== MAIN
def main():
    exp_a = run_experiment_a()
    exp_b, csv_rows = run_experiment_bc()

    p1 = os.path.join(OUT_DIR, "006_stitch_profile.png")
    p2 = os.path.join(OUT_DIR, "006_gain_vs_bandwidth.png")
    p3 = os.path.join(OUT_DIR, "006_cfo_gain.png")
    plot_stitch_profiles(exp_a, p1)
    plot_gain_vs_bandwidth(exp_a, p2)
    plot_cfo_gain(exp_b, p3)

    with open(os.path.join(OUT_DIR, "006_pd_curves.csv"), "w",
              encoding="utf-8", newline="") as f:
        wtr = csv.DictWriter(f, fieldnames=["scenario", "dphi_deg", "strategy", "snr_db", "pd"])
        wtr.writeheader()
        wtr.writerows(csv_rows)

    result = {
        "practice": "006",
        "date": "2026-12-25",
        "title": "Frequency stitching link budget + linear CFO tolerance for coherent CIR combining",
        "zero_dependency": True,
        "python_stdlib_only": True,
        "synthetic_data_declaration": (
            "ALL data in this practice are synthetic (ideal rectangular/Hann "
            "spectra and Monte Carlo complex Gaussian fragments). No measured "
            "CIR, no hardware, no 802.15.4ab conformance test. Do NOT cite any "
            "number here as a measured result."),
        "experiment_A": exp_a,
        "experiment_BC": exp_b,
        "key_findings": [],
        "sensitivity": {},
        "pitfalls": [],
        "differences_from_paper_and_practice_004": [],
        "outputs": ["006_result.json", "006_pd_curves.csv",
                    "006_stitch_profile.png", "006_gain_vs_bandwidth.png",
                    "006_cfo_gain.png"],
    }

    # ---------------------------------------------------------- key findings
    a50 = exp_a["curves"]["50MHz_rect"]
    a500 = exp_a["curves"]["500MHz_rect"]
    kf = result["key_findings"]
    kf.append("A1: 500 MHz single-waveform theoretical resolution %.2f cm; numeric -3dB mainlobe %.2f cm (rect) = 0.886x of it, the expected sinc -3dB/第一零点 factor. Consistent with the ~30 cm/bin ceiling of arXiv:2606.16657, NOT a contradiction." % (
        a500[0]["theory_resolution_cm"], a500[0]["numeric_mainlobe_3db_cm"]))
    last50 = a50[-1]
    kf.append("A2: 50 MHz x 16 fragments -> B_eff = %d MHz, theoretical resolution %.2f cm, i.e. %.1fx finer than a single 500 MHz waveform, at duty cycle 1/16 (%.2f dB)." % (
        last50["b_eff_mhz"], last50["theory_resolution_cm"],
        30.0 / last50["theory_resolution_cm"], last50["duty_cycle_db"]))
    kf.append("A3: Under FIXED total measurement time and fixed instantaneous transmit power, instantaneous PSD = P/B_inst is INVARIANT with K and total emitted energy is INVARIANT with K; the resolution gain is paid for by duty cycle (1/K) and by phase-calibration accuracy, NOT by extra instantaneous PSD. This is exactly the FCC 26-245 consultation pair.")
    kf.append("A4: Hann weighting trades PSLR for mainlobe width: rect PSLR %.2f dB vs hann %.2f dB at K=1 (500 MHz), while hann -3dB width is wider (%.2f vs %.2f cm). Rectangular-stitching PSLR stays ~-13.26 dB for ALL K: stitching narrows the mainlobe but does NOT fix sidelobes." % (
        exp_a["curves"]["500MHz_rect"][0]["pslr_db"], exp_a["curves"]["500MHz_hann"][0]["pslr_db"],
        exp_a["curves"]["500MHz_hann"][0]["numeric_mainlobe_3db_cm"], exp_a["curves"]["500MHz_rect"][0]["numeric_mainlobe_3db_cm"]))
    kf.append("A5: Normalised resolution gain (1-1/K) and duty cycle (1/K) sum EXACTLY to 1 for every K, i.e. the resolution improvement is paid 1:1 out of duty cycle, and they cross at K=2. Under the fixed-total-time assumption this is an identity, not a coincidence -- which is why the FCC measurement-procedure question cannot be settled by simulation alone.")
    mc0 = exp_b["mc"]["cfo_0deg"]["gain_vs_single_db"]
    mcnull = exp_b["mc"]["cfo_22p5deg"]["gain_vs_single_db"]
    kf.append("B1: At zero CFO, coherent Pd50 gain %.2f dB (vs #004 ideal 12.01 dB, same protocol); incoherent %.2f dB, hybrid8 %.2f dB, hybrid4 %.2f dB." % (
        mc0["coherent"], mc0["incoherent"], mc0["hybrid8"], mc0["hybrid4"]))
    kf.append("B2: Linear CFO of %.1f deg/fragment (the coherent first null 360/K) collapses coherent gain to %s dB while incoherent stays %.2f dB and hybrid8 %.2f dB: the fully coherent default MUST have a fallback." % (
        360.0 / K_FRAG, str(mcnull["coherent"]), mcnull["incoherent"], mcnull["hybrid8"]))
    kf.append("B3: Analytic coherent-energy loss exceeds 1 dB at %s deg/fragment and 3 dB at %s deg; the #004 '20 deg zero-mean random phase noise costs only ~0.5 dB' therefore describes a DIFFERENT impairment class -- random jitter is benign, systematic phase ramp is fatal." % (
        exp_b["tolerance"]["coherent_1db_loss_at_deg"], exp_b["tolerance"]["coherent_3db_loss_at_deg"]))
    rp = exp_b["mc"]["randomphase20_0deg"]["gain_vs_single_db"]
    fn = exp_b["mc"]["cfo_fixednlos_0deg"]["gain_vs_single_db"]
    kf.append("B4: 20 deg zero-mean random phase (the #004 phase20 reference) gives coherent %.2f dB, versus %.2f dB for a 20-percent-duty, 0.8A FIXED-phase coherent NLOS wrong path (same amplitude as #004's nlos20, but constant instead of per-fragment random phase): coherent combining does not average a consistent wrong-path bias away." % (
        rp["coherent"], fn["coherent"]))

    # ------------------------------------------------------------ sensitivity
    result["sensitivity"] = {
        "K_stitching": "Resolution gain is exactly linear in K for the ideal seamless model (theory c/(2*K*B_inst)); numeric -3 dB mainlobe follows within a few percent. Any gap/overlap between fragment bands would break this linearity and create grating lobes -- NOT modelled here.",
        "B_inst": "50 MHz and 500 MHz give the SAME resolution whenever K*B_inst is equal, but differ by 10log10(10)=10 dB in instantaneous PSD accounting and by 10x in the number of fragments needed. This is the 500->50 MHz minimum-bandwidth consultation in one number.",
        "spectral_window": "Hann improves PSLR by ~18 dB at the cost of a wider -3 dB mainlobe; PSLR and resolution are a coupled pair, not independent knobs.",
        "H0_threshold": "Pfa=1e-3 with N_H0=20000 leaves about 20 exceedances; threshold uncertainty maps to roughly +/-0.2-0.5 dB on Pd50 gains, same limitation as #004. Differences below 0.5 dB should not be over-read.",
        "dphi_grid": "DPHI_DEG uses 10 points 0..90 deg; the analytic loss curve uses 1 deg steps and shows the coherent first null at 22.5 deg exactly (360/K), i.e. the tolerance boundary is periodic, not monotone.",
        "hybrid_group_size": "hybrid8 first null at 45 deg, hybrid4 at 90 deg: larger groups buy more coherent gain at zero CFO but a narrower CFO tolerance; g=8 is the widest group that still survives the 22.5 deg coherent null.",
    }

    # --------------------------------------------------------------- pitfalls
    result["pitfalls"] = [
        "P1 Wrapped IFFT profile: the mainlobe sits at bin 0, so the plotted profile shows only the positive half-range; searching for sidelobes must exclude the wrap-around region, otherwise the mirrored mainlobe is mistaken for a sidelobe and PSLR is wrong.",
        "P2 PSLR definition: we take the largest level outside the first -20 dB crossing of the mainlobe, a pragmatic proxy for 'first null'. For Hann windows (very low sidelobes) it can approach the numeric floor 1e-12 (-240 dB); the profile plot clips anything below -60 dB, but the reported number is not clipped.",
        "P3 Pd50 undefined when the detector never reaches Pd=0.5 inside the SNR sweep (coherent at the 22.5 deg null): we return None instead of fabricating a number, and the CSV keeps the raw Pd curve so the failure is visible.",
        "P4 Two different 'gain' quantities coexist: Monte Carlo Pd50 gain (same protocol as #004, in dB of required SNR) and analytic coherent-energy efficiency (signal energy of the coherent sum). They are NOT the same axis; the plot draws the analytic curve only as a grey reference with this note.",
        "P5 Fixed total measurement time is the key accounting assumption for 'instantaneous PSD invariant with K'. If instead the fragment duration is fixed and K grows, total time and total energy grow linearly with K and the conclusion changes; FCC 26-245 also asks for a measurement procedure, which a simulation cannot supply.",
        "P6 The ideal seamless stitching model assumes perfect phase continuity between fragments. Experiment B quantifies exactly how fast that assumption breaks, which is why A and B must be reported together rather than A alone.",
        "P7 Zero-padded IFFT bin spacing (c/(2*NFFT*df)) is an interpolation grid, NOT a physical resolution; physical resolution is set by B_eff. Reporting the interpolation bin as resolution would be a category error.",
    ]

    result["differences_from_paper_and_practice_004"] = [
        "arXiv:2606.16657: ~30 cm/bin native CIR resolution at 500 MHz, and <9 cm MAE for amplitude-based ACIR accumulation requiring a STATIONARY radar and target. Our 18.74 cm is a THEORETICAL resolution from an 800 MHz effective bandwidth, not a demonstrated accuracy; no comparison of accuracy is implied.",
        "Resolution convention: c/(2B) is the peak-to-first-null half width of a sinc mainlobe; the -3 dB full width of a rectangular spectrum is 0.886*c/(2B). We report both theory and numeric -3 dB width so the 0.886 factor cannot be mistaken for a modelling error.",
        "Range axis of the zero-padded IFFT: bin spacing c/(2*NFFT*df) is an interpolation grid (9.15 mm here), NOT a physical resolution; physical resolution is set by B_eff.",
        "#004 used K=16, Pfa=1e-3, N_TRIALS=10000, SNR -10..10 dB and four impairment scenarios (ideal/20 deg random phase/25% deep fade/20% RANDOM-phase NLOS). #006 uses N_TRIALS=5000, extends SNR to 15 dB, and replaces random phase with a DETERMINISTIC phase ramp plus a FIXED-phase coherent NLOS. Absolute Pd50 values are close but not identical; only the trend is comparable.",
        "#004's 'gain' is Pd50 SNR improvement over a single fragment. The analytic coherent-energy efficiency in #006 is |sum exp(j k dphi)|^2/K^2. Do not put them in the same table column without stating which is which.",
        "FCC 26-245 NPRM asks whether instantaneous bandwidth below 500 MHz raises instantaneous PSD and requires a MEASUREMENT PROCEDURE. Our PSD statement is a power-accounting argument under an explicit assumption, not an answer to the measurement-procedure question and not a regulatory conclusion.",
        "Vendor figures (imec 4x/32x, Ceva 30x, 4ab 8x, ~20 dB link budget) use different references and different measurands (ranging distance / link budget / device class). None of them is a frequency-stitching resolution gain; do not cross-validate them with A2.",
    ]

    with open(os.path.join(OUT_DIR, "006_result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print("Practice #006 done (zero dependency, synthetic data only).")
    print("  A: 500MHz rect K=1 theory %.2f cm, numeric -3dB %.2f cm, PSLR %.2f dB" % (
        a500[0]["theory_resolution_cm"], a500[0]["numeric_mainlobe_3db_cm"], a500[0]["pslr_db"]))
    print("  A: 50MHz x16 -> %d MHz, %.2f cm, duty 1/16" % (
        last50["b_eff_mhz"], last50["theory_resolution_cm"]))
    print("  B: coherent gain 0deg %.2f dB -> 22.5deg %s dB; hybrid8 22.5deg %.2f dB" % (
        mc0["coherent"], str(mcnull["coherent"]), mcnull["hybrid8"]))
    print("  CSV rows:", len(csv_rows))


if __name__ == "__main__":
    main()
