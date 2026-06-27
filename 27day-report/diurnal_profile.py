#!/usr/bin/env python3
"""
Diurnal Microclimate Profile Analysis
======================================
Analyses 27 days of terrarium InfluxDB data to produce average 24-hour
profiles (288 bins at 5-min resolution) for temperature, humidity, VPD,
and tracking error. Includes weekday vs weekend comparison for temperature.

Output:
  ~/terrarium-analysis/diurnal_profile.png
"""

import json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from datetime import datetime, timezone, timedelta

CET = timezone(timedelta(hours=1))
BINS = 288
BIN_MINUTES = 5

DATA_FILES = {
    "temp":        "/tmp/diurnal_temp.json",
    "humi":        "/tmp/diurnal_humi.json",
    "target_temp": "/tmp/diurnal_target_temp.json",
    "target_humi": "/tmp/diurnal_target_humi.json",
    "room_temp":   "/tmp/diurnal_room_temp.json",
    "room_humi":   "/tmp/diurnal_room_humi.json",
    "vpd":         "/tmp/diurnal_vpd.json",
}


def load_series(path):
    with open(path) as f:
        d = json.load(f)
    series = d["results"][0].get("series", [])
    if not series:
        return []
    out = []
    for ts_str, val in series[0]["values"]:
        if val is None:
            continue
        ts_str_clean = ts_str.replace("Z", "+00:00")
        dt_utc = datetime.fromisoformat(ts_str_clean)
        dt_cet = dt_utc.astimezone(CET)
        out.append((dt_cet, float(val)))
    return out


def bin_index(dt_cet):
    return (dt_cet.hour * 60 + dt_cet.minute) // BIN_MINUTES


OUTLIER_DAYS = {"2026-02-26", "2026-02-27", "2026-02-28", "2026-03-04"}

def build_profile(series):
    buckets = [[] for _ in range(BINS)]
    for dt, val in series:
        if dt.strftime("%Y-%m-%d") in OUTLIER_DAYS:
            continue
        buckets[bin_index(dt)].append(val)
    means = np.full(BINS, np.nan)
    stds = np.full(BINS, np.nan)
    for i in range(BINS):
        if buckets[i]:
            means[i] = np.mean(buckets[i])
            stds[i] = np.std(buckets[i])
    return means, stds


def build_profile_weekday_weekend(series):
    wd_buckets = [[] for _ in range(BINS)]
    we_buckets = [[] for _ in range(BINS)]
    for dt, val in series:
        idx = bin_index(dt)
        if dt.weekday() < 5:
            wd_buckets[idx].append(val)
        else:
            we_buckets[idx].append(val)
    def _stats(buckets):
        m = np.full(BINS, np.nan)
        s = np.full(BINS, np.nan)
        for i in range(BINS):
            if buckets[i]:
                m[i] = np.mean(buckets[i])
                s[i] = np.std(buckets[i])
        return m, s
    return _stats(wd_buckets), _stats(we_buckets)


print("Loading data...")
data = {k: load_series(v) for k, v in DATA_FILES.items()}
for k, v in data.items():
    print(f"  {k:15s}: {len(v):6d} points")

print("\nBuilding 24h profiles (288 bins, CET)...")
profiles = {}
for k in data:
    profiles[k] = build_profile(data[k])

x_hours = np.arange(BINS) * BIN_MINUTES / 60.0

temp_err_mean = profiles["temp"][0] - profiles["target_temp"][0]
temp_err_std = np.sqrt(profiles["temp"][1]**2 + profiles["target_temp"][1]**2)
humi_err_mean = profiles["humi"][0] - profiles["target_humi"][0]
humi_err_std = np.sqrt(profiles["humi"][1]**2 + profiles["target_humi"][1]**2)

print("Generating plots...")
plt.style.use("dark_background")
fig, axes = plt.subplots(4, 1, figsize=(14, 16), sharex=True)
fig.suptitle("Diurnal Microclimate Profile  (27-day mean, CET)", fontsize=16,
             fontweight="bold", y=0.98)

# Panel 1: Temperature
ax = axes[0]
m, s = profiles["temp"]
ax.fill_between(x_hours, m - s, m + s, alpha=0.25, color="dodgerblue")
ax.plot(x_hours, m, color="dodgerblue", linewidth=1.8, label="Actual")
ax.plot(x_hours, profiles["target_temp"][0], color="red", linewidth=1.4,
        linestyle="--", label="Target")
ax.plot(x_hours, profiles["room_temp"][0], color="limegreen", linewidth=1.2,
        label="Room")
ax.set_ylabel("Temperature (\u00b0C)", fontsize=12)
ax.legend(loc="upper left", fontsize=10)
ax.set_title("Temperature", fontsize=13)
ax.grid(alpha=0.25)

# Panel 2: Humidity
ax = axes[1]
m, s = profiles["humi"]
ax.fill_between(x_hours, m - s, m + s, alpha=0.25, color="dodgerblue")
ax.plot(x_hours, m, color="dodgerblue", linewidth=1.8, label="Actual")
ax.plot(x_hours, profiles["target_humi"][0], color="red", linewidth=1.4,
        linestyle="--", label="Target")
ax.plot(x_hours, profiles["room_humi"][0], color="limegreen", linewidth=1.2,
        label="Room")
ax.set_ylabel("Humidity (%RH)", fontsize=12)
ax.legend(loc="lower left", fontsize=10)
ax.set_title("Humidity", fontsize=13)
ax.grid(alpha=0.25)

# Panel 3: VPD
ax = axes[2]
m, s = profiles["vpd"]
ax.fill_between(x_hours, 0.4, 0.8, alpha=0.15, color="limegreen",
                label="Optimal (0.4-0.8 kPa)")
ax.fill_between(x_hours, m - s, m + s, alpha=0.25, color="mediumpurple")
ax.plot(x_hours, m, color="mediumpurple", linewidth=1.8, label="VPD")
ax.set_ylabel("VPD (kPa)", fontsize=12)
ax.legend(loc="upper left", fontsize=10)
ax.set_title("Vapour Pressure Deficit", fontsize=13)
ax.grid(alpha=0.25)

# Panel 4: Tracking Error
ax = axes[3]
ax.axhline(0, color="white", linewidth=0.6, alpha=0.4)
ax.fill_between(x_hours, temp_err_mean - temp_err_std,
                temp_err_mean + temp_err_std, alpha=0.18, color="red")
ax.plot(x_hours, temp_err_mean, color="red", linewidth=1.5,
        label="Temp error (\u00b0C)")
ax.fill_between(x_hours, humi_err_mean - humi_err_std,
                humi_err_mean + humi_err_std, alpha=0.18, color="dodgerblue")
ax.plot(x_hours, humi_err_mean, color="dodgerblue", linewidth=1.5,
        label="Humidity error (%RH)")
ax.set_ylabel("Tracking Error", fontsize=12)
ax.set_xlabel("Hour of Day (CET)", fontsize=12)
ax.legend(loc="upper left", fontsize=10)
ax.set_title("Tracking Error  (actual \u2212 target)", fontsize=13)
ax.grid(alpha=0.25)

for ax in axes:
    ax.set_xlim(0, 24)
    ax.xaxis.set_major_locator(mticker.MultipleLocator(2))
    ax.xaxis.set_minor_locator(mticker.MultipleLocator(1))

plt.tight_layout(rect=[0, 0, 1, 0.96])
import os as _os
outpath = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "diurnal_profile.pdf")
plt.savefig(outpath, bbox_inches="tight")
print(f"\nPlot saved to {outpath}")

# Statistics
print("\n" + "=" * 70)
print("DIURNAL MICROCLIMATE STATISTICS  (27-day window, CET)")
print("=" * 70)

all_temp = np.array([v for _, v in data["temp"]])
all_humi = np.array([v for _, v in data["humi"]])
all_vpd  = np.array([v for _, v in data["vpd"]])

print(f"\n--- Temperature ---")
print(f"  Mean:  {np.mean(all_temp):.2f} \u00b0C")
print(f"  Min:   {np.min(all_temp):.2f} \u00b0C")
print(f"  Max:   {np.max(all_temp):.2f} \u00b0C")
print(f"  Std:   {np.std(all_temp):.2f} \u00b0C")

print(f"\n--- Humidity ---")
print(f"  Mean:  {np.mean(all_humi):.1f} %RH")
print(f"  Min:   {np.min(all_humi):.1f} %RH")
print(f"  Max:   {np.max(all_humi):.1f} %RH")
print(f"  Std:   {np.std(all_humi):.1f} %RH")

temp_dict = {dt.replace(second=0, microsecond=0): val for dt, val in data["temp"]}
tgt_temp_dict = {dt.replace(second=0, microsecond=0): val for dt, val in data["target_temp"]}
humi_dict = {dt.replace(second=0, microsecond=0): val for dt, val in data["humi"]}
tgt_humi_dict = {dt.replace(second=0, microsecond=0): val for dt, val in data["target_humi"]}

common_temp_keys = set(temp_dict) & set(tgt_temp_dict)
common_humi_keys = set(humi_dict) & set(tgt_humi_dict)

temp_abs_err = np.array([abs(temp_dict[k] - tgt_temp_dict[k]) for k in common_temp_keys])
humi_abs_err = np.array([abs(humi_dict[k] - tgt_humi_dict[k]) for k in common_humi_keys])

print(f"\n--- Tracking Error ---")
print(f"  Mean absolute temp error:  {np.mean(temp_abs_err):.3f} \u00b0C")
print(f"  Mean absolute humi error:  {np.mean(humi_abs_err):.2f} %RH")

vpd_in_range = np.sum((all_vpd >= 0.4) & (all_vpd <= 0.8)) / len(all_vpd) * 100
print(f"\n--- VPD ---")
print(f"  Mean:  {np.mean(all_vpd):.3f} kPa")
print(f"  % time in optimal (0.4-0.8 kPa): {vpd_in_range:.1f}%")

temp_mean = profiles["temp"][0]
coolest_bin = np.nanargmin(temp_mean)
warmest_bin = np.nanargmax(temp_mean)
print(f"\n--- Diurnal Extremes ---")
cb_h, cb_m = coolest_bin * 5 // 60, coolest_bin * 5 % 60
wb_h, wb_m = warmest_bin * 5 // 60, warmest_bin * 5 % 60
print(f"  Coolest period:  {cb_h:02d}:{cb_m:02d} CET  ({temp_mean[coolest_bin]:.2f} \u00b0C mean)")
print(f"  Warmest period:  {wb_h:02d}:{wb_m:02d} CET  ({temp_mean[warmest_bin]:.2f} \u00b0C mean)")

temp_err_abs_bins = np.abs(temp_err_mean)
humi_err_abs_bins = np.abs(humi_err_mean)
combined_err = temp_err_abs_bins + humi_err_abs_bins / 10.0

tightest_bin = np.nanargmin(combined_err)
worst_bin = np.nanargmax(combined_err)

th, tm = tightest_bin * 5 // 60, tightest_bin * 5 % 60
wh, wm = worst_bin * 5 // 60, worst_bin * 5 % 60
print(f"  Tightest tracking: {th:02d}:{tm:02d} CET  (|dT|={temp_err_abs_bins[tightest_bin]:.3f}\u00b0C, |dH|={humi_err_abs_bins[tightest_bin]:.2f}%)")
print(f"  Worst tracking:    {wh:02d}:{wm:02d} CET  (|dT|={temp_err_abs_bins[worst_bin]:.3f}\u00b0C, |dH|={humi_err_abs_bins[worst_bin]:.2f}%)")

# Weekday vs Weekend
print("\n" + "=" * 70)
print("WEEKDAY vs WEEKEND TEMPERATURE COMPARISON")
print("=" * 70)
print("(Fan MAX_SPEED caps differ: WD 06:30-08:00->180, WE 07:00-10:00->180)")

(wd_mean_arr, wd_std_arr), (we_mean_arr, we_std_arr) = build_profile_weekday_weekend(data["temp"])

wd_days = len(set(dt.date() for dt, _ in data["temp"] if dt.weekday() < 5))
we_days = len(set(dt.date() for dt, _ in data["temp"] if dt.weekday() >= 5))
print(f"\n  Weekdays: {wd_days} days,  Weekends: {we_days} days")

wd_all = np.array([v for dt, v in data["temp"] if dt.weekday() < 5])
we_all = np.array([v for dt, v in data["temp"] if dt.weekday() >= 5])
delta_overall = np.mean(we_all) - np.mean(wd_all)
print(f"\n  Overall mean -- Weekday: {np.mean(wd_all):.2f}\u00b0C,  Weekend: {np.mean(we_all):.2f}\u00b0C  (delta = {delta_overall:+.3f}\u00b0C)")

windows = [
    ("06:00-08:00", 72, 96),
    ("07:00-10:00", 84, 120),
    ("08:00-10:00", 96, 120),
    ("10:00-17:00", 120, 204),
    ("00:00-04:00", 0, 48),
]

header = f"  {'Window':15s} {'Weekday':>10s} {'Weekend':>10s} {'Delta':>10s}"
print(f"\n{header}")
print(f"  {'-'*15} {'-'*10} {'-'*10} {'-'*10}")
for label, start, end in windows:
    wd_win = np.nanmean(wd_mean_arr[start:end])
    we_win = np.nanmean(we_mean_arr[start:end])
    delta = we_win - wd_win
    print(f"  {label:15s} {wd_win:10.2f} {we_win:10.2f} {delta:+10.3f}")

print(f"\n  Key difference window (06:30-10:00), every 30 min:")
for b in range(78, 120):
    h = b * 5 // 60
    mn = b * 5 % 60
    wd_v = wd_mean_arr[b]
    we_v = we_mean_arr[b]
    if not (np.isnan(wd_v) or np.isnan(we_v)):
        delta = we_v - wd_v
        marker = " ***" if abs(delta) > 0.3 else ""
        if b % 6 == 0:
            print(f"    {h:02d}:{mn:02d}  WD={wd_v:.2f}  WE={we_v:.2f}  delta={delta:+.3f}{marker}")

print("\n" + "=" * 70)
print("Analysis complete.")
print("=" * 70)
