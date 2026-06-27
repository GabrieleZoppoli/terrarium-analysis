#!/usr/bin/env python3
"""Wet-bulb / fan deconvolution analysis on 27 days of clean data (Feb 22 - Mar 21 2026)."""

import requests
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from datetime import datetime, timezone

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

# Fetch data at 5-min resolution
queries = {
    "temp": f'SELECT mean("value") FROM "local_temperature" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)',
    "humi": f'SELECT mean("value") FROM "local_humidity" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)',
    "fan": f'SELECT mean("value") FROM "fan_speed" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)',
    "freezer": f'SELECT last("value") FROM "freezer_status" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(previous)',
    "room_t": f'SELECT mean("value") FROM "room_temperature" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)',
    "room_h": f'SELECT mean("value") FROM "room_humidity" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)',
}

print("Fetching data...")
dfs = {}
for name, q in queries.items():
    dfs[name] = query(q)
    print(f"  {name}: {len(dfs[name])} rows")

# Align on common index
common = dfs["temp"].index
for name in dfs:
    common = common.intersection(dfs[name].index)
print(f"Common timestamps: {len(common)}")

df = pd.DataFrame(index=common)
df["temp"] = dfs["temp"].loc[common, "mean"].astype(float)
df["humi"] = dfs["humi"].loc[common, "mean"].astype(float)
df["fan"] = dfs["fan"].loc[common, "mean"].astype(float)
df["freezer"] = dfs["freezer"].loc[common, "last"].astype(float)
df["room_t"] = dfs["room_t"].loc[common, "mean"].astype(float)
df["room_h"] = dfs["room_h"].loc[common, "mean"].astype(float)

# Exclude outlier days
df.index = df.index.tz_convert("Europe/Rome")
OUTLIER_DAYS = {"2026-02-26", "2026-02-27", "2026-02-28", "2026-03-04"}
date_str = df.index.strftime("%Y-%m-%d")
mask = ~pd.Series(date_str, index=df.index).isin(OUTLIER_DAYS)
print(f"Excluded {(~mask).sum()} rows from outlier days")
df = df[mask]

# Calculate wet-bulb temperature (Stull 2011)
def wet_bulb(T, RH):
    return T * np.arctan(0.151977 * np.sqrt(RH + 8.313659)) + \
           np.arctan(T + RH) - np.arctan(RH - 1.676331) + \
           0.00391838 * RH**1.5 * np.arctan(0.023101 * RH) - 4.686035

df["room_wbt"] = wet_bulb(df["room_t"], df["room_h"])
df["T_above_wb"] = df["temp"] - df["room_wbt"]

# Calculate dT/dt (°C per 5 min)
df["dT"] = df["temp"].diff()

# Drop NaN rows
df.dropna(inplace=True)
print(f"Analysis rows: {len(df)}")

# --- OLS regression ---
from numpy.linalg import lstsq

# Model: dT = β0 + β1·fan + β2·freezer + β3·fan×T_above_wb + ε
X = np.column_stack([
    np.ones(len(df)),
    df["fan"].values,
    df["freezer"].values,
    df["fan"].values * df["T_above_wb"].values,
])
y = df["dT"].values

coeffs, residuals, rank, sv = lstsq(X, y, rcond=None)
y_pred = X @ coeffs
ss_res = np.sum((y - y_pred)**2)
ss_tot = np.sum((y - y.mean())**2)
r2 = 1 - ss_res / ss_tot

print(f"\nOLS Results (R²={r2:.4f}):")
labels = ["intercept", "fan", "freezer", "fan×T_above_wb"]
for l, c in zip(labels, coeffs):
    print(f"  {l}: {c:.6f}")

# Fan effect = β1 + β3·T_above_wb
# Crossover (fan effect = 0): T_above_wb = -β1/β3
if coeffs[3] != 0:
    crossover = -coeffs[1] / coeffs[3]
    print(f"\nFan crossover point: T_above_wb = {crossover:.2f}°C")
else:
    crossover = None

# --- Binned fan effect analysis ---
bins = np.arange(-6, 8, 0.5)
bin_centers = (bins[:-1] + bins[1:]) / 2
fan_effect_binned = []
fan_effect_err = []

for i in range(len(bins)-1):
    mask = (df["T_above_wb"] >= bins[i]) & (df["T_above_wb"] < bins[i+1])
    subset = df[mask]
    if len(subset) > 20:
        high_fan = subset[subset["fan"] > 150]["dT"]
        low_fan = subset[subset["fan"] < 50]["dT"]
        if len(high_fan) > 5 and len(low_fan) > 5:
            effect = high_fan.mean() - low_fan.mean()
            err = np.sqrt(high_fan.var()/len(high_fan) + low_fan.var()/len(low_fan))
            fan_effect_binned.append(effect)
            fan_effect_err.append(err)
        else:
            fan_effect_binned.append(np.nan)
            fan_effect_err.append(np.nan)
    else:
        fan_effect_binned.append(np.nan)
        fan_effect_err.append(np.nan)

fan_effect_binned = np.array(fan_effect_binned)
fan_effect_err = np.array(fan_effect_err)

# --- Plot ---
plt.style.use('default')
fig, axes = plt.subplots(2, 2, figsize=(16, 12))
fig.suptitle("Wet-Bulb / Fan Deconvolution — 27 Days (Feb 22 – Mar 21)",
             fontsize=14, fontweight='bold', color='black')

# Panel 1: dT vs fan speed, colored by T_above_wb
ax = axes[0, 0]
sc = ax.scatter(df["fan"], df["dT"]*12, c=df["T_above_wb"], cmap='RdYlBu_r',
                s=1, alpha=0.3, vmin=-4, vmax=6)
plt.colorbar(sc, ax=ax, label="T above room WBT (°C)")
ax.axhline(0, color='gray', ls='--', alpha=0.5)
ax.set_xlabel("Fan Speed (PWM)")
ax.set_ylabel("dT/dt (°C/hr)")
ax.set_title("Cooling Rate vs Fan Speed")
ax.set_ylim(-3, 3)

# Panel 2: Fan effect vs T_above_wb (binned)
ax = axes[0, 1]
valid = ~np.isnan(fan_effect_binned)
ax.errorbar(bin_centers[valid], fan_effect_binned[valid]*12,
            yerr=fan_effect_err[valid]*12, fmt='o-', color='#0eb8c0',
            markersize=4, capsize=2, label='Binned fan effect')
# OLS line
x_line = np.linspace(-5, 7, 100)
fan_ols = (coeffs[1] + coeffs[3] * x_line) * 12 * 200
ax.plot(x_line, fan_ols, '--', color='#ff7f0e', label=f'OLS (crossover={crossover:.1f}°C)' if crossover else 'OLS')
ax.axhline(0, color='gray', ls='--', alpha=0.5)
if crossover:
    ax.axvline(crossover, color='red', ls=':', alpha=0.7, label=f'Crossover: {crossover:.1f}°C')
ax.set_xlabel("T above room WBT (°C)")
ax.set_ylabel("Fan effect on dT/dt (°C/hr)")
ax.set_title("Fan Cooling Effectiveness vs WBT Distance")
ax.legend(fontsize=8)
ax.set_xlim(-5, 7)

# Panel 3: T_above_wb daily pattern
ax = axes[1, 0]
df["hour"] = df.index.hour + df.index.minute / 60
hourly_wbt = df.groupby(df.index.hour)["T_above_wb"].agg(["mean", "std"])
ax.fill_between(hourly_wbt.index, hourly_wbt["mean"] - hourly_wbt["std"],
                hourly_wbt["mean"] + hourly_wbt["std"], alpha=0.2, color='#0eb8c0')
ax.plot(hourly_wbt.index, hourly_wbt["mean"], 'o-', color='#0eb8c0', markersize=4)
ax.axhline(0, color='red', ls='--', alpha=0.7, label='WBT boundary')
if crossover:
    ax.axhline(crossover, color='#ff7f0e', ls=':', alpha=0.7, label=f'Fan crossover ({crossover:.1f}°C)')
ax.set_xlabel("Hour of Day")
ax.set_ylabel("T above room WBT (°C)")
ax.set_title("Daily Pattern: Terrarium T vs Room Wet-Bulb")
ax.legend(fontsize=8)
ax.set_xticks(range(0, 24, 3))

# Panel 4: Regression summary
ax = axes[1, 1]
ax.axis('off')
summary = [
    f"OLS Regression: dT/dt = B0 + B1*fan + B2*freezer + B3*fan*T_above_wb",
    f"",
    f"R² = {r2:.4f}    N = {len(df):,}",
    f"",
    f"Coefficients (per 5-min interval):",
    f"  Intercept:        {coeffs[0]:+.6f} C",
    f"  Fan (per PWM):    {coeffs[1]:+.6f} C",
    f"  Freezer (ON):     {coeffs[2]:+.6f} C",
    f"  Fan*T_above_wb:   {coeffs[3]:+.6f} C",
    f"",
    f"Hourly rates (x12):",
    f"  Fan at PWM 200:   {coeffs[1]*200*12:+.3f} C/hr",
    f"  Freezer ON:       {coeffs[2]*12:+.3f} C/hr",
    f"",
]
if crossover is not None:
    summary.append(f"Fan crossover: T_above_wb = {crossover:.2f} C")
    summary.append(f"  Fans counterproductive below {crossover:.1f} C above room WBT")
    cross_hour = hourly_wbt[hourly_wbt["mean"] < crossover].index
    if len(cross_hour) > 0:
        summary.append(f"  Typical crossover hours: {cross_hour.min():02d}:00-{cross_hour.max():02d}:00")

summary.append(f"\nRoom WBT: mean={df['room_wbt'].mean():.1f} C, range={df['room_wbt'].min():.1f}-{df['room_wbt'].max():.1f} C")

ax.text(0.05, 0.95, '\n'.join(summary), transform=ax.transAxes,
        fontsize=10, verticalalignment='top', fontfamily='monospace',
        color='black', bbox=dict(boxstyle='round', facecolor='#f0f0f5', alpha=0.8))

plt.tight_layout()
import os as _os
outpath = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "wetbulb_27day.pdf")
plt.savefig(outpath, bbox_inches='tight')
print(f"\nSaved: wetbulb_27day.png")
