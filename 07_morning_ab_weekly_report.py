#!/usr/bin/env python3
"""
Morning A/B — combined weekly report.

Fits both candidate outcomes in one pull:
  Y1 = local_humi window mean (level metric)
  Y2 = fraction of samples with |humi - target| <= 3% (stability metric)

Both with the same covariate spec: treatment_A + room_humi + room_temp + post_clean.
Treatment is randomised by day-of-year parity, so OLS is causally interpretable.

Outputs to stdout + a dated text file in ~/terrarium-analysis/reports/.
Designed for weekly cron run.

Usage:
  python3 07_morning_ab_weekly_report.py [--start YYYY-MM-DD] [--band PCT]
"""
import argparse
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from collections import defaultdict
from math import ceil

import pandas as pd
import statsmodels.formula.api as smf

WIN_START_MIN = 4 * 60       # 04:00 CEST
WIN_END_MIN = 13 * 60        # 13:00 CEST
CLEAN_DATE = "2026-04-30"
DEFAULT_START = "2026-04-15"  # morning A/B FORCE-fan-speed fix
REPORT_DIR = os.path.expanduser("~/terrarium-analysis/reports")


def q(s):
    url = "http://localhost:8086/query?db=highland&q=" + urllib.parse.quote(s)
    return json.load(urllib.request.urlopen(url, timeout=20))


def pull(meas, since):
    r = q(f"SELECT time, value FROM {meas} WHERE time > '{since}' ORDER BY time")
    s = r["results"][0].get("series", [])
    return [(datetime.fromisoformat(v[0].replace("Z", "+00:00")), v[1]) for v in s[0]["values"]] if s else []


def cest(t): return t + timedelta(hours=2)
def in_window(t):
    c = cest(t); m = c.hour * 60 + c.minute
    return WIN_START_MIN <= m < WIN_END_MIN


def daily_window_mean(pairs):
    bucket = defaultdict(list)
    for t, v in pairs:
        if in_window(t): bucket[cest(t).strftime("%Y-%m-%d")].append(v)
    return {d: sum(vs) / len(vs) for d, vs in bucket.items() if vs}


def fit_and_summarise(df, formula, label, lines):
    m = smf.ols(formula, data=df).fit()
    lines.append(f"\n--- {label}: {formula} ---")
    lines.append(str(m.summary().tables[1]))
    sigma = m.resid.std()
    lines.append(f"R² = {m.rsquared:.3f}    σ_resid = {sigma:.3f}")
    if "treatment_A" in m.params.index:
        beta = m.params["treatment_A"]; se = m.bse["treatment_A"]
        p = m.pvalues["treatment_A"]; ci = m.conf_int().loc["treatment_A"].tolist()
        lines.append(f"Treatment A effect: {beta:+.3f}  SE={se:.3f}  p={p:.3f}  95%CI=[{ci[0]:+.3f}, {ci[1]:+.3f}]")
    return m, sigma


def power_table(sigma, deltas, label, lines):
    lines.append(f"\nPower (σ={sigma:.3f}):")
    for delta in deltas:
        n = ceil(2 * (1.96 + 0.84) ** 2 * sigma ** 2 / delta ** 2)
        lines.append(f"  to detect Δ={delta:.3f} {label}: ~{n} days/arm")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default=DEFAULT_START)
    ap.add_argument("--band", type=float, default=3.0)
    args = ap.parse_args()
    since = f"{args.start}T00:00:00Z"

    lines = []
    today = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines.append(f"# Morning A/B Weekly Report — {today}")
    lines.append(f"Window: 04:00–13:00 CEST   Band: ±{args.band}%   Data since: {args.start}")
    lines.append(f"Treatment: A=255 PWM blast (even DoY), B=75 PWM gentle (odd DoY)")

    humi = pull("local_humidity", since)
    target = pull("target_humidity_computed", since)
    rh_raw = pull("room_humidity", since)
    rt_raw = pull("room_temperature", since)
    exp = pull("morning_experiment", since)

    # nearest target lookup
    tg_sorted = sorted(target, key=lambda x: x[0])
    def near_target(t, tol=180):
        lo, hi = 0, len(tg_sorted) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if tg_sorted[mid][0] < t: lo = mid + 1
            else: hi = mid
        cands = []
        if lo > 0: cands.append(tg_sorted[lo - 1])
        if lo < len(tg_sorted): cands.append(tg_sorted[lo])
        best, bd = None, tol
        for tp, tv in cands:
            d = abs((tp - t).total_seconds())
            if d < bd: bd, best = d, tv
        return best

    # daily aggregations
    humi_mean = daily_window_mean(humi)
    rh = daily_window_mean(rh_raw)
    rt = daily_window_mean(rt_raw)

    # treatment by day
    expb = defaultdict(list)
    for t, v in exp:
        if in_window(t): expb[cest(t).strftime("%Y-%m-%d")].append(int(v))
    treat = {}
    for d, vs in expb.items():
        a = vs.count(1); b = vs.count(2)
        treat[d] = "A" if a > b else ("B" if b > a else None)

    # in-band fraction
    perday = defaultdict(lambda: {"in": 0, "total": 0})
    for t, h in humi:
        if not in_window(t): continue
        tg = near_target(t)
        if tg is None: continue
        d = cest(t).strftime("%Y-%m-%d")
        perday[d]["total"] += 1
        if abs(h - tg) <= args.band: perday[d]["in"] += 1

    rows = []
    for d in sorted(humi_mean.keys()):
        if d not in rh or d not in rt: continue
        if treat.get(d) not in ("A", "B"): continue
        if perday[d]["total"] < 100: continue
        rows.append({
            "day": d,
            "treatment": treat[d],
            "treatment_A": 1 if treat[d] == "A" else 0,
            "local_humi": humi_mean[d],
            "in_band_frac": perday[d]["in"] / perday[d]["total"],
            "room_humi": rh[d],
            "room_temp": rt[d],
            "post_clean": 1 if d > CLEAN_DATE else 0,
        })
    df = pd.DataFrame(rows)

    lines.append(f"\nDays included: {len(df)}")
    counts = df.groupby(["post_clean", "treatment"]).size().to_dict()
    for k, v in counts.items():
        phase = "POST" if k[0] else "PRE"
        lines.append(f"  {phase}-clean / Treatment {k[1]}: {v} days")

    lines.append("\n--- Daily values ---")
    lines.append(df.to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    if len(df) >= 4:
        # Y1: local humidity (level)
        m1, s1 = fit_and_summarise(df, "local_humi ~ treatment_A + room_humi + room_temp + post_clean",
                                    "Y1 = local_humi (window mean)", lines)
        power_table(s1, (0.5, 1.0, 2.0), "% local_humi", lines)

        # Y2: in-band fraction
        m2, s2 = fit_and_summarise(df, "in_band_frac ~ treatment_A + room_humi + room_temp + post_clean",
                                    f"Y2 = fraction within ±{args.band}% of target", lines)
        # convert deltas: 10/30/60 min/day in 540-min window
        power_table(s2, (10/540, 30/540, 60/540), "in-band fraction", lines)
        # also per-min
        lines.append(f"\nIn min/day: σ_resid_min={s2*540:.1f} min")
        for d in (10, 30, 60):
            n = ceil(2 * (1.96 + 0.84) ** 2 * (s2 * 540) ** 2 / d ** 2)
            lines.append(f"  to detect Δ={d:>3d} min/day in-band: ~{n} days/arm")

        # Verdict block
        lines.append("\n--- VERDICT ---")
        for label, mdl in [("Y1 local_humi", m1), ("Y2 in_band_frac", m2)]:
            beta = mdl.params["treatment_A"]; p = mdl.pvalues["treatment_A"]
            sig = "SIGNIFICANT" if p < 0.05 else ("trending" if p < 0.10 else "not significant")
            lines.append(f"  {label:<20}  Treatment A: {beta:+.3f}  p={p:.3f}  ({sig})")
    else:
        lines.append("\nInsufficient data for regression (need >=4 days).")

    out = "\n".join(lines)
    print(out)

    os.makedirs(REPORT_DIR, exist_ok=True)
    fname = os.path.join(REPORT_DIR, f"ab-weekly-{datetime.now().strftime('%Y%m%d')}.txt")
    with open(fname, "w") as f:
        f.write(out + "\n")
    print(f"\n[saved to {fname}]")


if __name__ == "__main__":
    main()
