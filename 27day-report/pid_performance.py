#!/usr/bin/env python3
"""PID Three-Regime Performance Analysis — 27 days (Feb 22 – Mar 21 2026).
Excludes outlier days (forced cooling tests Feb 26-28, WiFi outage Mar 04).
Convention: difference_humidity = target - actual (negative = too humid)."""

import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from common import query, exclude_outliers, START, END
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

print("Fetching data...")
df_humi_err = query(f'SELECT mean("value") FROM "difference_humidity" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)')
df_temp_err = query(f'SELECT mean("value") FROM "difference_temperature" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)')
df_fan = query(f'SELECT mean("value") FROM "fan_speed" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)')
df_pid_mode = query(f'SELECT last("value") FROM "pid_control_mode" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(previous)')
df_freezer = query(f'SELECT last("value") FROM "freezer_status" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(previous)')
df_temp = query(f'SELECT mean("value") FROM "local_temperature" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)')

# Align
common = df_humi_err.index
for d in [df_temp_err, df_fan, df_freezer, df_temp]:
    common = common.intersection(d.index)

df = pd.DataFrame(index=common)
df["humi_err_raw"] = df_humi_err.loc[common, "mean"].astype(float)  # target - actual
df["temp_err_raw"] = df_temp_err.loc[common, "mean"].astype(float)  # target - actual
df["fan"] = df_fan.loc[common, "mean"].astype(float)
df["freezer"] = df_freezer.loc[common, "last"].astype(float)
df["temp"] = df_temp.loc[common, "mean"].astype(float)
if len(df_pid_mode) > 0:
    pm = common.intersection(df_pid_mode.index)
    df.loc[pm, "pid_mode"] = df_pid_mode.loc[pm, "last"].astype(float)
df["pid_mode"] = df.get("pid_mode", 0).fillna(0)
df.dropna(subset=["humi_err_raw", "temp_err_raw", "fan"], inplace=True)

df.index = df.index.tz_convert("Europe/Rome")
df = exclude_outliers(df)

# Derived columns (sign-corrected for readability)
df["humi_excess"] = -df["humi_err_raw"]  # positive = actual above target (too humid)
df["temp_deficit"] = df["temp_err_raw"]   # positive = actual below target (too cold)
df["hour"] = df.index.hour
df["date"] = df.index.date

print(f"Analysis rows (after outlier exclusion): {len(df)}")

# --- PID mode ---
pct_humidity = (df["pid_mode"] == 0).mean() * 100
print(f"\nPID Mode: Humidity={pct_humidity:.1f}% (T_max={df['temp'].max():.1f}°C, threshold=24°C)")

# --- Error distributions ---
print(f"\nHumidity excess (actual - target):")
print(f"  Mean: +{df['humi_excess'].mean():.2f}% (too humid)")
print(f"  Median: +{df['humi_excess'].median():.2f}%")
print(f"  Std: {df['humi_excess'].std():.2f}%")
print(f"  Too humid: {(df['humi_excess'] > 0).mean()*100:.1f}% of time")

print(f"\nTemperature deficit (target - actual):")
print(f"  Mean: {df['temp_deficit'].mean():.2f}°C below target")
print(f"  Std: {df['temp_deficit'].std():.2f}°C")

# --- Fan response ---
corr = df["humi_excess"].corr(df["fan"])
print(f"\nFan vs humidity excess correlation: r={corr:.3f}")
print(f"  (Higher excess humidity -> higher fan speed = correct PID response)")

# --- Hourly profiles ---
hourly = df.groupby("hour").agg(
    humi_excess=("humi_excess", "mean"),
    temp_deficit=("temp_deficit", "mean"),
    fan=("fan", "mean"),
    freezer_duty=("freezer", "mean"),
)
hourly["freezer_duty"] *= 100

# --- Daily freezer transitions ---
transitions = df["freezer"].diff().abs()
transitions = transitions[transitions > 0]
daily_transitions = transitions.groupby(transitions.index.date).count()

# --- Plot ---
plt.style.use('default')
fig = plt.figure(figsize=(16, 14))
fig.suptitle("PID Performance — 23 Clean Days (outliers excluded)",
             fontsize=14, fontweight='bold')

gs = fig.add_gridspec(3, 2, hspace=0.35, wspace=0.3)

# Panel 1: Humidity excess distribution
ax = fig.add_subplot(gs[0, 0])
ax.hist(df["humi_excess"], bins=80, color='#0056d6', alpha=0.7, edgecolor='#0044aa')
ax.axvline(df["humi_excess"].mean(), color='#e32400', ls='--', lw=2,
           label=f'Mean: +{df["humi_excess"].mean():.2f}%')
ax.axvline(0, color='black', ls='-', alpha=0.3)
ax.set_xlabel("Humidity Excess (actual - target, %)")
ax.set_ylabel("Count")
ax.set_title("Humidity: Actual vs Target")
ax.legend(fontsize=9)

# Panel 2: Temperature deficit distribution
ax = fig.add_subplot(gs[0, 1])
ax.hist(df["temp_deficit"], bins=80, color='#e32400', alpha=0.7, edgecolor='#c01e00')
ax.axvline(df["temp_deficit"].mean(), color='#0056d6', ls='--', lw=2,
           label=f'Mean: {df["temp_deficit"].mean():.2f}°C below')
ax.axvline(0, color='black', ls='-', alpha=0.3)
ax.set_xlabel("Temperature Deficit (target - actual, °C)")
ax.set_ylabel("Count")
ax.set_title("Temperature: Actual vs Target")
ax.legend(fontsize=9)

# Panel 3: Fan speed vs humidity excess
ax = fig.add_subplot(gs[1, 0])
ax.scatter(df["humi_excess"], df["fan"], s=1, alpha=0.15, color='#0056d6')
bins = np.arange(-10, 25, 1)
bin_centers = (bins[:-1] + bins[1:]) / 2
binned_fan = []
for i in range(len(bins)-1):
    mask = (df["humi_excess"] >= bins[i]) & (df["humi_excess"] < bins[i+1])
    binned_fan.append(df.loc[mask, "fan"].mean() if mask.sum() > 10 else np.nan)
ax.plot(bin_centers, binned_fan, 'o-', color='#e32400', markersize=4, lw=2,
        label=f'Binned mean (r={corr:.2f})')
ax.set_xlabel("Humidity Excess (actual - target, %)")
ax.set_ylabel("Fan Speed (PWM)")
ax.set_title("Fan Response to Humidity Excess")
ax.legend(fontsize=9)

# Panel 4: Hourly profiles
ax = fig.add_subplot(gs[1, 1])
ax2 = ax.twinx()
ax.bar(hourly.index, hourly["freezer_duty"], color='#0eb8c0', alpha=0.5, width=0.8, label='Freezer duty %')
ax2.plot(hourly.index, hourly["fan"], 'o-', color='#0056d6', markersize=4, label='Fan speed')
ax2.plot(hourly.index, hourly["humi_excess"], 's--', color='#e32400', markersize=3, label='Humidity excess')
ax.set_xlabel("Hour of Day")
ax.set_ylabel("Freezer Duty (%)", color='#0eb8c0')
ax2.set_ylabel("PWM / Excess %")
ax.set_title("Hourly PID Profiles")
ax.set_xticks(range(0, 24, 3))
lines1, labels1 = ax.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax.legend(lines1 + lines2, labels1 + labels2, loc='upper right', fontsize=7)

# Panel 5: Daily freezer transitions + summary
ax = fig.add_subplot(gs[2, :])
if len(daily_transitions) > 0:
    dates = pd.to_datetime(daily_transitions.index)
    ax.bar(dates, daily_transitions.values, color='#0eb8c0', alpha=0.7)
    ax.axhline(daily_transitions.mean(), color='#ff7f0e', ls='--',
               label=f'Mean: {daily_transitions.mean():.0f} transitions/day')
    ax.set_ylabel("Freezer Transitions / Day")
    ax.set_title("Daily Freezer Cycling")
    ax.tick_params(axis='x', rotation=45)
    ax.legend(fontsize=9)

    summary = (
        f"PID Mode: 100% Humidity (T_max={df['temp'].max():.1f}°C < 24°C)\n"
        f"Humidity excess: mean=+{df['humi_excess'].mean():.2f}%, too humid {(df['humi_excess']>0).mean()*100:.0f}% of time\n"
        f"Temperature deficit: mean={df['temp_deficit'].mean():.2f}°C below target\n"
        f"Fan-excess correlation: r={corr:.3f} (fans fight humidity, not temp)\n"
        f"Worst hour: 07:00 (+{hourly.loc[7,'humi_excess']:.1f}% excess humidity)"
    )
    ax.text(0.98, 0.98, summary, transform=ax.transAxes, fontsize=9,
            va='top', ha='right', fontfamily='monospace',
            bbox=dict(boxstyle='round', facecolor='#f0f0f5', alpha=0.9))

plt.tight_layout()
outpath = os.path.join(os.path.dirname(__file__), "pid_performance.pdf")
plt.savefig(outpath, bbox_inches='tight')
print(f"\nSaved: {outpath}")
