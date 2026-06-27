#!/usr/bin/env python3
"""Profile 4 PWM series + companions from InfluxDB 'highland', 2026-05-21..2026-06-11 local.
Read-only: HTTP queries only."""
import math
from datetime import datetime, timedelta, timezone

import requests

URL = "http://localhost:8086/query"
DB = "highland"

# Window: local (UTC+2) 2026-05-21 00:00 -> 2026-06-11 00:00
START = datetime(2026, 5, 20, 22, 0, 0, tzinfo=timezone.utc)
END = datetime(2026, 6, 10, 22, 0, 0, tzinfo=timezone.utc)
LOCAL_OFF = timedelta(hours=2)
STEP = timedelta(minutes=5)


def q(query):
    r = requests.get(URL, params={"db": DB, "q": query, "epoch": "s"}, timeout=120)
    r.raise_for_status()
    return r.json()


def series_values(res):
    try:
        return res["results"][0]["series"][0]["values"]
    except (KeyError, IndexError):
        return []


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def grid():
    out = []
    t = START
    while t < END:
        out.append(t)
        t += STEP
    return out


GRID = grid()
N = len(GRID)
IDX = {int(t.timestamp()): i for i, t in enumerate(GRID)}


def fetch_5m(measurement, agg, fill, seed=None, chunk_days=7):
    """Fetch GROUP BY time(5m) series chunked; forward-fill across chunks in python."""
    vals = [None] * N
    t0 = START
    while t0 < END:
        t1 = min(t0 + timedelta(days=chunk_days), END)
        query = (f"SELECT {agg}(value) FROM {measurement} WHERE time >= '{iso(t0)}' "
                 f"AND time < '{iso(t1)}' GROUP BY time(5m) fill({fill})")
        for ts, v in series_values(q(query)):
            i = IDX.get(int(ts))
            if i is not None:
                vals[i] = v
        t0 = t1
    # python-side forward fill (covers chunk-leading nulls and gaps)
    if fill == "previous":
        cur = seed
        for i in range(N):
            if vals[i] is None:
                vals[i] = cur
            else:
                cur = vals[i]
    return vals


def seed_last(measurement):
    res = q(f"SELECT last(value) FROM {measurement} WHERE time >= '{iso(START - timedelta(days=45))}' "
            f"AND time < '{iso(START)}'")
    v = series_values(res)
    return v[0][1] if v else None


PINS = ["fan_pwm_outlet", "fan_pwm_impeller", "fan_pwm_circulation", "fan_pwm_freezer"]
pwm = {}
for m in PINS:
    s = seed_last(m)
    pwm[m] = fetch_5m(m, "last", "previous", seed=s)
    print(f"# {m}: seed={s}, non-null={sum(v is not None for v in pwm[m])}/{N}")

wbt_act = fetch_5m("wbt_shutdown_active", "last", "previous", seed=seed_last("wbt_shutdown_active"))
frz_st = fetch_5m("freezer_status", "last", "previous", seed=seed_last("freezer_status"))
loc_t = fetch_5m("local_temperature", "mean", "none")
room_t = fetch_5m("room_temperature", "mean", "none")
room_h = fetch_5m("room_humidity", "mean", "none")
loc_h = fetch_5m("local_humidity", "mean", "none")

mist_rows = series_values(q(f"SELECT value FROM mist_event WHERE time >= '{iso(START)}' AND time < '{iso(END)}'"))
mist_ts = [int(r[0]) for r in mist_rows]
print(f"# mist events: {len(mist_ts)}")

local_times = [t + LOCAL_OFF for t in GRID]
hours = [lt.hour for lt in local_times]


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else float("nan")


def pct(xs, p):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * p
    f, c = math.floor(k), math.ceil(k)
    return xs[f] if f == c else xs[f] + (xs[c] - xs[f]) * (k - f)


# ---------- 1. mean PWM by local hour ----------
print("\n## T1 mean PWM by local hour")
print("hour," + ",".join(PINS))
for h in range(24):
    sel = [i for i in range(N) if hours[i] == h]
    print(f"{h:02d}," + ",".join(f"{mean([pwm[m][i] for i in sel]):.1f}" for m in PINS))

# ---------- 2. daytime 04-20 stats ----------
day_idx = [i for i in range(N) if 4 <= hours[i] < 20]
out_v = [pwm["fan_pwm_outlet"][i] for i in day_idx]
imp_v = [pwm["fan_pwm_impeller"][i] for i in day_idx]
out_ok = [v for v in out_v if v is not None]
n = len(out_ok)
print("\n## T2 daytime 04:00-20:00")
print(f"outlet n={n}")
print(f"frac_outlet_eq110={sum(1 for v in out_ok if v == 110)/n:.4f}")
print(f"frac_outlet_gt110={sum(1 for v in out_ok if v > 110)/n:.4f}")
print(f"frac_outlet_eq0={sum(1 for v in out_ok if v == 0)/n:.4f}")
print(f"impeller p25={pct(imp_v,0.25):.1f} median={pct(imp_v,0.5):.1f} p75={pct(imp_v,0.75):.1f}")
imp_at110 = [imp_v[j] for j, v in enumerate(out_v) if v == 110]
print(f"impeller median when outlet==110: {pct(imp_at110,0.5):.1f} (n={len(imp_at110)})")

# ---------- 3. conformance ----------
print("\n## T3 conformance")
a = sum(1 for i in range(N)
        if wbt_act[i] == 1 and ((pwm["fan_pwm_outlet"][i] or 0) > 0 or (pwm["fan_pwm_impeller"][i] or 0) > 0))
wbt_n = sum(1 for i in range(N) if wbt_act[i] == 1)
print(f"(a) outlet>0 or impeller>0 while wbt_shutdown_active=1: {a} of {wbt_n} active samples")


def near_mist(i):
    ts = int(GRID[i].timestamp())
    return any(e - 300 <= ts <= e + 300 for e in mist_ts)


b = 0
b_checked = 0
for i in range(N):
    c, f, st = pwm["fan_pwm_circulation"][i], pwm["fan_pwm_freezer"][i], frz_st[i]
    if c is None or f is None or st is None:
        continue
    if near_mist(i):
        continue
    b_checked += 1
    exp = 255 if st == 1 else 140
    if c != exp or f != exp:
        b += 1
print(f"(b) circ/freezer pin off-spec (255 when freezer ON, 140 when OFF, mist-dips excluded): {b} of {b_checked}")

night_idx = [i for i in range(N) if 0 <= hours[i] < 4]
print("(c) mean PWM local 00:00-04:00: " +
      ", ".join(f"{m.split('_')[-1]}={mean([pwm[m][i] for i in night_idx]):.1f}" for m in PINS))

# ---------- 4. local_temperature - room WBT (Stull 2011) ----------
def stull(T, RH):
    return (T * math.atan(0.151977 * math.sqrt(RH + 8.313659))
            + math.atan(T + RH) - math.atan(RH - 1.676331)
            + 0.00391838 * RH ** 1.5 * math.atan(0.023101 * RH) - 4.686035)


delta = [None] * N
for i in range(N):
    if room_t[i] is not None and room_h[i] is not None and loc_t[i] is not None:
        delta[i] = loc_t[i] - stull(room_t[i], room_h[i])

FIRST7_END = START + timedelta(days=7)
LAST7_START = END - timedelta(days=7)
hour_order = list(range(18, 24)) + list(range(0, 9))
print("\n## T4 hourly mean (local_temperature - room_WBT), local 18:00->08:00")
print("hour,full,first7,last7")
for h in hour_order:
    row = []
    for lo, hi in [(START, END), (START, FIRST7_END), (LAST7_START, END)]:
        sel = [delta[i] for i in range(N) if hours[i] == h and lo <= GRID[i] < hi and delta[i] is not None]
        row.append(mean(sel))
    print(f"{h:02d}," + ",".join(f"{v:+.2f}" for v in row))

# ---------- 5. 15-min bins 03:30-08:00, last 14 days ----------
L14 = END - timedelta(days=14)
print("\n## T5 15-min bins local 03:30-08:00, last 14 days")
print("bin,local_humidity,local_temperature,outlet,impeller")
t = timedelta(hours=3, minutes=30)
while t < timedelta(hours=8):
    sel = [i for i in range(N) if GRID[i] >= L14
           and t <= (local_times[i] - local_times[i].replace(hour=0, minute=0, second=0)) < t + timedelta(minutes=15)]
    hh, mm = divmod(int(t.total_seconds()) // 60, 60)
    print(f"{hh:02d}:{mm:02d},{mean([loc_h[i] for i in sel]):.1f},{mean([loc_t[i] for i in sel]):.2f},"
          f"{mean([pwm['fan_pwm_outlet'][i] for i in sel]):.1f},{mean([pwm['fan_pwm_impeller'][i] for i in sel]):.1f}")
    t += timedelta(minutes=15)

# ---------- 6. 30-min bins 00:00-04:00, last 14 days ----------
print("\n## T6 30-min bins local 00:00-04:00, last 14 days")
print("bin,local_humidity,local_temperature,flag")
t = timedelta(0)
while t < timedelta(hours=4):
    sel = [i for i in range(N) if GRID[i] >= L14
           and t <= (local_times[i] - local_times[i].replace(hour=0, minute=0, second=0)) < t + timedelta(minutes=30)]
    rh = mean([loc_h[i] for i in sel])
    tt = mean([loc_t[i] for i in sel])
    hh, mm = divmod(int(t.total_seconds()) // 60, 60)
    print(f"{hh:02d}:{mm:02d},{rh:.1f},{tt:.2f},{'RH>=99' if rh >= 99 else ''}")
    t += timedelta(minutes=30)
