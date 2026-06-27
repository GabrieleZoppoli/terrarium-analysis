#!/usr/bin/env python3
"""Generate charts for the Light Curve C blog post.

Outputs to website/content/blog/light-curve-c/:
  - curve-comparison.png       — Curves A, B, C side by side
  - temperature-3w.png         — Cabinet temp vs target, hour-of-day mean ± 95% CI
  - humidity-3w.png            — Cabinet humi vs target, hour-of-day mean ± 95% CI
  - pwm-outlet-3w.png          — Outlet fan PWM hour-of-day distribution
  - delta-auc.png              — AUC bar chart for variants

Run from the Pi as user 'pi'.
"""
import json
import math
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT_DIR = "/home/pi/terrarium-paper/website/content/blog/light-curve-c"
os.makedirs(OUT_DIR, exist_ok=True)

# Seaborn-ish palette (no seaborn dep)
COLOR_BLUE = "#3b76b3"
COLOR_RED = "#c0504d"
COLOR_GREEN = "#4f9d4f"
COLOR_GREY = "#777777"
COLOR_ORANGE = "#dc8a3a"
COLOR_PURPLE = "#8064a2"

plt.rcParams.update({
    "figure.dpi": 110,
    "savefig.dpi": 130,
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linewidth": 0.5,
})


def q(qs):
    url = "http://localhost:8086/query?db=highland&q=" + urllib.parse.quote(qs)
    return json.load(urllib.request.urlopen(url, timeout=30))


def pull(meas, since_iso):
    r = q(f"SELECT time, value FROM {meas} WHERE time > '{since_iso}' ORDER BY time")
    s = r["results"][0].get("series", [])
    if not s:
        return []
    out = []
    for ts, v in s[0]["values"]:
        if v is None:
            continue
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        out.append((dt, float(v)))
    return out


# ─── Chart 1: Curve comparison A/B/C ─────────────────────────────────────
print("Generating curve comparison...")

sunrise_h = 7 + 9 / 60
solar_noon = 13 + 15 / 60
sunset_h = 19 + 21 / 60
day_length = sunset_h - sunrise_h

t = np.linspace(5, 22, 500)


def slider_A(t):
    out = np.zeros_like(t)
    for i, h in enumerate(t):
        if h < 6 + 39 / 60:
            out[i] = 0
        elif h < sunrise_h:
            out[i] = 40 * (h - (6 + 39 / 60)) / 0.5
        elif h < 11 + 44 / 60:
            out[i] = 40
        elif h < 14 + 47 / 60:
            out[i] = 60
        elif h < sunset_h:
            out[i] = 40
        elif h < 19 + 51 / 60:
            out[i] = 40 - 40 * (h - sunset_h) / 0.5
        else:
            out[i] = 0
    return out


def slider_C(t, peak=70, floor=35):
    out = np.zeros_like(t)
    mask = (t >= sunrise_h) & (t <= sunset_h)
    phase = math.pi * (t[mask] - solar_noon) / day_length
    raw = floor + (peak - floor) * np.cos(phase)
    out[mask] = np.maximum(floor, raw)
    return out


def slider_B(t, peak=70):
    out = np.zeros_like(t)
    mask = (t >= sunrise_h) & (t <= sunset_h)
    phase = math.pi * (t[mask] - solar_noon) / day_length
    out[mask] = np.maximum(0, peak * np.cos(phase))
    return out


fig, ax = plt.subplots(figsize=(8.5, 4.5))
ax.fill_between(t, slider_A(t), alpha=0.18, color=COLOR_GREY, label="A — current step (40-60-40)")
ax.plot(t, slider_A(t), color=COLOR_GREY, lw=1.8)

ax.plot(t, slider_B(t), color=COLOR_BLUE, lw=1.6, alpha=0.7,
        label="B — pure cosine (0 → 70 → 0)")

ax.fill_between(t, slider_C(t), alpha=0.20, color=COLOR_ORANGE,
                label="C — raised cosine (35 → 70 → 35) — adopted")
ax.plot(t, slider_C(t), color=COLOR_ORANGE, lw=2.5)

ax.axvline(solar_noon, ls="--", lw=0.8, color=COLOR_RED, alpha=0.5)
ax.text(solar_noon + 0.1, 73, "solar noon\n13:15 CEST", fontsize=8, color=COLOR_RED, alpha=0.7)

ax.set_xlim(5.5, 21.5)
ax.set_ylim(-2, 78)
ax.set_xlabel("Hour of day (CEST)")
ax.set_ylabel("Slider value (0–100)")
ax.set_title("Light schedule: current step (A) vs proposed raised cosine (C)")
ax.set_xticks(range(6, 22, 2))
ax.set_xticklabels([f"{h:02d}:00" for h in range(6, 22, 2)])
ax.legend(loc="upper right", framealpha=0.9, fontsize=9)
plt.tight_layout()
plt.savefig(f"{OUT_DIR}/curve-comparison.png", bbox_inches="tight")
plt.close()
print(f"  → {OUT_DIR}/curve-comparison.png")

# ─── Chart 2 & 3: Temp / Humi 3-week hour-of-day ─────────────────────────
print("Pulling 3 weeks of telemetry...")
since = (datetime.utcnow() - timedelta(days=21)).strftime("%Y-%m-%dT%H:%M:%SZ")
local_t = pull("local_temperature", since)
target_t = pull("target_temperature_computed", since)
local_h = pull("local_humidity", since)
target_h = pull("target_humidity_computed", since)
print(f"  local_t: {len(local_t)}  target_t: {len(target_t)}")
print(f"  local_h: {len(local_h)}  target_h: {len(target_h)}")


def hourly_stats(pairs):
    """Return (hours, mean, sem) for hour-of-day in CEST."""
    by_hour = defaultdict(list)
    for dt, v in pairs:
        cest = dt + timedelta(hours=2)
        h = cest.hour + cest.minute / 60.0
        bin_h = int(h)  # bin to nearest hour
        by_hour[bin_h].append(v)
    hours = sorted(by_hour.keys())
    means = np.array([np.mean(by_hour[h]) for h in hours])
    sems = np.array([np.std(by_hour[h], ddof=1) / math.sqrt(len(by_hour[h]))
                     if len(by_hour[h]) > 1 else 0 for h in hours])
    return np.array(hours), means, sems


def plot_with_ci(ax, hours, mean, sem, color, label, **kw):
    ax.fill_between(hours, mean - 1.96 * sem, mean + 1.96 * sem, color=color, alpha=0.18)
    ax.plot(hours, mean, color=color, lw=2.0, label=label, **kw)


# Temperature
fig, ax = plt.subplots(figsize=(8.5, 4.5))
hh, m, s = hourly_stats(local_t)
plot_with_ci(ax, hh, m, s, COLOR_BLUE, "cabinet temperature (mean ± 95 % CI)")
hh, m, s = hourly_stats(target_t)
plot_with_ci(ax, hh, m, s, COLOR_RED, "target (Colombian curve)")
ax.set_xlabel("Hour of day (CEST)")
ax.set_ylabel("Temperature (°C)")
ax.set_title(f"Cabinet vs target temperature — last 3 weeks\n(mean ± 95 % CI by hour-of-day)")
ax.set_xticks(range(0, 24, 3))
ax.set_xticklabels([f"{h:02d}:00" for h in range(0, 24, 3)])
ax.legend(loc="upper right", framealpha=0.9, fontsize=9)
plt.tight_layout()
plt.savefig(f"{OUT_DIR}/temperature-3w.png", bbox_inches="tight")
plt.close()
print(f"  → {OUT_DIR}/temperature-3w.png")

# Humidity
fig, ax = plt.subplots(figsize=(8.5, 4.5))
hh, m, s = hourly_stats(local_h)
plot_with_ci(ax, hh, m, s, COLOR_BLUE, "cabinet humidity (mean ± 95 % CI)")
hh, m, s = hourly_stats(target_h)
plot_with_ci(ax, hh, m, s, COLOR_RED, "target (clamped 75–95 %)")
ax.axhline(75, ls=":", lw=0.8, color=COLOR_GREY, alpha=0.5)
ax.axhline(95, ls=":", lw=0.8, color=COLOR_GREY, alpha=0.5)
ax.text(23.5, 75.5, "75 % floor", fontsize=8, color=COLOR_GREY, ha="right")
ax.text(23.5, 95.5, "95 % cap", fontsize=8, color=COLOR_GREY, ha="right")
ax.set_xlabel("Hour of day (CEST)")
ax.set_ylabel("Relative humidity (%)")
ax.set_title("Cabinet vs target humidity — last 3 weeks\n(mean ± 95 % CI by hour-of-day)")
ax.set_xticks(range(0, 24, 3))
ax.set_xticklabels([f"{h:02d}:00" for h in range(0, 24, 3)])
ax.legend(loc="lower right", framealpha=0.9, fontsize=9)
plt.tight_layout()
plt.savefig(f"{OUT_DIR}/humidity-3w.png", bbox_inches="tight")
plt.close()
print(f"  → {OUT_DIR}/humidity-3w.png")

# ─── Chart 4: PWM outlet by hour-of-day ──────────────────────────────────
print("Generating PWM outlet chart...")
pwm_outlet = pull("fan_pwm_outlet", since)
print(f"  fan_pwm_outlet: {len(pwm_outlet)} entries")

# RBE-logged so sparse — interpolate forward to estimate 1-min state
pwm_state = []
prev_t, prev_v = None, 0
for dt, v in pwm_outlet:
    if prev_t is not None:
        # Fill from prev_t to dt with prev_v at 1-min resolution
        cur = prev_t
        while cur < dt:
            pwm_state.append((cur, prev_v))
            cur = cur + timedelta(minutes=1)
    prev_t, prev_v = dt, v

if pwm_state:
    hh, m, s = hourly_stats(pwm_state)
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    plot_with_ci(ax, hh, m, s, COLOR_GREEN, "outlet fan PWM (mean ± 95 % CI)")
    ax.set_xlabel("Hour of day (CEST)")
    ax.set_ylabel("PWM (0–255)")
    ax.set_title("Outlet fan PWM (P45) — last 3 weeks\n(mean ± 95 % CI by hour-of-day)")
    ax.set_xticks(range(0, 24, 3))
    ax.set_xticklabels([f"{h:02d}:00" for h in range(0, 24, 3)])
    ax.legend(loc="upper right", framealpha=0.9, fontsize=9)
    ax.set_ylim(-5, 260)
    plt.tight_layout()
    plt.savefig(f"{OUT_DIR}/pwm-outlet-3w.png", bbox_inches="tight")
    plt.close()
    print(f"  → {OUT_DIR}/pwm-outlet-3w.png")

# ─── Chart 5: AUC delta ──────────────────────────────────────────────────
print("Generating AUC bar chart...")


def auc(slider_fn):
    t_fine = np.linspace(0, 24, 1000)
    return float(np.trapezoid(slider_fn(t_fine), t_fine))


variants = [
    ("A current\n(40-60-40)", auc(slider_A), COLOR_GREY),
    ("B pure cosine\n(0→70→0)", auc(slider_B), COLOR_BLUE),
    ("C₆₀ floor 35\npeak 60", auc(lambda t: slider_C(t, peak=60, floor=35)), COLOR_GREEN),
    ("C₆₅ floor 35\npeak 65", auc(lambda t: slider_C(t, peak=65, floor=35)), COLOR_PURPLE),
    ("C₇₀ floor 35\npeak 70 (chosen)", auc(lambda t: slider_C(t, peak=70, floor=35)), COLOR_ORANGE),
]
labels = [v[0] for v in variants]
values = [v[1] for v in variants]
colors = [v[2] for v in variants]
baseline = values[0]
delta_pct = [(v - baseline) / baseline * 100 for v in values]

fig, ax = plt.subplots(figsize=(8.5, 4.5))
bars = ax.bar(labels, values, color=colors, edgecolor="white", linewidth=0.5)
for i, (bar, v, d) in enumerate(zip(bars, values, delta_pct)):
    ax.text(bar.get_x() + bar.get_width() / 2, v + 8,
            f"{v:.0f} sl·h\n{d:+.1f} %",
            ha="center", fontsize=9,
            fontweight="bold" if i == 4 else "normal",
            color="black" if i == 4 else "#444")
ax.set_ylabel("Slider·hours per day (proxy for daily PAR)")
ax.set_title("Daily light dose (AUC) — A vs B vs C variants")
ax.set_ylim(0, max(values) * 1.18)
plt.tight_layout()
plt.savefig(f"{OUT_DIR}/delta-auc.png", bbox_inches="tight")
plt.close()
print(f"  → {OUT_DIR}/delta-auc.png")

print("\nAll charts written.")
print(f"AUC table:")
for label, v, _ in variants:
    print(f"  {label[:30]:<30}  {v:6.1f} sl·h/day  ({(v - baseline)/baseline*100:+.1f}%)")
