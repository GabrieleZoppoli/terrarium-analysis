#!/usr/bin/env python3
"""
Morning A/B — outcome = fraction of time |humi-target| <= BAND, in window.

Spec : in_band_frac ~ treatment + room_humi + room_temp + post_clean

Time-in-band is a stability metric: a 255-PWM blast (A) reaches target faster
but might overshoot; a 75-PWM gentle (B) is slower but smoother. Mean-excess
can't distinguish those — fraction-in-band can.
"""
import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from collections import defaultdict
from math import ceil

import pandas as pd
import statsmodels.formula.api as smf

START = "2026-04-15T00:00:00Z"
WIN_START_MIN = 4 * 60
WIN_END_MIN = 13 * 60
CLEAN_DATE = "2026-04-30"
BAND = 3.0  # %  (±3 absolute humidity points)


def q(s):
    url = "http://localhost:8086/query?db=highland&q=" + urllib.parse.quote(s)
    return json.load(urllib.request.urlopen(url, timeout=15))


def pull(meas):
    r = q(f"SELECT time, value FROM {meas} WHERE time > '{START}' ORDER BY time")
    s = r["results"][0].get("series", [])
    if not s:
        return []
    return [(datetime.fromisoformat(v[0].replace("Z", "+00:00")), v[1]) for v in s[0]["values"]]


def cest(t):
    return t + timedelta(hours=2)


def in_window(t):
    c = cest(t)
    m = c.hour * 60 + c.minute
    return WIN_START_MIN <= m < WIN_END_MIN


print("Pulling data ...")
humi = pull("local_humidity")
target = pull("target_humidity_computed")
room_humi_raw = pull("room_humidity")
room_temp_raw = pull("room_temperature")
exp_pairs = pull("morning_experiment")

# Index target by time for nearest-lookup
target_sorted = sorted(target, key=lambda x: x[0])


def near(pairs, t, tol=180):
    lo, hi = 0, len(pairs) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if pairs[mid][0] < t:
            lo = mid + 1
        else:
            hi = mid
    cands = []
    if lo > 0:
        cands.append(pairs[lo - 1])
    if lo < len(pairs):
        cands.append(pairs[lo])
    best, bd = None, tol
    for tp, tv in cands:
        d = abs((tp - t).total_seconds())
        if d < bd:
            bd, best = d, tv
    return best


# Per-day in-band fraction
per_day = defaultdict(lambda: {"in": 0, "total": 0})
for t, h in humi:
    if not in_window(t):
        continue
    tg = near(target_sorted, t)
    if tg is None:
        continue
    day = cest(t).strftime("%Y-%m-%d")
    per_day[day]["total"] += 1
    if abs(h - tg) <= BAND:
        per_day[day]["in"] += 1

# Daily mean room covariates
def daily_mean_window(pairs):
    bucket = defaultdict(list)
    for t, v in pairs:
        if in_window(t):
            bucket[cest(t).strftime("%Y-%m-%d")].append(v)
    return {d: sum(vs) / len(vs) for d, vs in bucket.items() if vs}

room_humi = daily_mean_window(room_humi_raw)
room_temp = daily_mean_window(room_temp_raw)

exp_bucket = defaultdict(list)
for t, v in exp_pairs:
    if in_window(t):
        exp_bucket[cest(t).strftime("%Y-%m-%d")].append(int(v))
treatment = {}
for d, vs in exp_bucket.items():
    a = vs.count(1); b = vs.count(2)
    treatment[d] = "A" if a > b else ("B" if b > a else None)

rows = []
for d in sorted(per_day.keys()):
    if per_day[d]["total"] < 100 or treatment.get(d) not in ("A", "B"):
        continue
    if d not in room_humi or d not in room_temp:
        continue
    in_frac = per_day[d]["in"] / per_day[d]["total"]
    rows.append({
        "day": d,
        "treatment": treatment[d],
        "treatment_A": 1 if treatment[d] == "A" else 0,
        "in_band_frac": in_frac,
        "in_band_min": int(in_frac * 540),  # 540 min in window
        "room_humi": room_humi[d],
        "room_temp": room_temp[d],
        "post_clean": 1 if d > CLEAN_DATE else 0,
    })

df = pd.DataFrame(rows)
print(f"\nDays included: {len(df)}  (band = ±{BAND}%, window = 04:00–13:00 CEST = 540 min)")
print(f"  PRE-clean : A={((df.post_clean == 0) & (df.treatment == 'A')).sum()}  "
      f"B={((df.post_clean == 0) & (df.treatment == 'B')).sum()}")
print(f"  POST-clean: A={((df.post_clean == 1) & (df.treatment == 'A')).sum()}  "
      f"B={((df.post_clean == 1) & (df.treatment == 'B')).sum()}")

print("\n--- Daily summary ---")
print(df.to_string(index=False, float_format=lambda x: f"{x:.3f}"))

print("\n--- Naive ---")
m = smf.ols("in_band_frac ~ treatment_A", data=df).fit()
print(m.summary().tables[1])
print(f"R² = {m.rsquared:.3f}  σ_resid = {m.resid.std():.3f}")

print("\n--- Covariate-adjusted ---")
m2 = smf.ols("in_band_frac ~ treatment_A + room_humi + room_temp + post_clean", data=df).fit()
print(m2.summary().tables[1])
print(f"R² = {m2.rsquared:.3f}  σ_resid = {m2.resid.std():.3f}")

beta = m2.params.get("treatment_A", float("nan"))
se = m2.bse.get("treatment_A", float("nan"))
p = m2.pvalues.get("treatment_A", float("nan"))
ci = m2.conf_int().loc["treatment_A"].tolist()
print(f"\nTreatment A effect on in-band fraction: {beta:+.3f}  SE={se:.3f}  p={p:.3f}  95%CI=[{ci[0]:+.3f}, {ci[1]:+.3f}]")
print(f"  Equivalent in minutes: {beta*540:+.1f} min/day  CI=[{ci[0]*540:+.0f}, {ci[1]*540:+.0f}] min")

if df.shape[0] > 4:
    sigma = m2.resid.std()
    print(f"\nPower (covariate-adjusted σ={sigma:.3f}):")
    for delta_min in (10, 30, 60):
        delta = delta_min / 540.0
        n_per_arm = ceil(2 * (1.96 + 0.84) ** 2 * sigma ** 2 / delta ** 2)
        print(f"  Δ={delta_min:>3d} min/day ({delta*100:.1f}%): need ~{n_per_arm} days per arm")
