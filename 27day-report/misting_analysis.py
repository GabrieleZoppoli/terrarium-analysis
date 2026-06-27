#!/usr/bin/env python3
"""Misting effectiveness analysis on 27 days of clean data (Feb 22 - Mar 21 2026)."""

import requests
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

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
df_humi = query(f'SELECT mean("value") FROM "local_humidity" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(none)')
df_temp = query(f'SELECT mean("value") FROM "local_temperature" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(none)')
df_mister = query(f'SELECT last("value") FROM "mister_status" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(previous)')
df_target_h = query(f'SELECT mean("value") FROM "target_humidity_computed" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(none)')
df_mist_events = query(f'SELECT sum("value") FROM "mist_event" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1d) fill(0)')

for name, d in [("humi", df_humi), ("temp", df_temp), ("mister", df_mister), ("target_h", df_target_h), ("mist_events", df_mist_events)]:
    print(f"  {name}: {len(d)} rows")

# Align
common = df_humi.index.intersection(df_temp.index).intersection(df_mister.index)
df = pd.DataFrame(index=common)
df["humi"] = df_humi.loc[common, "mean"].astype(float)
df["temp"] = df_temp.loc[common, "mean"].astype(float)
df["mister"] = df_mister.loc[common, "last"].astype(float)
if len(df_target_h) > 0:
    tc = common.intersection(df_target_h.index)
    df.loc[tc, "target_h"] = df_target_h.loc[tc, "mean"].astype(float)
df.dropna(subset=["humi", "temp", "mister"], inplace=True)

df.index = df.index.tz_convert("Europe/Rome")
OUTLIER_DAYS = {"2026-02-26", "2026-02-27", "2026-02-28", "2026-03-04"}
date_str = df.index.strftime("%Y-%m-%d")
mask = ~pd.Series(date_str, index=df.index).isin(OUTLIER_DAYS)
print(f"  Excluded {(~mask).sum()} rows from outlier days")
df = df[mask]
df["hour"] = df.index.hour
df["date"] = df.index.date
print(f"Analysis rows: {len(df)}")

# --- Detect mist events (transitions ON→OFF) ---
state_changes = df["mister"].diff()
mist_starts = df.index[state_changes > 0]  # OFF→ON
mist_ends = df.index[state_changes < 0]    # ON→OFF

print(f"Mist ON transitions: {len(mist_starts)}")
print(f"Mist OFF transitions: {len(mist_ends)}")

# --- Impulse response: humidity change around mist events ---
BEFORE = 5   # minutes
AFTER = 30   # minutes
responses = []

for mist_t in mist_starts:
    window_start = mist_t - pd.Timedelta(minutes=BEFORE)
    window_end = mist_t + pd.Timedelta(minutes=AFTER)
    window = df.loc[window_start:window_end, "humi"]
    if len(window) >= BEFORE + AFTER - 5:
        baseline = df.loc[window_start:mist_t, "humi"].mean()
        minutes = [(t - mist_t).total_seconds() / 60 for t in window.index]
        values = window.values - baseline
        responses.append(pd.Series(values, index=np.round(minutes).astype(int)))

print(f"Valid impulse responses: {len(responses)}")

# Average impulse response
if responses:
    all_responses = pd.DataFrame(responses)
    mean_response = all_responses.mean()
    std_response = all_responses.std()

# --- Mist effectiveness by conditions ---
mist_stats = []
for mist_t in mist_starts:
    pre = df.loc[mist_t - pd.Timedelta(minutes=3):mist_t, "humi"]
    post = df.loc[mist_t:mist_t + pd.Timedelta(minutes=15), "humi"]
    temp_at = df.loc[mist_t - pd.Timedelta(minutes=1):mist_t, "temp"]

    if len(pre) > 0 and len(post) > 0 and len(temp_at) > 0:
        pre_h = pre.mean()
        peak_h = post.max()
        gain = peak_h - pre_h
        deficit = 0
        if "target_h" in df.columns:
            t_h = df.loc[mist_t - pd.Timedelta(minutes=1):mist_t, "target_h"]
            if len(t_h) > 0:
                deficit = t_h.mean() - pre_h
        mist_stats.append({
            "time": mist_t,
            "pre_humidity": pre_h,
            "peak_humidity": peak_h,
            "gain": gain,
            "temperature": temp_at.mean(),
            "deficit": deficit,
            "hour": mist_t.hour,
        })

mist_df = pd.DataFrame(mist_stats)
print(f"\nMist event statistics (N={len(mist_df)}):")
if len(mist_df) > 0:
    print(f"  Mean gain: {mist_df['gain'].mean():.1f}% RH")
    print(f"  Median gain: {mist_df['gain'].median():.1f}% RH")
    print(f"  Mean pre-humidity: {mist_df['pre_humidity'].mean():.1f}%")

# --- Daily mist counts ---
daily_events = df_mist_events.copy()
if len(daily_events) > 0:
    daily_events.index = daily_events.index.tz_convert("Europe/Rome")

# --- Plot ---
plt.style.use('default')
fig, axes = plt.subplots(2, 2, figsize=(16, 12))
fig.suptitle("Misting Effectiveness Analysis — 27 Days (Feb 22 – Mar 21)",
             fontsize=14, fontweight='bold', color='black')

# Panel 1: Impulse response
ax = axes[0, 0]
if responses:
    valid_idx = mean_response.index[(mean_response.index >= -BEFORE) & (mean_response.index <= AFTER)]
    mr = mean_response.loc[valid_idx]
    sr = std_response.loc[valid_idx]
    ax.fill_between(mr.index, mr - sr, mr + sr, alpha=0.2, color='#2ca02c')
    ax.plot(mr.index, mr, 'o-', color='#2ca02c', markersize=2, linewidth=2)
    ax.axvline(0, color='#ff7f0e', ls='--', alpha=0.7, label='Mist ON')
    ax.axhline(0, color='gray', ls=':', alpha=0.5)
    ax.set_xlabel("Minutes from Mist Start")
    ax.set_ylabel("ΔRH from Baseline (%)")
    ax.set_title(f"Average Impulse Response (N={len(responses)})")
    ax.legend(fontsize=9)
else:
    ax.text(0.5, 0.5, "No valid impulse responses", transform=ax.transAxes, ha='center')
    ax.set_title("Average Impulse Response")

# Panel 2: Humidity gain vs pre-mist humidity
ax = axes[0, 1]
if len(mist_df) > 0:
    sc = ax.scatter(mist_df["pre_humidity"], mist_df["gain"],
                    c=mist_df["temperature"], cmap='RdYlBu_r', s=15, alpha=0.6)
    plt.colorbar(sc, ax=ax, label="Temperature (°C)")
    valid = mist_df[mist_df["gain"].between(-10, 30)]
    if len(valid) > 10:
        z = np.polyfit(valid["pre_humidity"], valid["gain"], 1)
        x_fit = np.linspace(valid["pre_humidity"].min(), valid["pre_humidity"].max(), 100)
        ax.plot(x_fit, np.polyval(z, x_fit), '--', color='#ff7f0e',
                label=f'Slope: {z[0]:.2f}%/% RH')
        ax.legend(fontsize=9)
    ax.axhline(0, color='gray', ls=':', alpha=0.5)
    ax.set_xlabel("Pre-Mist Humidity (%)")
    ax.set_ylabel("Humidity Gain (%)")
    ax.set_title("Mist Effectiveness vs Initial Humidity")

# Panel 3: Mist events by hour
ax = axes[1, 0]
if len(mist_df) > 0:
    hourly_counts = mist_df.groupby("hour").size()
    hourly_gain = mist_df.groupby("hour")["gain"].mean()
    ax2 = ax.twinx()
    ax.bar(hourly_counts.index, hourly_counts.values, color='#2ca02c', alpha=0.7, width=0.8, label='Count')
    ax2.plot(hourly_gain.index, hourly_gain.values, 'o-', color='#ff7f0e', markersize=4, label='Mean gain')
    ax.set_xlabel("Hour of Day")
    ax.set_ylabel("Mist Events", color='#2ca02c')
    ax2.set_ylabel("Mean Gain (%RH)", color='#ff7f0e')
    ax.set_title("Misting Pattern by Hour")
    ax.set_xticks(range(0, 24, 3))
    lines1, labels1 = ax.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(lines1 + lines2, labels1 + labels2, loc='upper left', fontsize=8)

# Panel 4: Daily mist count + summary
ax = axes[1, 1]
if len(daily_events) > 0:
    col = "sum" if "sum" in daily_events.columns else daily_events.columns[0]
    ax.bar(daily_events.index, daily_events[col].astype(float), color='#2ca02c', alpha=0.7)
    ax.set_ylabel("Mist Events / Day")
    ax.set_title("Daily Mist Event Count")
    ax.tick_params(axis='x', rotation=45)

    total_events = daily_events[col].astype(float).sum()
    mean_daily = daily_events[col].astype(float).mean()

    summary = (
        f"Total events: {int(total_events)}\n"
        f"Daily mean: {mean_daily:.1f}\n"
    )
    if len(mist_df) > 0:
        summary += (
            f"Mean gain: {mist_df['gain'].mean():.1f}% RH\n"
            f"Median gain: {mist_df['gain'].median():.1f}% RH\n"
            f"Mean pre-RH: {mist_df['pre_humidity'].mean():.1f}%\n"
            f"Mean temp at mist: {mist_df['temperature'].mean():.1f}°C\n"
            f"Peak hour: {mist_df.groupby('hour').size().idxmax():02d}:00"
        )
    ax.text(0.02, 0.98, summary, transform=ax.transAxes, fontsize=9,
            verticalalignment='top', fontfamily='monospace', color='black',
            bbox=dict(boxstyle='round', facecolor='#f0f0f5', alpha=0.8))

plt.tight_layout()
import os as _os
outpath = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "misting_analysis.pdf")
plt.savefig(outpath, bbox_inches='tight')
print(f"\nSaved: misting_analysis.png")
