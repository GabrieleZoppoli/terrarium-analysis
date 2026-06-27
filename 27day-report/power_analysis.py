#!/usr/bin/env python3
"""Power consumption analysis on 27 days of clean data (Feb 22 - Mar 21 2026)."""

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
df_power = query(f'SELECT mean("value") FROM "power_consumption" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(none)')
df_light = query(f'SELECT last("value") FROM "light_status" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(previous)')
df_freezer = query(f'SELECT last("value") FROM "freezer_status" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(previous)')
df_mister = query(f'SELECT last("value") FROM "mister_status" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(1m) fill(previous)')

for name, d in [("power", df_power), ("light", df_light), ("freezer", df_freezer), ("mister", df_mister)]:
    print(f"  {name}: {len(d)} rows")

common = df_power.index
for d in [df_light, df_freezer, df_mister]:
    common = common.intersection(d.index)

df = pd.DataFrame(index=common)
df["power"] = df_power.loc[common, "mean"].astype(float)
df["light"] = df_light.loc[common, "last"].astype(float)
df["freezer"] = df_freezer.loc[common, "last"].astype(float)
df["mister"] = df_mister.loc[common, "last"].astype(float)
df.dropna(inplace=True)

df.index = df.index.tz_convert("Europe/Rome")
# Exclude outlier days
OUTLIER_DAYS = {"2026-02-26", "2026-02-27", "2026-02-28", "2026-03-04"}
date_str = df.index.strftime("%Y-%m-%d")
mask = ~pd.Series(date_str, index=df.index).isin(OUTLIER_DAYS)
removed = (~mask).sum()
df = df[mask]
print(f"  Excluded {removed} rows from outlier days")
df["hour"] = df.index.hour
df["date"] = df.index.date
print(f"Analysis rows: {len(df)}")

# --- Equipment state analysis ---
df["state"] = "baseline"
df.loc[df["light"] > 0, "state"] = "lights_only"
df.loc[(df["light"] > 0) & (df["freezer"] > 0), "state"] = "lights+freezer"
df.loc[(df["light"] == 0) & (df["freezer"] > 0), "state"] = "freezer_only"
mister_on = df["mister"] > 0
if mister_on.any():
    df.loc[mister_on, "state"] = df.loc[mister_on, "state"] + "+mister"

state_power = df.groupby("state")["power"].agg(["mean", "std", "count"])
state_power = state_power.sort_values("mean")
print("\nPower by equipment state:")
print(state_power.to_string())

# --- Daily energy ---
daily = df.groupby("date").agg(
    mean_power=("power", "mean"),
    max_power=("power", "max"),
    light_hrs=("light", lambda x: x.sum() / 60),
    freezer_hrs=("freezer", lambda x: x.sum() / 60),
    mister_mins=("mister", "sum"),
).reset_index()
daily["kwh"] = daily["mean_power"] / 1000 * 24

total_kwh = daily["kwh"].sum()
total_days = len(daily)
cost_per_kwh = 0.25
total_cost = total_kwh * cost_per_kwh
monthly_cost = total_cost / total_days * 30

print(f"\nEnergy Summary:")
print(f"  Total: {total_kwh:.1f} kWh over {total_days} days")
print(f"  Daily mean: {total_kwh/total_days:.2f} kWh")
print(f"  Mean power: {df['power'].mean():.0f}W")
print(f"  Est. monthly cost: EUR {monthly_cost:.2f}")

# --- Component power estimates via regression ---
from numpy.linalg import lstsq
X = np.column_stack([
    np.ones(len(df)),
    df["light"].values,
    df["freezer"].values,
    df["mister"].values,
])
y = df["power"].values
coeffs, _, _, _ = lstsq(X, y, rcond=None)
print(f"\nPower decomposition (OLS):")
print(f"  Baseline: {coeffs[0]:.0f}W")
print(f"  Lights: +{coeffs[1]:.0f}W")
print(f"  Freezer: +{coeffs[2]:.0f}W")
print(f"  Mister: +{coeffs[3]:.0f}W")

# --- Hourly profile ---
hourly = df.groupby("hour").agg(
    mean_power=("power", "mean"),
    std_power=("power", "std"),
    light_pct=("light", "mean"),
    freezer_pct=("freezer", "mean"),
)
hourly["light_pct"] *= 100
hourly["freezer_pct"] *= 100

# --- Plot ---
plt.style.use('default')
fig, axes = plt.subplots(2, 2, figsize=(16, 12))
fig.suptitle("Power Consumption Analysis — 27 Days (Feb 22 – Mar 21)",
             fontsize=14, fontweight='bold', color='black')

# Panel 1: Daily energy
ax = axes[0, 0]
dates = pd.to_datetime(daily["date"])
ax.bar(dates, daily["kwh"], color='#d62728', alpha=0.7)
ax.axhline(daily["kwh"].mean(), color='#ff7f0e', ls='--', label=f'Mean: {daily["kwh"].mean():.2f} kWh/day')
ax.set_ylabel("Energy (kWh)")
ax.set_title("Daily Energy Consumption")
ax.tick_params(axis='x', rotation=45)
ax.legend(fontsize=9)

# Panel 2: Hourly power profile
ax = axes[0, 1]
ax2 = ax.twinx()
ax.fill_between(hourly.index, hourly["mean_power"] - hourly["std_power"],
                hourly["mean_power"] + hourly["std_power"], alpha=0.2, color='#d62728')
ax.plot(hourly.index, hourly["mean_power"], 'o-', color='#d62728', markersize=4, label='Power (W)')
ax2.plot(hourly.index, hourly["light_pct"], 's--', color='#e6e600', markersize=3, label='Lights %')
ax2.plot(hourly.index, hourly["freezer_pct"], 'v--', color='#0eb8c0', markersize=3, label='Freezer %')
ax.set_xlabel("Hour of Day")
ax.set_ylabel("Power (W)", color='#d62728')
ax2.set_ylabel("Equipment Duty (%)")
ax.set_title("Hourly Power Profile")
ax.set_xticks(range(0, 24, 3))
lines1, labels1 = ax.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax.legend(lines1 + lines2, labels1 + labels2, loc='upper right', fontsize=8)

# Panel 3: Power by equipment state
ax = axes[1, 0]
states_sorted = state_power.index.tolist()
state_data = [df[df["state"] == s]["power"].values for s in states_sorted]
valid_states = [(s, d) for s, d in zip(states_sorted, state_data) if len(d) > 30]
if valid_states:
    labels_s, data_s = zip(*valid_states)
    bp = ax.boxplot(data_s, labels=[s.replace("_", "\n").replace("+", "\n+") for s in labels_s],
                    patch_artist=True, showfliers=False)
    colors = ['#555555', '#e6e600', '#0eb8c0', '#2ca02c', '#ff7f0e', '#d62728', '#9467bd']
    for i, patch in enumerate(bp['boxes']):
        patch.set_facecolor(colors[i % len(colors)])
        patch.set_alpha(0.7)
    ax.set_ylabel("Power (W)")
    ax.set_title("Power by Equipment State")
    ax.tick_params(axis='x', rotation=30)

# Panel 4: Summary
ax = axes[1, 1]
ax.axis('off')

baseline_kwh = coeffs[0] / 1000 * 24 * total_days
light_kwh = coeffs[1] / 1000 * daily["light_hrs"].sum()
freezer_kwh = coeffs[2] / 1000 * daily["freezer_hrs"].sum()
mister_kwh = coeffs[3] / 1000 * daily["mister_mins"].sum() / 60

shares = [max(0, baseline_kwh), max(0, light_kwh), max(0, freezer_kwh), max(0, mister_kwh)]
share_labels = ['Baseline', 'Lights', 'Freezer', 'Mister']
share_colors = ['#555555', '#e6e600', '#0eb8c0', '#2ca02c']

valid_shares = [(s, l, c) for s, l, c in zip(shares, share_labels, share_colors) if s > 0]
if valid_shares:
    s_vals, s_labels, s_colors = zip(*valid_shares)
    ax_inset = fig.add_axes([0.55, 0.05, 0.18, 0.18])
    ax_inset.pie(s_vals, labels=s_labels, colors=s_colors, autopct='%1.0f%%',
                 textprops={'fontsize': 8, 'color': 'white'})
    ax_inset.set_title("Energy Share", fontsize=9, color='black')

summary = (
    f"Power Consumption Summary\n"
    f"{'='*35}\n"
    f"Period: {total_days} days\n"
    f"Total energy: {total_kwh:.1f} kWh\n"
    f"Daily mean: {total_kwh/total_days:.2f} kWh\n"
    f"Mean power: {df['power'].mean():.0f}W\n"
    f"Peak power: {df['power'].max():.0f}W\n"
    f"\nComponent decomposition (OLS):\n"
    f"  Baseline:  {coeffs[0]:>5.0f}W\n"
    f"  Lights:   +{coeffs[1]:>5.0f}W\n"
    f"  Freezer:  +{coeffs[2]:>5.0f}W\n"
    f"  Mister:   +{coeffs[3]:>5.0f}W\n"
    f"\nDaily operating hours:\n"
    f"  Lights:  {daily['light_hrs'].mean():.1f}h\n"
    f"  Freezer: {daily['freezer_hrs'].mean():.1f}h\n"
    f"  Mister:  {daily['mister_mins'].mean():.0f} min\n"
    f"\nEst. cost (EUR {cost_per_kwh}/kWh):\n"
    f"  Monthly: EUR {monthly_cost:.2f}\n"
    f"  Annual:  EUR {monthly_cost*12:.2f}"
)
ax.text(0.05, 0.95, summary, transform=ax.transAxes, fontsize=10,
        verticalalignment='top', fontfamily='monospace', color='black',
        bbox=dict(boxstyle='round', facecolor='#f0f0f5', alpha=0.8))

plt.tight_layout()
import os
outpath = os.path.join(os.path.dirname(os.path.abspath(__file__)), "power_analysis.pdf")
plt.savefig(outpath, bbox_inches='tight')
print(f"\nSaved: power_analysis.png")
