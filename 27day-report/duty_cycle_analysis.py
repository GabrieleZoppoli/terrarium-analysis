#!/usr/bin/env python3
"""Freezer duty cycle analysis — 23 clean days (Feb 22 – Mar 21 2026).
Focus: compressor thermostat cycling at nighttime temperature plafond,
evening onset, and morning warmup transitions."""

import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from common import query, exclude_outliers, START, END
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

print("Fetching data...")
df_freezer = query(f'SELECT last("value") FROM "freezer_status" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(previous)')
df_temp = query(f'SELECT mean("value") FROM "local_temperature" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(none)')
df_room = query(f'SELECT mean("value") FROM "room_temperature" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)')

for d in [df_freezer, df_temp, df_room]:
    d.index = d.index.tz_convert("Europe/Rome")

df_freezer = exclude_outliers(df_freezer)
df_temp = exclude_outliers(df_temp)
df_room = exclude_outliers(df_room)

df_freezer["v"] = df_freezer.iloc[:, 0].astype(float)
df_temp["v"] = df_temp.iloc[:, 0].astype(float)

common = df_freezer.index.intersection(df_temp.index)
df = pd.DataFrame(index=common)
df["freezer"] = df_freezer.loc[common, "v"]
df["temp"] = df_temp.loc[common, "v"]
df["hour"] = df.index.hour
df["date"] = df.index.date
print(f"Analysis rows: {len(df)}")

# --- ON/OFF cycle detection ---
changes = df["freezer"].diff()
on_times = df.index[changes > 0]
off_times = df.index[changes < 0]

on_durations = []
for t_on in on_times:
    later_off = off_times[off_times > t_on]
    if len(later_off) > 0:
        dur = (later_off[0] - t_on).total_seconds() / 60
        temp_at = df.loc[t_on, "temp"]
        on_durations.append({"time": t_on, "dur": dur, "temp": temp_at, "hour": t_on.hour})

off_durations = []
for t_off in off_times:
    later_on = on_times[on_times > t_off]
    if len(later_on) > 0:
        dur = (later_on[0] - t_off).total_seconds() / 60
        off_durations.append({"time": t_off, "dur": dur, "hour": t_off.hour})

on_df = pd.DataFrame(on_durations)
off_df = pd.DataFrame(off_durations)

overall_duty = df["freezer"].mean() * 100
daily_duty = df.groupby("date")["freezer"].mean() * 100
daily_runtime = daily_duty / 100 * 24

n_days = len(daily_duty)
print(f"\nDuty Cycle Summary ({n_days} clean days):")
print(f"  Overall duty: {overall_duty:.1f}%")
print(f"  Mean daily runtime: {daily_runtime.mean():.1f} hrs")
print(f"  ON duration: median={on_df['dur'].median():.0f} min, mean={on_df['dur'].mean():.0f} min")
print(f"  OFF duration: median={off_df['dur'].median():.0f} min, mean={off_df['dur'].mean():.0f} min")
print(f"  Total cycles: {len(on_df)}")

# --- Short cycles by hour ---
short = on_df[on_df["dur"] < 30]
long_continuous = on_df[on_df["dur"] > 120]

print(f"\nShort ON cycles (<30min): {len(short)} of {len(on_df)} ({len(short)/len(on_df)*100:.0f}%)")
short_hourly = short.groupby("hour").size()
for h in range(24):
    c = short_hourly.get(h, 0)
    if c > 0:
        temp_at_h = short[short["hour"] == h]["temp"].mean()
        print(f"    {h:02d}:00  {c:3d} cycles  (mean T={temp_at_h:.1f}°C)")

print(f"\nLong ON runs (>2hr): {len(long_continuous)} — evening-to-morning continuous runs")

# --- Nighttime plafond ---
print("\nNighttime plafond (00:00-06:00):")
night_mask = (df["hour"] >= 0) & (df["hour"] < 6)
night = df[night_mask]
night_by_date = night.groupby("date").agg(
    min_temp=("temp", "min"),
    freezer_duty=("freezer", "mean"),
)
night_by_date["freezer_duty"] *= 100

plafond_durs = []
for date, group in night.groupby("date"):
    t_min = group["temp"].min()
    near_min = (group["temp"] - t_min).abs() < 0.3
    plafond_durs.append(near_min.sum())

night_by_date["plafond_min"] = plafond_durs
print(f"  Mean min temp: {night_by_date['min_temp'].mean():.1f}°C")
print(f"  Mean plafond duration: {night_by_date['plafond_min'].mean():.0f} min")
print(f"  Freezer duty during night: {night_by_date['freezer_duty'].mean():.1f}%")

# --- Hourly duty cycle ---
hourly_duty = df.groupby("hour")["freezer"].mean() * 100

# --- Plot ---
plt.style.use('default')
fig, axes = plt.subplots(2, 2, figsize=(16, 12))
fig.suptitle("Freezer Duty Cycle — 23 Clean Days (outliers excluded)",
             fontsize=14, fontweight='bold')

# Panel 1: Hourly duty cycle with temperature
ax = axes[0, 0]
ax2 = ax.twinx()
ax.bar(hourly_duty.index, hourly_duty.values, color='#0eb8c0', alpha=0.7, width=0.8, label='Freezer duty %')
hourly_temp = df.groupby("hour")["temp"].mean()
ax2.plot(hourly_temp.index, hourly_temp.values, 'o-', color='#e32400', markersize=4, label='Mean temp')
ax.set_xlabel("Hour of Day")
ax.set_ylabel("Freezer Duty (%)", color='#0eb8c0')
ax2.set_ylabel("Temperature (°C)", color='#e32400')
ax.set_title("Freezer Duty & Temperature by Hour")
ax.set_xticks(range(0, 24, 3))
lines1, labels1 = ax.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax.legend(lines1 + lines2, labels1 + labels2, fontsize=8)

# Panel 2: Short cycle timing
ax = axes[0, 1]
if len(short) > 0:
    all_hours = pd.Series(0, index=range(24))
    all_hours.update(short_hourly)
    colors = ['#e32400' if h in range(0, 7) else '#0056d6' for h in range(24)]
    ax.bar(range(24), all_hours.values, color=colors, alpha=0.7)
    ax.set_xlabel("Hour of Day")
    ax.set_ylabel("Short Cycles (<30 min)")
    ax.set_title("Compressor Short-Cycling: When?")
    ax.set_xticks(range(0, 24, 3))
    if short_hourly.get(2, 0) > 0 or short_hourly.get(3, 0) > 0:
        peak_h = short_hourly.idxmax()
        ax.annotate("Nighttime plafond\n(compressor thermostat)", xy=(peak_h, short_hourly.max()),
                    xytext=(10, short_hourly.max() * 0.85), fontsize=8,
                    arrowprops=dict(arrowstyle='->', color='#e32400'), color='#e32400')

# Panel 3: ON duration by period
ax = axes[1, 0]
night_on = on_df[on_df["hour"].isin(range(0, 7))]
evening_on = on_df[on_df["hour"].isin(range(19, 24))]
day_on = on_df[~on_df["hour"].isin(list(range(0, 7)) + list(range(19, 24)))]

bins = np.arange(0, 125, 5)
if len(night_on) > 0:
    ax.hist(night_on["dur"].clip(upper=120), bins=bins, alpha=0.5, color='#e32400', label=f'Night 00-07 (N={len(night_on)})')
if len(evening_on) > 0:
    ax.hist(evening_on["dur"].clip(upper=120), bins=bins, alpha=0.5, color='#ff7f0e', label=f'Evening 19-00 (N={len(evening_on)})')
if len(day_on) > 0:
    ax.hist(day_on["dur"].clip(upper=120), bins=bins, alpha=0.5, color='#0056d6', label=f'Day 07-19 (N={len(day_on)})')
ax.set_xlabel("ON Duration (min, clipped at 120)")
ax.set_ylabel("Count")
ax.set_title("Compressor ON Duration by Period")
ax.legend(fontsize=8)

# Panel 4: Summary
ax = axes[1, 1]
ax.axis('off')
summary_lines = [
    "Freezer Duty Cycle Summary",
    "=" * 40, "",
    f"Overall duty: {overall_duty:.1f}%",
    f"Daily runtime: {daily_runtime.mean():.1f} hrs/day",
    f"Total ON/OFF cycles: {len(on_df)}",
    "",
    f"ON duration: median={on_df['dur'].median():.0f} min",
    f"OFF duration: median={off_df['dur'].median():.0f} min",
    "",
    "Freezer schedule (Node-RED controlled):",
    f"  Evening ON: ~19:17 (photoperiod-linked)",
    f"  Morning OFF: ~07:00",
    f"  Peak duty: 20:00 ({hourly_duty.get(20, 0):.0f}%)",
    f"  Min duty: 09:00 ({hourly_duty.get(9, 0):.0f}%)",
    "",
    f"Short cycles (<30min): {len(short)} ({len(short)/len(on_df)*100:.0f}%)",
    f"  Almost all at 00:00-06:00 (nighttime plafond)",
    f"  = compressor thermostat cycling at",
    f"    thermal equilibrium (T~{short['temp'].mean():.1f}°C)",
    "",
    f"Nighttime plafond (00:00-06:00):",
    f"  Min temp: {night_by_date['min_temp'].mean():.1f}°C",
    f"  Plafond: {night_by_date['plafond_min'].mean():.0f} min at floor",
    f"  Freezer duty: {night_by_date['freezer_duty'].mean():.0f}%",
]
ax.text(0.05, 0.95, '\n'.join(summary_lines), transform=ax.transAxes,
        fontsize=9.5, va='top', fontfamily='monospace',
        bbox=dict(boxstyle='round', facecolor='#f0f0f5', alpha=0.9))

plt.tight_layout()
outpath = os.path.join(os.path.dirname(__file__), "duty_cycle_analysis.pdf")
plt.savefig(outpath, bbox_inches='tight')
print(f"\nSaved: {outpath}")
