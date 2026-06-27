#!/usr/bin/env python3
"""Freezer duty cycle analysis on 27 days of clean data (Feb 22 - Mar 21 2026)."""

import requests
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from datetime import datetime, timezone, timedelta

INFLUX = "http://localhost:8086/query"
DB = "highland"
START = "2026-02-22T00:00:00Z"
END = "2026-03-21T12:00:00Z"

def query(q):
    r = requests.post(INFLUX, params={"db": DB, "epoch": "s"},
                       data={"q": q})
    results = r.json().get("results", [{}])[0]
    if "series" not in results:
        return pd.DataFrame()
    s = results["series"][0]
    df = pd.DataFrame(s["values"], columns=s["columns"])
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df.set_index("time", inplace=True)
    return df

print("Fetching data...")
df_freezer = query(f'SELECT last("value") FROM "freezer_status" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(previous)')
df_temp = query(f'SELECT mean("value") FROM "local_temperature" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(none)')
df_room = query(f'SELECT mean("value") FROM "room_temperature" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(none)')
df_target = query(f'SELECT mean("value") FROM "target_temperature_computed" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(none)')

print(f"  freezer: {len(df_freezer)}, temp: {len(df_temp)}, room: {len(df_room)}")

common = df_freezer.index.intersection(df_temp.index).intersection(df_room.index)
df = pd.DataFrame(index=common)
df["freezer"] = df_freezer.loc[common, "last"].astype(float)
df["temp"] = df_temp.loc[common, "mean"].astype(float)
df["room_t"] = df_room.loc[common, "mean"].astype(float)
if len(df_target) > 0:
    target_common = common.intersection(df_target.index)
    df.loc[target_common, "target_t"] = df_target.loc[target_common, "mean"].astype(float)
df.dropna(subset=["freezer", "temp", "room_t"], inplace=True)

df.index = df.index.tz_convert("Europe/Rome")
df["date"] = df.index.date
df["hour"] = df.index.hour + df.index.minute / 60

print(f"Analysis rows: {len(df)}")

# --- Daily duty cycle ---
daily = df.groupby("date").agg(
    duty_pct=("freezer", "mean"),
    runtime_min=("freezer", "sum"),
    mean_temp=("temp", "mean"),
    max_temp=("temp", "max"),
    min_temp=("temp", "min"),
    mean_room=("room_t", "mean"),
).reset_index()
daily["duty_pct"] *= 100
daily["runtime_hrs"] = daily["runtime_min"] / 60
daily["delta_T"] = daily["mean_room"] - daily["mean_temp"]

# --- Cycle detection ---
transitions = df["freezer"].diff().abs()
transitions = transitions[transitions > 0]
daily_transitions = transitions.groupby(transitions.index.date).count()
daily["transitions"] = daily["date"].map(daily_transitions).fillna(0).astype(int)
daily["cycles"] = daily["transitions"] / 2

# --- ON/OFF duration analysis ---
state_changes = df["freezer"].diff().fillna(0)
on_starts = df.index[state_changes > 0]
off_starts = df.index[state_changes < 0]

on_durations = []
off_durations = []

for i, on_t in enumerate(on_starts):
    next_offs = off_starts[off_starts > on_t]
    if len(next_offs) > 0:
        on_durations.append((next_offs[0] - on_t).total_seconds() / 60)

for i, off_t in enumerate(off_starts):
    next_ons = on_starts[on_starts > off_t]
    if len(next_ons) > 0:
        off_durations.append((next_ons[0] - off_t).total_seconds() / 60)

on_durations = np.array(on_durations)
off_durations = np.array(off_durations)

print(f"\nDuty Cycle Summary:")
print(f"  Overall duty: {df['freezer'].mean()*100:.1f}%")
print(f"  Mean daily runtime: {daily['runtime_hrs'].mean():.1f} hrs")
print(f"  ON duration: median={np.median(on_durations):.0f} min, mean={on_durations.mean():.0f} min")
print(f"  OFF duration: median={np.median(off_durations):.0f} min, mean={off_durations.mean():.0f} min")
print(f"  Total cycles: {len(on_durations)}")
print(f"  Mean cycles/day: {daily['cycles'].mean():.1f}")

# --- Hourly pattern ---
hourly = df.groupby(df.index.hour).agg(
    duty=("freezer", "mean"),
    temp=("temp", "mean"),
    room=("room_t", "mean"),
)
hourly["duty"] *= 100

# --- Power estimation ---
COMPRESSOR_W = 100
daily["energy_kwh"] = daily["runtime_min"] * COMPRESSOR_W / 60 / 1000
total_kwh = daily["energy_kwh"].sum()
cost_per_kwh = 0.25
total_cost = total_kwh * cost_per_kwh

# --- Plot ---
plt.style.use('dark_background')
fig, axes = plt.subplots(2, 2, figsize=(16, 12))
fig.suptitle("Freezer Duty Cycle Analysis — 27 Days (Feb 22 – Mar 21)",
             fontsize=14, fontweight='bold', color='white')

# Panel 1: Daily runtime and duty cycle
ax = axes[0, 0]
ax2 = ax.twinx()
dates = pd.to_datetime(daily["date"])
ax.bar(dates, daily["runtime_hrs"], color='#0eb8c0', alpha=0.7, label='Runtime')
ax2.plot(dates, daily["duty_pct"], 'o-', color='#ff7f0e', markersize=3, label='Duty %')
ax.set_ylabel("Runtime (hrs/day)", color='#0eb8c0')
ax2.set_ylabel("Duty Cycle (%)", color='#ff7f0e')
ax.set_title("Daily Freezer Runtime & Duty Cycle")
ax.tick_params(axis='x', rotation=45)
lines1, labels1 = ax.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax.legend(lines1 + lines2, labels1 + labels2, loc='upper left', fontsize=8)

# Panel 2: Duty cycle vs room temperature
ax = axes[0, 1]
ax.scatter(daily["mean_room"], daily["duty_pct"], c='#0eb8c0', s=30, alpha=0.8, edgecolors='white', linewidths=0.5)
z = np.polyfit(daily["mean_room"], daily["duty_pct"], 1)
x_fit = np.linspace(daily["mean_room"].min(), daily["mean_room"].max(), 100)
ax.plot(x_fit, np.polyval(z, x_fit), '--', color='#ff7f0e',
        label=f'Slope: {z[0]:.1f}%/C room')
ax.set_xlabel("Mean Room Temperature (C)")
ax.set_ylabel("Daily Duty Cycle (%)")
ax.set_title("Freezer Duty vs Room Temperature")
ax.legend(fontsize=9)

# Panel 3: Hourly pattern
ax = axes[1, 0]
ax2 = ax.twinx()
ax.bar(hourly.index, hourly["duty"], color='#0eb8c0', alpha=0.7, width=0.8, label='Freezer duty %')
ax2.plot(hourly.index, hourly["temp"], 'o-', color='#0056d6', markersize=4, label='Terrarium T')
ax2.plot(hourly.index, hourly["room"], 's--', color='#2ca02c', markersize=3, label='Room T')
ax.set_xlabel("Hour of Day")
ax.set_ylabel("Duty Cycle (%)", color='#0eb8c0')
ax2.set_ylabel("Temperature (C)")
ax.set_title("Hourly Freezer Duty & Temperature")
ax.set_xticks(range(0, 24, 3))
lines1, labels1 = ax.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax.legend(lines1 + lines2, labels1 + labels2, loc='upper right', fontsize=8)

# Panel 4: ON/OFF duration histograms + summary
ax = axes[1, 1]
ax.hist(on_durations, bins=50, alpha=0.7, color='#e32400', label=f'ON (median={np.median(on_durations):.0f}min)', density=True)
ax.hist(off_durations, bins=50, alpha=0.7, color='#2ca02c', label=f'OFF (median={np.median(off_durations):.0f}min)', density=True)
ax.set_xlabel("Duration (minutes)")
ax.set_ylabel("Density")
ax.set_title("Freezer Cycle Duration Distribution")
ax.legend(fontsize=9)
ax.set_xlim(0, max(np.percentile(on_durations, 95), np.percentile(off_durations, 95)) * 1.2)

summary = (
    f"Overall duty: {df['freezer'].mean()*100:.1f}%\n"
    f"Daily runtime: {daily['runtime_hrs'].mean():.1f} +/- {daily['runtime_hrs'].std():.1f} hrs\n"
    f"Cycles/day: {daily['cycles'].mean():.0f} +/- {daily['cycles'].std():.0f}\n"
    f"ON median: {np.median(on_durations):.0f} min\n"
    f"OFF median: {np.median(off_durations):.0f} min\n"
    f"Est. energy: {total_kwh:.1f} kWh ({total_kwh/len(daily):.2f}/day)\n"
    f"Est. cost: EUR {total_cost:.2f} ({cost_per_kwh} EUR/kWh)"
)
ax.text(0.98, 0.98, summary, transform=ax.transAxes, fontsize=9,
        verticalalignment='top', horizontalalignment='right',
        fontfamily='monospace', color='white',
        bbox=dict(boxstyle='round', facecolor='#1a1a2e', alpha=0.8))

plt.tight_layout()
plt.savefig("/home/pi/terrarium-analysis/duty_cycle_analysis.png", dpi=150, bbox_inches='tight')
print(f"\nSaved: duty_cycle_analysis.png")
