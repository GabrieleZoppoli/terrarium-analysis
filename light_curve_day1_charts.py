#!/usr/bin/env python3
"""Day-1 follow-up charts for the Light Curve C blog post.

Generates two figures into website/content/blog/light-curve-c/:
  - day1-overview.png        — today's cabinet T, RH, slider trajectory
  - mist-delta-distribution.png  — per-event ΔRH distribution by stratum (21-day study)

Run on the Pi after at least a few hours of post-curve data.
"""
import json
import math
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from collections import defaultdict
import bisect

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT_DIR = "/home/pi/terrarium-paper/website/content/blog/light-curve-c"
os.makedirs(OUT_DIR, exist_ok=True)

COLOR_BLUE   = "#3b76b3"
COLOR_RED    = "#c0504d"
COLOR_GREEN  = "#4f9d4f"
COLOR_GREY   = "#777777"
COLOR_ORANGE = "#dc8a3a"
COLOR_PURPLE = "#8064a2"

plt.rcParams.update({
    "figure.dpi": 110, "savefig.dpi": 130,
    "font.family": "DejaVu Sans", "font.size": 10,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.alpha": 0.25, "grid.linewidth": 0.5,
})

CEST = timezone(timedelta(hours=2))


def q(qs):
    url = "http://localhost:8086/query?db=highland&q=" + urllib.parse.quote(qs)
    return json.load(urllib.request.urlopen(url, timeout=30))


def pull(meas, since_iso, until_iso=None):
    until_clause = f" AND time < '{until_iso}'" if until_iso else ""
    r = q(f"SELECT time, value FROM {meas} WHERE time > '{since_iso}'{until_clause} ORDER BY time")
    s = r["results"][0].get("series", [])
    if not s:
        return []
    out = []
    for ts, v in s[0]["values"]:
        if v is None: continue
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        out.append((dt, float(v)))
    return out


# ─── Chart A: Today's overview ─────────────────────────────────────────────
print("Generating today's overview chart...")
today_local = datetime.now(CEST).date()
day_start_utc = datetime(today_local.year, today_local.month, today_local.day, 0, 0,
                         tzinfo=CEST).astimezone(timezone.utc)
since_iso = day_start_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

local_t = pull("local_temperature", since_iso)
target_t = pull("target_temperature_computed", since_iso)
local_h = pull("local_humidity", since_iso)
target_h = pull("target_humidity_computed", since_iso)
mist_evts = pull("mist_event", since_iso)

# Slider — not in InfluxDB, recompute analytically with today's photoperiod
sunrise_min = 429   # from today's Photoperiod log
sunset_min = 1161
floor, peak, ramp = 35, 70, 30
solar_noon = (sunrise_min + sunset_min) / 2
day_length = sunset_min - sunrise_min


def slider_at_min(tmin):
    if tmin < sunrise_min - ramp or tmin > sunset_min + ramp:
        return 0
    if tmin < sunrise_min:
        return floor * max(0, (tmin - (sunrise_min - ramp)) / ramp)
    if tmin > sunset_min:
        return floor * max(0, 1 - (tmin - sunset_min) / ramp)
    ph = math.pi * (tmin - solar_noon) / day_length
    return max(floor, floor + (peak - floor) * math.cos(ph))


# Build slider series for today (CEST hours 0..24)
slider_t = np.linspace(0, 24, 481)  # every 3 minutes
slider_v = np.array([slider_at_min(h * 60) for h in slider_t])


def to_cest_hours(pairs):
    """Convert (utc_dt, val) → (cest_hour_float, val) for today only."""
    xs, ys = [], []
    for dt, v in pairs:
        cest = dt.astimezone(CEST)
        if cest.date() != today_local: continue
        xs.append(cest.hour + cest.minute / 60.0 + cest.second / 3600.0)
        ys.append(v)
    return np.array(xs), np.array(ys)


fig, axes = plt.subplots(3, 1, figsize=(9, 8.5), sharex=True,
                         gridspec_kw={"height_ratios": [2.4, 2.4, 1.6]})

# Top: temperature
ax = axes[0]
xt, vt = to_cest_hours(local_t)
xtt, vtt = to_cest_hours(target_t)
ax.plot(xt, vt, color=COLOR_BLUE, lw=1.6, label="cabinet T")
ax.plot(xtt, vtt, color=COLOR_RED, lw=1.6, alpha=0.85, label="target T (Colombian curve, clamped)")
ax.set_ylabel("Temperature (°C)")
ax.set_title(f"Day 1 of Curve C — {today_local.isoformat()} (Genoa, CEST)")
ax.legend(loc="upper left", framealpha=0.9, fontsize=9)
ax.set_ylim(min(vt.min(), vtt.min()) - 1, max(vt.max(), vtt.max()) + 1)

# Middle: humidity
ax = axes[1]
xh, vh = to_cest_hours(local_h)
xht, vht = to_cest_hours(target_h)
ax.plot(xh, vh, color=COLOR_BLUE, lw=1.6, label="cabinet RH")
ax.plot(xht, vht, color=COLOR_RED, lw=1.6, alpha=0.85, label="target RH (clamped 75–95 %)")
ax.axhline(75, ls=":", lw=0.7, color=COLOR_GREY, alpha=0.5)
ax.axhline(95, ls=":", lw=0.7, color=COLOR_GREY, alpha=0.5)
# Mist event marks
for dt, _ in mist_evts:
    cest = dt.astimezone(CEST)
    if cest.date() != today_local: continue
    h = cest.hour + cest.minute / 60.0 + cest.second / 3600.0
    ax.axvline(h, color=COLOR_GREEN, alpha=0.35, lw=0.8)
ax.set_ylabel("Relative humidity (%)")
ax.legend(loc="lower right", framealpha=0.9, fontsize=9)

# Bottom: slider
ax = axes[2]
ax.fill_between(slider_t, slider_v, alpha=0.25, color=COLOR_ORANGE)
ax.plot(slider_t, slider_v, color=COLOR_ORANGE, lw=2.0, label="LED slider (curve C)")
# Mark "now" line
now_cest = datetime.now(CEST)
now_h = now_cest.hour + now_cest.minute / 60.0
ax.axvline(now_h, ls="--", lw=0.8, color=COLOR_GREY, alpha=0.6)
ax.text(now_h + 0.15, 65, f"now\n{now_cest.strftime('%H:%M')}", fontsize=8, color=COLOR_GREY)
ax.set_ylabel("Slider (0–100)")
ax.set_xlabel("Hour of day (CEST)")
ax.legend(loc="upper left", framealpha=0.9, fontsize=9)
ax.set_ylim(-2, 78)

axes[-1].set_xticks(range(0, 25, 3))
axes[-1].set_xticklabels([f"{h:02d}:00" for h in range(0, 25, 3)])
axes[-1].set_xlim(0, 24)

plt.tight_layout()
plt.savefig(f"{OUT_DIR}/day1-overview.png", bbox_inches="tight")
plt.close()
print(f"  → {OUT_DIR}/day1-overview.png")


# ─── Chart B: Mist Δ distribution by stratum ─────────────────────────────
print("Generating mist Δ distribution chart...")
since_21d = (datetime.now(timezone.utc) - timedelta(days=21)).strftime("%Y-%m-%dT%H:%M:%SZ")

mists21 = pull("mist_event", since_21d)
humi21 = pull("local_humidity", since_21d)
frz21 = pull("freezer_status", since_21d)
lt21 = pull("light_status", since_21d)
pw21 = pull("power_consumption", since_21d)


def humi_window(humi_pairs, t0, t1):
    times = [p[0].timestamp() for p in humi_pairs]
    vals = [p[1] for p in humi_pairs]
    i0 = bisect.bisect_left(times, t0)
    i1 = bisect.bisect_right(times, t1)
    return vals[i0:i1]


def last_at(pairs, t):
    times = [p[0].timestamp() for p in pairs]
    i = bisect.bisect_right(times, t) - 1
    return pairs[i][1] if i >= 0 else None


A, B, C = [], [], []
for dt, _ in mists21:
    t = dt.timestamp()
    pre = humi_window(humi21, t - 60, t)
    post = humi_window(humi21, t + 30, t + 180)
    if not pre or not post: continue
    delta = max(post) - sum(pre) / len(pre)
    frz = last_at(frz21, t)
    lt  = last_at(lt21, t)
    pw  = last_at(pw21, t)
    h = dt.astimezone(CEST).hour
    is_night = (h >= 20) or (h < 5)
    if is_night and frz and frz >= 0.5:
        A.append(delta)
    elif (not is_night) and (frz is None or frz < 0.5) and lt and lt >= 0.5 and pw is not None:
        if 110 <= pw < 145:
            B.append(delta)
        elif 155 <= pw < 195:
            C.append(delta)

print(f"  A night+freezer-on: n={len(A)}")
print(f"  B day slider~40:    n={len(B)}")
print(f"  C day slider~60:    n={len(C)}")

fig, ax = plt.subplots(figsize=(9, 4.5))
bins = np.arange(-1, 6.5, 0.5)
ax.hist(A, bins=bins, alpha=0.55, color=COLOR_BLUE,
        label=f"A) night, freezer-ON, sealed  (n={len(A)}, mean +{np.mean(A):.2f}%)" if A else "A (n=0)")
if B:
    ax.hist(B, bins=bins, alpha=0.55, color=COLOR_ORANGE,
            label=f"B) day, slider≈40, mixing  (n={len(B)}, mean +{np.mean(B):.2f}%)")
if C:
    ax.hist(C, bins=bins, alpha=0.55, color=COLOR_GREEN,
            label=f"C) day, slider≈60, mixing  (n={len(C)}, mean +{np.mean(C):.2f}%)")
# Trigger line — old (1) and new at night (2)
ax.axvline(1, ls="--", lw=1.0, color=COLOR_GREY, alpha=0.7)
ax.text(1.02, ax.get_ylim()[1] * 0.9, "old trigger\nΔ ≥ 1", fontsize=8, color=COLOR_GREY)
ax.axvline(2, ls="--", lw=1.0, color=COLOR_RED, alpha=0.7)
ax.text(2.02, ax.get_ylim()[1] * 0.75, "new night trigger\nΔ ≥ 2", fontsize=8, color=COLOR_RED)
ax.set_xlabel("ΔRH per 20 s mist event (peak[+30…+180 s] − baseline[−60…0 s])")
ax.set_ylabel("Number of events")
ax.set_title("Per-event RH gain by regime — last 21 days")
ax.legend(loc="upper right", framealpha=0.9, fontsize=9)
plt.tight_layout()
plt.savefig(f"{OUT_DIR}/mist-delta-distribution.png", bbox_inches="tight")
plt.close()
print(f"  → {OUT_DIR}/mist-delta-distribution.png")
print("\nAll Day-1 charts written.")
