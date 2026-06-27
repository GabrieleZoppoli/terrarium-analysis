#!/usr/bin/env python3
"""Light Curve C — 3-week followup analysis.

PRE  window: 2026-04-13 → 2026-05-03 (21 days BEFORE curve C deployment)
POST window: 2026-05-05 → 2026-05-21 (17 days AFTER  curve C deployment,
              cut at summer-onset structural break 2026-05-22 so the comparison
              stays season-controlled — both windows are pre-summer Genoa weather)

Outputs:
  - humidity-3w.png       hour-of-day cabinet RH overlay (PRE vs POST)
  - temperature-3w.png    hour-of-day cabinet T  overlay (PRE vs POST)
  - pwm-outlet-3w.png     hour-of-day outlet PWM overlay (PRE vs POST)
  - afternoon-creep.png   focus on 15:00-18:00 RH window
  - mist-delta-distribution.png  daily mist event count, distribution PRE vs POST
  - Summary metrics printed to stdout for blog narrative
"""
import json
import math
import os
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm


def wbt_stull(T, RH):
    """Stull (2011) wet-bulb temperature approximation. T in °C, RH in %."""
    return (T * np.arctan(0.151977 * np.sqrt(RH + 8.313659))
            + np.arctan(T + RH)
            - np.arctan(RH - 1.676331)
            + 0.00391838 * np.power(RH, 1.5) * np.arctan(0.023101 * RH)
            - 4.686035)


def bootstrap_median_ci(arr, n_boot=2000, alpha=0.05, rng_seed=42):
    """Return (median, lo, hi) for the bootstrap CI of the median."""
    arr = np.asarray(arr, dtype=float)
    arr = arr[~np.isnan(arr)]
    if len(arr) == 0:
        return (np.nan, np.nan, np.nan)
    rng = np.random.default_rng(rng_seed)
    medians = np.empty(n_boot)
    n = len(arr)
    for i in range(n_boot):
        medians[i] = np.median(rng.choice(arr, size=n, replace=True))
    lo = np.quantile(medians, alpha/2)
    hi = np.quantile(medians, 1 - alpha/2)
    return (float(np.median(arr)), float(lo), float(hi))


def iqr(arr):
    arr = np.asarray(arr, dtype=float)
    arr = arr[~np.isnan(arr)]
    if len(arr) == 0:
        return (np.nan, np.nan)
    return (float(np.quantile(arr, 0.25)), float(np.quantile(arr, 0.75)))

OUT_DIR = "/home/pi/terrarium-paper/website/content/blog/light-curve-c"
INFLUX = "http://localhost:8086"
DB = "highland"

# Window definitions (UTC; CEST = UTC + 2)
PRE_START   = "2026-04-13T00:00:00Z"
PRE_END     = "2026-05-03T23:59:59Z"
POST_START  = "2026-05-05T00:00:00Z"
POST_END    = "2026-05-21T23:59:59Z"   # cut at summer-onset 2026-05-22

COLORS = {
    "pre": "#777777",       # grey baseline
    "post": "#4a8cd0",      # post-curve blue
    "post_cool": "#4a8cd0",
    "post_warm": "#c0504d", # red for summer slice
    "target": "#c0504d",
}

plt.rcParams.update({
    "figure.dpi": 110, "savefig.dpi": 130, "font.family": "DejaVu Sans",
    "font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.alpha": 0.25, "grid.linewidth": 0.5,
})

# ── Influx helpers ────────────────────────────────────────────────────────

def influx_q(q):
    url = f"{INFLUX}/query?db={DB}&q={urllib.parse.quote(q)}"
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)

def pull_window(meas, start, end):
    """Pull a measurement over a window. Return list of (utc_dt, value)."""
    q = f"SELECT value FROM {meas} WHERE time >= '{start}' AND time <= '{end}'"
    d = influx_q(q)
    out = []
    try:
        for ts, v in d["results"][0]["series"][0]["values"]:
            if v is None: continue
            ts_clean = ts.rstrip("Z")
            if "." in ts_clean:
                base, frac = ts_clean.split(".", 1)
                ts_clean = base + "." + frac[:6]
            dt = datetime.fromisoformat(ts_clean).replace(tzinfo=timezone.utc)
            out.append((dt, float(v)))
    except (KeyError, IndexError):
        pass
    return out

# ── Hour-of-day stats ─────────────────────────────────────────────────────

def hourly_stats(pairs):
    """Return (hours, median, q1, q3) — robust descriptive for hour-of-day bins."""
    by_hour = defaultdict(list)
    for dt, v in pairs:
        cest = dt + timedelta(hours=2)
        by_hour[cest.hour].append(v)
    hours = sorted(by_hour.keys())
    meds = np.array([np.median(by_hour[h]) for h in hours])
    q1s  = np.array([np.quantile(by_hour[h], 0.25) for h in hours])
    q3s  = np.array([np.quantile(by_hour[h], 0.75) for h in hours])
    return np.array(hours), meds, q1s, q3s

def plot_overlay(ax, h_pre, m_pre, q1_pre, q3_pre, h_post, m_post, q1_post, q3_post, ylabel, title):
    ax.fill_between(h_pre, q1_pre, q3_pre, color=COLORS["pre"], alpha=0.15, label="PRE IQR")
    ax.plot(h_pre, m_pre, color=COLORS["pre"], lw=2.0, ls="--", label="PRE Curve C median (2026-04-13 → 05-03)")
    ax.fill_between(h_post, q1_post, q3_post, color=COLORS["post"], alpha=0.20, label="POST IQR")
    ax.plot(h_post, m_post, color=COLORS["post"], lw=2.4, label="POST Curve C median (2026-05-05 → 05-21)")
    ax.set_xlabel("Hour of day (CEST)")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.set_xticks(range(0, 24, 3))
    ax.set_xticklabels([f"{h:02d}:00" for h in range(0, 24, 3)])
    ax.legend(loc="best", framealpha=0.9, fontsize=8)

# ── Main analysis ─────────────────────────────────────────────────────────

print(f"Light Curve C — 3-week followup")
print(f"PRE  : {PRE_START}  →  {PRE_END}")
print(f"POST : {POST_START}  →  {POST_END}\n")

print("Pulling cabinet T, RH and outlet PWM...")
pre_t  = pull_window("local_temperature", PRE_START, PRE_END)
pre_h  = pull_window("local_humidity",    PRE_START, PRE_END)
pre_p  = pull_window("fan_pwm_outlet",    PRE_START, PRE_END)
post_t = pull_window("local_temperature", POST_START, POST_END)
post_h = pull_window("local_humidity",    POST_START, POST_END)
post_p = pull_window("fan_pwm_outlet",    POST_START, POST_END)
print(f"  pre  T:{len(pre_t)}  H:{len(pre_h)}  Pout:{len(pre_p)}")
print(f"  post T:{len(post_t)} H:{len(post_h)} Pout:{len(post_p)}\n")

# Headline numbers
def afternoon_creep_rh(pairs, win=(15, 18)):
    """Mean RH during the 15:00-18:00 CEST 'creep' window."""
    vals = []
    for dt, v in pairs:
        cest = dt + timedelta(hours=2)
        if win[0] <= cest.hour < win[1]:
            vals.append(v)
    return np.mean(vals), np.std(vals), len(vals)

m_pre, s_pre, n_pre   = afternoon_creep_rh(pre_h)
m_post, s_post, n_post = afternoon_creep_rh(post_h)
print(f"AFTERNOON RH (15:00-18:00 CEST):")
print(f"  PRE  Curve C: {m_pre:.2f}% (sd {s_pre:.2f}, n={n_pre})")
print(f"  POST Curve C: {m_post:.2f}% (sd {s_post:.2f}, n={n_post})")
print(f"  Δ           : {m_post - m_pre:+.2f} pp\n")

# Same window cabinet temp
def afternoon_t(pairs, win=(15, 18)):
    vals = []
    for dt, v in pairs:
        cest = dt + timedelta(hours=2)
        if win[0] <= cest.hour < win[1]:
            vals.append(v)
    return np.mean(vals), np.std(vals), len(vals)
m_tpre,  s_tpre,  _ = afternoon_t(pre_t)
m_tpost, s_tpost, _ = afternoon_t(post_t)
print(f"AFTERNOON CABINET T (15:00-18:00 CEST):")
print(f"  PRE  Curve C: {m_tpre:.2f}°C (sd {s_tpre:.2f})")
print(f"  POST Curve C: {m_tpost:.2f}°C (sd {s_tpost:.2f})")
print(f"  Δ           : {m_tpost - m_tpre:+.2f} °C\n")

# Outlet PWM (RBE — different sample count behavior, take mean weighted by time)
m_ppre,  _, _ = afternoon_t(pre_p)
m_ppost, _, _ = afternoon_t(post_p)
print(f"OUTLET PWM 14:00-17:00 (RBE samples, raw mean):")
print(f"  PRE : {m_ppre:.1f}   POST: {m_ppost:.1f}   Δ: {m_ppost - m_ppre:+.1f}\n")

# Mist event counts (daily)
def daily_mist_count(start, end):
    q = (f"SELECT count(*) FROM mist_event WHERE time >= '{start}' AND time <= '{end}' "
         f"GROUP BY time(1d) fill(0)")
    d = influx_q(q)
    counts = []
    try:
        for ts, c in d["results"][0]["series"][0]["values"]:
            counts.append(c or 0)
    except (KeyError, IndexError):
        pass
    return counts
pre_mist  = daily_mist_count(PRE_START, PRE_END)
post_mist = daily_mist_count(POST_START, POST_END)
print(f"MIST EVENTS / DAY:")
print(f"  PRE : mean {np.mean(pre_mist):.1f}, median {np.median(pre_mist):.0f}, n={len(pre_mist)} days")
print(f"  POST: mean {np.mean(post_mist):.1f}, median {np.median(post_mist):.0f}, n={len(post_mist)} days\n")

print("(Summer slice removed — POST window now caps at 2026-05-21, both windows season-controlled)\n")

# ── ROBUST DESCRIPTIVES: median + IQR + bootstrap 95% CI of the median ────

def afternoon_vals(pairs, win=(15, 18)):
    return [v for dt, v in pairs
            if win[0] <= (dt + timedelta(hours=2)).hour < win[1]]

print("===== ROBUST DESCRIPTIVES (median + IQR + bootstrap 95% CI of median) =====\n")

for label, pre_pairs, post_pairs, unit in [
    ("Afternoon RH (15-18 CEST)",       pre_h, post_h, "%"),
    ("Afternoon cabinet T (15-18 CEST)", pre_t, post_t, "°C"),
    ("Afternoon outlet PWM (15-18 CEST, RBE)", pre_p, post_p, ""),
]:
    pre_vals  = afternoon_vals(pre_pairs)
    post_vals = afternoon_vals(post_pairs)
    pre_med, pre_lo, pre_hi   = bootstrap_median_ci(pre_vals)
    post_med, post_lo, post_hi = bootstrap_median_ci(post_vals)
    pre_q1, pre_q3   = iqr(pre_vals)
    post_q1, post_q3 = iqr(post_vals)
    print(f"{label}")
    print(f"  PRE  median {pre_med:.2f}{unit}  IQR [{pre_q1:.2f}, {pre_q3:.2f}]  95% CI [{pre_lo:.2f}, {pre_hi:.2f}]  n={len(pre_vals)}")
    print(f"  POST median {post_med:.2f}{unit}  IQR [{post_q1:.2f}, {post_q3:.2f}]  95% CI [{post_lo:.2f}, {post_hi:.2f}]  n={len(post_vals)}")
    print(f"  Δ median {post_med - pre_med:+.2f}{unit}\n")

# Mist events daily — already inherently discrete day-level
pre_med_mist, lo, hi = bootstrap_median_ci(pre_mist)
post_med_mist, lo2, hi2 = bootstrap_median_ci(post_mist)
q1_pre, q3_pre = iqr(pre_mist)
q1_post, q3_post = iqr(post_mist)
print(f"Mist events / day")
print(f"  PRE  median {pre_med_mist:.0f}  IQR [{q1_pre:.0f}, {q3_pre:.0f}]  95% CI [{lo:.0f}, {hi:.0f}]  n={len(pre_mist)} days")
print(f"  POST median {post_med_mist:.0f}  IQR [{q1_post:.0f}, {q3_post:.0f}]  95% CI [{lo2:.0f}, {hi2:.0f}]  n={len(post_mist)} days")
print(f"  Δ median {post_med_mist - pre_med_mist:+.0f}\n")


# ── WBT-ADJUSTED OLS ──────────────────────────────────────────────────────

print("===== WBT-ADJUSTED OLS: cabinet_RH ~ POST_dummy + room_WBT =====\n")

# Pull room T and RH for the same windows; compute WBT
pre_room_t = pull_window("room_temperature", PRE_START, PRE_END)
pre_room_h = pull_window("room_humidity",    PRE_START, PRE_END)
post_room_t = pull_window("room_temperature", POST_START, POST_END)
post_room_h = pull_window("room_humidity",    POST_START, POST_END)
print(f"  room samples PRE  T:{len(pre_room_t)} H:{len(pre_room_h)}")
print(f"  room samples POST T:{len(post_room_t)} H:{len(post_room_h)}")

def to_df_5min(pairs, name):
    """Convert (ts, value) pairs to a 5-min resampled DataFrame.
    Resampling FIRST per-series avoids losing rows in inner joins because
    cabinet T and H samples have near-equal but not identical timestamps."""
    if not pairs:
        return pd.DataFrame(columns=[name])
    df = pd.DataFrame(pairs, columns=["ts", name]).set_index("ts")
    return df.resample("5min").mean(numeric_only=True)

def build_window_df(t_pairs, h_pairs, rt_pairs, rh_pairs, post_flag):
    parts = [
        to_df_5min(t_pairs,  "cab_t"),
        to_df_5min(h_pairs,  "cab_h"),
        to_df_5min(rt_pairs, "room_t"),
        to_df_5min(rh_pairs, "room_h"),
    ]
    df = parts[0]
    for p in parts[1:]:
        df = df.join(p, how="outer")
    df = df.dropna()  # require all four columns
    df["post"] = post_flag
    df["hour_cest"] = (df.index + pd.Timedelta(hours=2)).hour
    df["day_cest"]  = (df.index + pd.Timedelta(hours=2)).date
    df["room_wbt"] = wbt_stull(df["room_t"].values, df["room_h"].values)
    return df

df_pre  = build_window_df(pre_t,  pre_h,  pre_room_t,  pre_room_h,  0)
df_post = build_window_df(post_t, post_h, post_room_t, post_room_h, 1)
df = pd.concat([df_pre, df_post])
print(f"  5-min aligned 4-col rows: PRE {len(df_pre)}  POST {len(df_post)}  total {len(df)}")

# Restrict to the afternoon window 15-18 CEST for the headline model
df_aft = df[df["hour_cest"].between(15, 17)].copy()
print(f"  afternoon (15-18 CEST) rows: {len(df_aft)}")

# Use day-clustered SE for autocorrelation robustness (samples within a day
# share unobserved daily weather noise). Both HC3 and cluster-by-day are reported.
day_clusters = df_aft["day_cest"].astype(str).values

# Naive (unadjusted) model first, for comparison
y = df_aft["cab_h"].astype(float)
X0 = sm.add_constant(df_aft[["post"]].astype(float))
m0 = sm.OLS(y, X0).fit(cov_type="cluster", cov_kwds={"groups": day_clusters})
print(f"\nUnadjusted model (cabinet_RH ~ POST):  [cluster-robust SE by day]")
print(f"  POST coefficient   = {m0.params['post']:+.3f} pp  (SE {m0.bse['post']:.3f}, "
      f"95% CI [{m0.conf_int().loc['post',0]:+.3f}, {m0.conf_int().loc['post',1]:+.3f}], "
      f"p={m0.pvalues['post']:.4g})")
print(f"  R² = {m0.rsquared:.3f}, n={int(m0.nobs)}  (n_days={df_aft['day_cest'].nunique()})")

# Adjusted model with room_wbt as covariate
X1 = sm.add_constant(df_aft[["post", "room_wbt"]].astype(float))
m1 = sm.OLS(y, X1).fit(cov_type="cluster", cov_kwds={"groups": day_clusters})
print(f"\nAdjusted model (cabinet_RH ~ POST + room_WBT):  [cluster-robust SE]")
for k in ["post", "room_wbt"]:
    print(f"  {k:9} = {m1.params[k]:+.3f}  (SE {m1.bse[k]:.3f}, "
          f"95% CI [{m1.conf_int().loc[k,0]:+.3f}, {m1.conf_int().loc[k,1]:+.3f}], "
          f"p={m1.pvalues[k]:.4g})")
print(f"  R² = {m1.rsquared:.3f}, n={int(m1.nobs)}")

# Fully-saturated model: room_t + room_h separately
X2 = sm.add_constant(df_aft[["post", "room_t", "room_h"]].astype(float))
m2 = sm.OLS(y, X2).fit(cov_type="cluster", cov_kwds={"groups": day_clusters})
print(f"\nFully-saturated model (cabinet_RH ~ POST + room_T + room_H):  [cluster-robust SE]")
for k in ["post", "room_t", "room_h"]:
    print(f"  {k:9} = {m2.params[k]:+.3f}  (SE {m2.bse[k]:.3f}, "
          f"95% CI [{m2.conf_int().loc[k,0]:+.3f}, {m2.conf_int().loc[k,1]:+.3f}], "
          f"p={m2.pvalues[k]:.4g})")
print(f"  R² = {m2.rsquared:.3f}, n={int(m2.nobs)}")

print()

# ── Plots ─────────────────────────────────────────────────────────────────

# ─── Original baseline charts (PRE only, mean ± 95% CI) ──────────────────
# These match the captions in the experiment-design section of the blog post
# (lines 72/74/76 reference 'last 3 weeks' as the pre-curve baseline).

def pre_only_meanCI(pairs):
    by_hour = defaultdict(list)
    for dt, v in pairs:
        cest = dt + timedelta(hours=2)
        by_hour[cest.hour].append(v)
    hours = sorted(by_hour.keys())
    means = np.array([np.mean(by_hour[h]) for h in hours])
    sems  = np.array([np.std(by_hour[h], ddof=1)/math.sqrt(len(by_hour[h]))
                       if len(by_hour[h]) > 1 else 0 for h in hours])
    return np.array(hours), means, sems

# Pull target series for the baseline charts (they had cabinet+target overlays)
pre_target_t = pull_window("target_temperature_computed", PRE_START, PRE_END)
pre_target_h = pull_window("target_humidity_computed",    PRE_START, PRE_END)

def baseline_plot(pairs_cab, pairs_tgt, color_cab, color_tgt, ylabel, title, out, extras=None):
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    h, m, s = pre_only_meanCI(pairs_cab)
    ax.fill_between(h, m-1.96*s, m+1.96*s, color=color_cab, alpha=0.18)
    ax.plot(h, m, color=color_cab, lw=2.0, label=f"cabinet ({ylabel.lower()})")
    if pairs_tgt:
        h2, m2, s2 = pre_only_meanCI(pairs_tgt)
        ax.fill_between(h2, m2-1.96*s2, m2+1.96*s2, color=color_tgt, alpha=0.18)
        ax.plot(h2, m2, color=color_tgt, lw=2.0, label="target")
    ax.set_xlabel("Hour of day (CEST)")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.set_xticks(range(0, 24, 3))
    ax.set_xticklabels([f"{h:02d}:00" for h in range(0, 24, 3)])
    if extras: extras(ax)
    ax.legend(loc="best", framealpha=0.9, fontsize=9)
    plt.tight_layout()
    plt.savefig(out, bbox_inches="tight")
    plt.close()
    print(f"  → {out}")

baseline_plot(pre_t, pre_target_t, "#3b76b3", "#c0504d",
              "Temperature (°C)",
              "Cabinet vs target temperature — last 3 weeks (PRE Curve C baseline)",
              f"{OUT_DIR}/temperature-3w.png")

def humi_extras(ax):
    ax.axhline(75, ls=":", lw=0.8, color="#777", alpha=0.5)
    ax.axhline(95, ls=":", lw=0.8, color="#777", alpha=0.5)
    ax.text(23.5, 75.5, "75 % floor", fontsize=8, color="#777", ha="right")
    ax.text(23.5, 95.5, "95 % cap",   fontsize=8, color="#777", ha="right")

baseline_plot(pre_h, pre_target_h, "#3b76b3", "#c0504d",
              "Relative humidity (%)",
              "Cabinet vs target humidity — last 3 weeks (PRE Curve C baseline)",
              f"{OUT_DIR}/humidity-3w.png", extras=humi_extras)

baseline_plot(pre_p, None, "#dc8a3a", None,
              "Outlet fan PWM (0–255)",
              "Outlet fan PWM (P45) — last 3 weeks (PRE Curve C baseline)",
              f"{OUT_DIR}/pwm-outlet-3w.png")

# ─── Comparison charts (PRE vs POST overlay) — separate filenames ─────────

fig, ax = plt.subplots(figsize=(8.5, 4.5))
h, m, q1, q3   = hourly_stats(pre_t)
h2, m2, q12, q32 = hourly_stats(post_t)
plot_overlay(ax, h, m, q1, q3, h2, m2, q12, q32,
             "Temperature (°C)",
             "Cabinet temperature, hour-of-day median ± IQR (PRE vs POST Curve C)")
plt.tight_layout()
plt.savefig(f"{OUT_DIR}/temperature-prepost.png", bbox_inches="tight")
plt.close()
print(f"  → {OUT_DIR}/temperature-prepost.png")

fig, ax = plt.subplots(figsize=(8.5, 4.5))
h, m, q1, q3   = hourly_stats(pre_h)
h2, m2, q12, q32 = hourly_stats(post_h)
plot_overlay(ax, h, m, q1, q3, h2, m2, q12, q32,
             "Relative humidity (%)",
             "Cabinet humidity, hour-of-day median ± IQR (PRE vs POST Curve C)")
ax.axhline(75, ls=":", lw=0.8, color="#777", alpha=0.5)
ax.axhline(95, ls=":", lw=0.8, color="#777", alpha=0.5)
ax.text(23.5, 75.5, "75 % floor", fontsize=8, color="#777", ha="right")
plt.tight_layout()
plt.savefig(f"{OUT_DIR}/humidity-prepost.png", bbox_inches="tight")
plt.close()
print(f"  → {OUT_DIR}/humidity-prepost.png")

fig, ax = plt.subplots(figsize=(8.5, 4.5))
h, m, q1, q3   = hourly_stats(pre_p)
h2, m2, q12, q32 = hourly_stats(post_p)
plot_overlay(ax, h, m, q1, q3, h2, m2, q12, q32,
             "Outlet fan PWM (0–255)",
             "Outlet fan PWM, hour-of-day median ± IQR (PRE vs POST Curve C)")
plt.tight_layout()
plt.savefig(f"{OUT_DIR}/pwm-outlet-prepost.png", bbox_inches="tight")
plt.close()
print(f"  → {OUT_DIR}/pwm-outlet-prepost.png")

# Afternoon creep focus 12:00-19:00 — median + IQR
fig, ax = plt.subplots(figsize=(7.5, 4.0))
def hourly_subset(pairs, lo=12, hi=20):
    by_hour = defaultdict(list)
    for dt, v in pairs:
        cest = dt + timedelta(hours=2)
        if lo <= cest.hour < hi:
            by_hour[cest.hour].append(v)
    hours = sorted(by_hour.keys())
    meds = np.array([np.median(by_hour[h]) for h in hours])
    q1s  = np.array([np.quantile(by_hour[h], 0.25) for h in hours])
    q3s  = np.array([np.quantile(by_hour[h], 0.75) for h in hours])
    return np.array(hours), meds, q1s, q3s
hh, mm, q1, q3   = hourly_subset(pre_h)
hh2, mm2, q12, q32 = hourly_subset(post_h)
ax.fill_between(hh, q1, q3, color=COLORS["pre"], alpha=0.15, label="PRE IQR")
ax.plot(hh, mm, color=COLORS["pre"], lw=2.0, ls="--", label="PRE median", marker="o")
ax.fill_between(hh2, q12, q32, color=COLORS["post"], alpha=0.20, label="POST IQR")
ax.plot(hh2, mm2, color=COLORS["post"], lw=2.4, label="POST median", marker="o")
ax.axvspan(15, 18, color="#ffe1a8", alpha=0.35, zorder=0)
ax.set_xlabel("Hour of day (CEST)")
ax.set_ylabel("Relative humidity (%)")
ax.set_title("Afternoon humidity profile — median ± IQR by hour\nHighlighted band = 15:00-18:00 creep window")
ax.legend(loc="best", framealpha=0.9, fontsize=8)
plt.tight_layout()
plt.savefig(f"{OUT_DIR}/afternoon-creep.png", bbox_inches="tight")
plt.close()
print(f"  → {OUT_DIR}/afternoon-creep.png")

# Mist daily distribution
fig, ax = plt.subplots(figsize=(7.0, 3.8))
ax.hist([pre_mist, post_mist], bins=range(0, max(max(pre_mist, default=0), max(post_mist, default=0)) + 5, 2),
        label=["PRE","POST"], color=[COLORS["pre"], COLORS["post"]], alpha=0.7, edgecolor="white")
ax.axvline(np.mean(pre_mist),  color=COLORS["pre"],  ls="--", lw=1.0)
ax.axvline(np.mean(post_mist), color=COLORS["post"], ls="--", lw=1.2)
ax.set_xlabel("Mist events per day")
ax.set_ylabel("Number of days")
ax.set_title(f"Daily mist event count distribution\nPRE mean {np.mean(pre_mist):.1f}/day vs POST mean {np.mean(post_mist):.1f}/day")
ax.legend(loc="best", framealpha=0.9, fontsize=9)
plt.tight_layout()
plt.savefig(f"{OUT_DIR}/mist-daily-prepost.png", bbox_inches="tight")
plt.close()
print(f"  → {OUT_DIR}/mist-daily-prepost.png")

print("\nDone.")
