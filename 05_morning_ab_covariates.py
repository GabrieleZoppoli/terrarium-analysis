#!/usr/bin/env python3
"""
Morning A/B experiment — covariate-adjusted analysis.

Outcome: local_humi window mean (04:00–13:00 CEST)
Spec   : local_humi ~ treatment + room_humi + room_temp + post_clean

Treatment: A=255 PWM blast, B=75 PWM gentle (alternating by day-of-year)
Window  : 04:00–13:00 CEST (where the morning blast acts)
Window restart: 2026-04-15 (after the FORCE-fan-speed fix)
Structural break: 2026-04-30 (deep clean + 3-fan restoration)

Bad controls explicitly excluded:
  - freezer_status (downstream of treatment via cabinet temp)
  - target_humi    (post-clean floor change creates bias)
"""
import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from collections import defaultdict

import pandas as pd
import statsmodels.formula.api as smf

START = "2026-04-15T00:00:00Z"
WIN_START_MIN = 4 * 60     # 04:00 CEST
WIN_END_MIN = 13 * 60      # 13:00 CEST
CLEAN_DATE = "2026-04-30"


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


def daily_mean(pairs):
    bucket = defaultdict(list)
    for t, v in pairs:
        if in_window(t):
            bucket[cest(t).strftime("%Y-%m-%d")].append(v)
    return {d: sum(vs) / len(vs) for d, vs in bucket.items() if vs}


print("Pulling InfluxDB data ...")
humi = daily_mean(pull("local_humidity"))
room_humi = daily_mean(pull("room_humidity"))
room_temp = daily_mean(pull("room_temperature"))
exp_pairs = pull("morning_experiment")
print(f"  local_humi days: {len(humi)}")
print(f"  room_humi  days: {len(room_humi)}")
print(f"  room_temp  days: {len(room_temp)}")

treatment = {}
for d, _ in [(cest(t).strftime("%Y-%m-%d"), v) for t, v in exp_pairs if in_window(t)]:
    pass
exp_bucket = defaultdict(list)
for t, v in exp_pairs:
    if in_window(t):
        exp_bucket[cest(t).strftime("%Y-%m-%d")].append(int(v))
for d, vs in exp_bucket.items():
    a = vs.count(1)
    b = vs.count(2)
    treatment[d] = "A" if a > b else ("B" if b > a else None)


rows = []
for d in sorted(humi.keys()):
    if d not in room_humi or d not in room_temp or treatment.get(d) not in ("A", "B"):
        continue
    rows.append({
        "day": d,
        "treatment": treatment[d],
        "treatment_A": 1 if treatment[d] == "A" else 0,
        "local_humi": humi[d],
        "room_humi": room_humi[d],
        "room_temp": room_temp[d],
        "post_clean": 1 if d > CLEAN_DATE else 0,
    })

df = pd.DataFrame(rows)
print(f"\nDays included: {len(df)}")
print(f"  PRE-clean : A={((df.post_clean == 0) & (df.treatment == 'A')).sum()}  "
      f"B={((df.post_clean == 0) & (df.treatment == 'B')).sum()}")
print(f"  POST-clean: A={((df.post_clean == 1) & (df.treatment == 'A')).sum()}  "
      f"B={((df.post_clean == 1) & (df.treatment == 'B')).sum()}")

print("\n--- Daily summary ---")
print(df.to_string(index=False, float_format=lambda x: f"{x:.2f}"))

print("\n--- Naive (no covariates) ---")
m_naive = smf.ols("local_humi ~ treatment_A", data=df).fit()
print(m_naive.summary().tables[1])
print(f"R² = {m_naive.rsquared:.3f}  σ_resid = {m_naive.resid.std():.3f}%")

print("\n--- Covariate-adjusted model ---")
m_full = smf.ols("local_humi ~ treatment_A + room_humi + room_temp + post_clean", data=df).fit()
print(m_full.summary().tables[1])
print(f"R² = {m_full.rsquared:.3f}  σ_resid = {m_full.resid.std():.3f}%")

beta = m_full.params.get("treatment_A", float("nan"))
se = m_full.bse.get("treatment_A", float("nan"))
p = m_full.pvalues.get("treatment_A", float("nan"))
ci = m_full.conf_int().loc["treatment_A"].tolist()
print(f"\nTreatment A effect: {beta:+.3f}%  SE={se:.3f}  p={p:.3f}  95%CI=[{ci[0]:+.3f}, {ci[1]:+.3f}]")

if df.shape[0] > 4:
    sigma = m_full.resid.std()
    for delta in (0.5, 1.0, 2.0):
        from math import ceil
        n_per_arm = ceil(2 * (1.96 + 0.84) ** 2 * sigma ** 2 / delta ** 2)
        print(f"To detect Δ={delta:.1f}% at α=0.05, power 0.80: need ~{n_per_arm} days per arm")
