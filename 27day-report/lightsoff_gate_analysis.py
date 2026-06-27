#!/usr/bin/env python3
"""Lights-off gate validation analysis on 27 days of clean data (Feb 22 - Mar 21 2026)."""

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
df_gate = query(f'SELECT last("value") FROM "wbt_shutdown_active" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(previous)')
df_temp = query(f'SELECT mean("value") FROM "local_temperature" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)')
df_room = query(f'SELECT mean("value") FROM "room_temperature" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)')
df_room_h = query(f'SELECT mean("value") FROM "room_humidity" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)')
df_fan = query(f'SELECT mean("value") FROM "fan_speed" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)')
df_light = query(f'SELECT last("value") FROM "light_status" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(previous)')
df_freezer = query(f'SELECT last("value") FROM "freezer_status" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(previous)')
df_outlet = query(f'SELECT last("value") FROM "fan_pwm_outlet" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(previous)')
df_impeller = query(f'SELECT last("value") FROM "fan_pwm_impeller" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(previous)')

for name, d in [("gate", df_gate), ("temp", df_temp), ("room", df_room), ("fan", df_fan), ("light", df_light)]:
    print(f"  {name}: {len(d)} rows")

def wet_bulb(T, RH):
    return T * np.arctan(0.151977 * np.sqrt(RH + 8.313659)) + \
           np.arctan(T + RH) - np.arctan(RH - 1.676331) + \
           0.00391838 * RH**1.5 * np.arctan(0.023101 * RH) - 4.686035

# 5-min resolution
common5 = df_temp.index
for d in [df_room, df_fan, df_light, df_freezer]:
    common5 = common5.intersection(d.index)

df5 = pd.DataFrame(index=common5)
df5["temp"] = df_temp.loc[common5, "mean"].astype(float)
df5["room_t"] = df_room.loc[common5, "mean"].astype(float)
if len(df_room_h) > 0:
    rh_common = common5.intersection(df_room_h.index)
    df5.loc[rh_common, "room_h"] = df_room_h.loc[rh_common, "mean"].astype(float)
df5["fan"] = df_fan.loc[common5, "mean"].astype(float)
df5["light"] = df_light.loc[common5, "last"].astype(float)
df5["freezer"] = df_freezer.loc[common5, "last"].astype(float)
if len(df_outlet) > 0:
    oc = common5.intersection(df_outlet.index)
    df5.loc[oc, "outlet"] = df_outlet.loc[oc, "last"].astype(float)
if len(df_impeller) > 0:
    ic = common5.intersection(df_impeller.index)
    df5.loc[ic, "impeller"] = df_impeller.loc[ic, "last"].astype(float)

df5.dropna(subset=["temp", "room_t", "fan"], inplace=True)
df5.index = df5.index.tz_convert("Europe/Rome")

# Exclude outlier days
OUTLIER_DAYS = {"2026-02-26", "2026-02-27", "2026-02-28", "2026-03-04"}
date_str = df5.index.strftime("%Y-%m-%d")
outlier_mask = ~pd.Series(date_str, index=df5.index).isin(OUTLIER_DAYS)
print(f"  Excluded {(~outlier_mask).sum()} rows from outlier days")
df5 = df5[outlier_mask]

if "room_h" in df5.columns:
    mask = df5["room_h"].notna()
    df5.loc[mask, "room_wbt"] = wet_bulb(df5.loc[mask, "room_t"], df5.loc[mask, "room_h"])
    df5["T_above_wb"] = df5["temp"] - df5["room_wbt"]

df5["hour"] = df5.index.hour + df5.index.minute / 60
df5["date"] = df5.index.date
df5["dT"] = df5["temp"].diff()

print(f"Analysis rows (5-min): {len(df5)}")

# --- Gate analysis ---
gate_pct = 0
gate_daily = None
if len(df_gate) > 0:
    df_gate.index = df_gate.index.tz_convert("Europe/Rome")
    gate_active = df_gate["last"].astype(float)
    gate_pct = gate_active.mean() * 100
    print(f"\nGate active: {gate_pct:.1f}% of time")

    gate_daily = gate_active.groupby(gate_active.index.date).agg(["sum", "count"])
    gate_daily["hours"] = gate_daily["sum"] / 60
    print(f"Mean gate-on hours: {gate_daily['hours'].mean():.1f} hrs/day")

# --- Cooling rate comparison ---
night_mask = (df5["hour"] >= 18) | (df5["hour"] < 6)
night = df5[night_mask].copy()

gate_on_rate = None
gate_off_rate = None
gate_on = pd.DataFrame()
gate_off = pd.DataFrame()
if len(df_gate) > 0:
    gate_5m = gate_active.resample("5min").last().ffill()
    gate_common = night.index.intersection(gate_5m.index)
    night.loc[gate_common, "gate"] = gate_5m.loc[gate_common]
    night["gate"] = night["gate"].fillna(0)

    gate_on = night[night["gate"] > 0]
    gate_off = night[night["gate"] == 0]

    gate_on_rate = gate_on["dT"].mean() * 12
    gate_off_rate = gate_off["dT"].mean() * 12

    print(f"\nNight cooling rates (18:00-06:00):")
    print(f"  Gate ON  (fans blocked): dT={gate_on_rate:.3f} C/hr (N={len(gate_on)})")
    print(f"  Gate OFF (fans running): dT={gate_off_rate:.3f} C/hr (N={len(gate_off)})")

# --- WBT crossover ---
crossover_hrs = pd.Index([])
if "T_above_wb" in df5.columns:
    hourly_wbt = df5.groupby(df5.index.hour)["T_above_wb"].agg(["mean", "std"])
    crossover_hrs = hourly_wbt[hourly_wbt["mean"] < 0].index
    if len(crossover_hrs) > 0:
        print(f"\nWBT crossover hours: {crossover_hrs.min():02d}:00-{crossover_hrs.max():02d}:00")

# --- Plot ---
plt.style.use('default')
fig, axes = plt.subplots(2, 2, figsize=(16, 12))
fig.suptitle("Lights-off Gate Validation — 27 Days (Feb 22 – Mar 21)",
             fontsize=14, fontweight='bold', color='black')

# Panel 1: Overnight temperature profiles
ax = axes[0, 0]
hourly_night = df5[(df5["hour"] >= 18) | (df5["hour"] < 6)].copy()
hourly_agg = hourly_night.groupby(hourly_night.index.hour).agg(
    temp_mean=("temp", "mean"),
    temp_std=("temp", "std"),
    room_mean=("room_t", "mean"),
)
hours_order = list(range(18, 24)) + list(range(0, 7))
temps = [hourly_agg.loc[h, "temp_mean"] if h in hourly_agg.index else np.nan for h in hours_order]
temp_std = [hourly_agg.loc[h, "temp_std"] if h in hourly_agg.index else 0 for h in hours_order]
rooms = [hourly_agg.loc[h, "room_mean"] if h in hourly_agg.index else np.nan for h in hours_order]

x = range(len(hours_order))
ax.fill_between(x, np.array(temps) - np.array(temp_std), np.array(temps) + np.array(temp_std),
                alpha=0.2, color='#0056d6')
ax.plot(x, temps, 'o-', color='#0056d6', markersize=4, label='Terrarium T')
ax.plot(x, rooms, 's--', color='#2ca02c', markersize=3, label='Room T')
ax.axvspan(2, 10, alpha=0.1, color='#ff7f0e', label='Gate active (approx)')

ax.set_xticks(x)
ax.set_xticklabels([f"{h:02d}" for h in hours_order])
ax.set_xlabel("Hour")
ax.set_ylabel("Temperature (C)")
ax.set_title("Average Overnight Temperature Profile")
ax.legend(fontsize=8)

# Panel 2: Cooling rate by hour
ax = axes[0, 1]
if len(df_gate) > 0 and len(gate_on) > 0:
    gate_on_hourly = gate_on.groupby(gate_on.index.hour)["dT"].mean() * 12
    gate_off_hourly = gate_off.groupby(gate_off.index.hour)["dT"].mean() * 12

    width = 0.35
    ax.bar([h - width/2 for h in gate_on_hourly.index], gate_on_hourly.values, width,
           color='#ff7f0e', alpha=0.7, label='Gate ON (fans blocked)')
    ax.bar([h + width/2 for h in gate_off_hourly.index], gate_off_hourly.values, width,
           color='#0eb8c0', alpha=0.7, label='Gate OFF (fans running)')
    ax.axhline(0, color='gray', ls='--', alpha=0.5)
    ax.set_xlabel("Hour")
    ax.set_ylabel("Cooling Rate (C/hr)")
    ax.set_title("Cooling Rate: Gate ON vs OFF")
    ax.legend(fontsize=8)
    ax.set_xticks(range(0, 24, 2))

# Panel 3: T above room WBT
ax = axes[1, 0]
if "T_above_wb" in df5.columns:
    hourly_all = df5.groupby(df5.index.hour)["T_above_wb"].agg(["mean", "std"])
    ax.fill_between(hourly_all.index, hourly_all["mean"] - hourly_all["std"],
                    hourly_all["mean"] + hourly_all["std"], alpha=0.2, color='#0eb8c0')
    ax.plot(hourly_all.index, hourly_all["mean"], 'o-', color='#0eb8c0', markersize=4)
    ax.axhline(0, color='red', ls='--', alpha=0.7, label='WBT = Terrarium T')
    ax.set_xlabel("Hour of Day")
    ax.set_ylabel("T above Room WBT (C)")
    ax.set_title("Terrarium T vs Room Wet-Bulb Temperature")
    ax.legend(fontsize=9)
    ax.set_xticks(range(0, 24, 3))
    ax.axvspan(20, 24, alpha=0.1, color='#ff7f0e')
    ax.axvspan(0, 4, alpha=0.1, color='#ff7f0e')

# Panel 4: Summary
ax = axes[1, 1]
ax.axis('off')

summary_lines = ["Lights-off Gate Analysis Summary", "=" * 40, ""]

if len(df_gate) > 0 and gate_daily is not None:
    summary_lines.extend([
        f"Gate active: {gate_pct:.1f}% of all time",
        f"Mean gate-on: {gate_daily['hours'].mean():.1f} hrs/day",
        "",
    ])

if gate_on_rate is not None and gate_off_rate is not None:
    summary_lines.extend([
        f"Night cooling rates (18:00-06:00):",
        f"  Gate ON  (no fans): {gate_on_rate:+.3f} C/hr",
        f"  Gate OFF (fans on): {gate_off_rate:+.3f} C/hr",
        f"  Difference: {(gate_on_rate - gate_off_rate):+.3f} C/hr",
        "",
    ])
    if gate_on_rate < gate_off_rate:
        summary_lines.append("  --> Faster cooling WITH gate (fans counterproductive)")
    else:
        summary_lines.append("  --> Faster cooling WITHOUT gate (fans still helping)")

if "T_above_wb" in df5.columns and "room_wbt" in df5.columns:
    below_wb = df5[df5["T_above_wb"] < 0]
    summary_lines.extend([
        "",
        f"WBT crossover analysis:",
        f"  Room WBT mean: {df5['room_wbt'].mean():.1f} C",
        f"  Time below WBT: {len(below_wb)/len(df5)*100:.1f}%",
    ])
    if len(crossover_hrs) > 0:
        summary_lines.append(f"  Below-WBT hours: {crossover_hrs.min():02d}:00-{crossover_hrs.max():02d}:00")
    summary_lines.extend([
        "",
        "Gate rationale: outlet+impeller fans are",
        "counterproductive when terrarium T < room WBT.",
        "Blocking them saves energy & prevents warming.",
    ])

if "outlet" in gate_on.columns and len(gate_on) > 0:
    outlet_gate_on = gate_on["outlet"].mean()
    impeller_val = gate_on["impeller"].mean() if "impeller" in gate_on.columns else float('nan')
    summary_lines.extend([
        "",
        f"Verification (gate ON periods):",
        f"  Outlet PWM:   {outlet_gate_on:.0f} (should be 0)",
        f"  Impeller PWM: {impeller_val:.0f} (should be 0)",
    ])

ax.text(0.05, 0.95, '\n'.join(summary_lines), transform=ax.transAxes,
        fontsize=10, verticalalignment='top', fontfamily='monospace',
        color='black', bbox=dict(boxstyle='round', facecolor='#f0f0f5', alpha=0.8))

plt.tight_layout()
import os as _os
outpath = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "lightsoff_gate_analysis.pdf")
plt.savefig(outpath, bbox_inches='tight')
print(f"\nSaved: {outpath}")
