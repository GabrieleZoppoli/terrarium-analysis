#!/usr/bin/env python3
"""Circadian-stratified WBT regression.

Instead of one pooled OLS, fits separate fan-effectiveness models for different
circadian phases to deconfound the fan effect from the diurnal cycle.

Phases:
  1. Night       00:00-04:00  (fans OFF, passive cooling)
  2. Morning     04:00-08:00  (morning blast, terrarium warming)
  3. Late morning 08:00-12:00 (warmup continues, fan PID active)
  4. Afternoon   12:00-17:00  (peak temperature, highest T_above_wb)
  5. Evening     17:00-20:00  (cooling begins, fans still running)
  6. Night onset 20:00-00:00  (gate active, fans blocked)
"""

import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from common import query, exclude_outliers, wet_bulb, START, END

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

# ---------- data ----------
print("Fetching data...")
queries = {
    "temp":    f'SELECT mean("value") FROM "local_temperature" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)',
    "humi":    f'SELECT mean("value") FROM "local_humidity" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)',
    "fan":     f'SELECT mean("value") FROM "fan_speed" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)',
    "freezer": f'SELECT last("value") FROM "freezer_status" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(previous)',
    "room_t":  f'SELECT mean("value") FROM "room_temperature" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)',
    "room_h":  f'SELECT mean("value") FROM "room_humidity" WHERE time >= \'{START}\' AND time < \'{END}\' GROUP BY time(5m) fill(none)',
}

dfs = {}
for name, q in queries.items():
    dfs[name] = query(q)
    print(f"  {name}: {len(dfs[name])} rows")

common = dfs["temp"].index
for d in dfs.values():
    common = common.intersection(d.index)

df = pd.DataFrame(index=common)
for name in dfs:
    col = list(dfs[name].columns)[0]
    df[name] = dfs[name].loc[common, col].astype(float)
df.dropna(inplace=True)
df.index = df.index.tz_convert("Europe/Rome")
df = exclude_outliers(df)

# Derived
df["room_wbt"] = wet_bulb(df["room_t"], df["room_h"])
df["T_above_wb"] = df["temp"] - df["room_wbt"]
df["dT"] = df["temp"].diff() * 12  # °C/hr (5-min intervals → ×12)
df["dH"] = df["humi"].diff() * 12  # %/hr
df["hour"] = df.index.hour + df.index.minute / 60
df.dropna(inplace=True)

print(f"Analysis rows: {len(df)}")

# ---------- circadian phases ----------
phases = {
    "Night (00-04)":        (0, 4),
    "Morning blast (04-08)": (4, 8),
    "Late morning (08-12)":  (8, 12),
    "Afternoon (12-17)":    (12, 17),
    "Evening (17-20)":      (17, 20),
    "Night onset (20-00)":  (20, 24),
}


def ols_regression(X, y):
    """OLS with intercept. Returns coefficients and R²."""
    X_aug = np.column_stack([np.ones(len(X)), X])
    beta, residuals, _, _ = np.linalg.lstsq(X_aug, y, rcond=None)
    y_pred = X_aug @ beta
    ss_res = np.sum((y - y_pred)**2)
    ss_tot = np.sum((y - np.mean(y))**2)
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0
    return beta, r2


# ---------- stratified temperature regression ----------
# Model: dT/dt = β0 + β1·fan + β2·freezer + β3·fan×T_above_wb + ε
print("\n" + "="*70)
print("STRATIFIED TEMPERATURE REGRESSION BY CIRCADIAN PHASE")
print("dT/dt = β0 + β1·fan + β2·freezer + β3·fan×T_above_wb")
print("="*70)

phase_results_T = {}
for phase_name, (h_start, h_end) in phases.items():
    if h_end > h_start:
        mask = (df["hour"] >= h_start) & (df["hour"] < h_end)
    else:
        mask = (df["hour"] >= h_start) | (df["hour"] < h_end)

    sub = df[mask]
    if len(sub) < 50:
        print(f"\n  {phase_name}: too few samples ({len(sub)})")
        continue

    X = np.column_stack([
        sub["fan"].values,
        sub["freezer"].values,
        sub["fan"].values * sub["T_above_wb"].values,
    ])
    y = sub["dT"].values
    beta, r2 = ols_regression(X, y)

    # Fan crossover: β1 + β3 × T_above_wb = 0 → T_above_wb = -β1/β3
    crossover = -beta[1] / beta[3] if abs(beta[3]) > 1e-10 else float('nan')

    # Fan effect at typical conditions
    mean_fan = sub["fan"].mean()
    mean_T_above = sub["T_above_wb"].mean()
    fan_effect_100 = (beta[1] + beta[3] * mean_T_above) * 100 * 12  # per 100 PWM, °C/hr

    phase_results_T[phase_name] = {
        "n": len(sub), "r2": r2, "beta": beta,
        "crossover": crossover,
        "mean_fan": mean_fan, "mean_T_above": mean_T_above,
        "fan_effect_100": fan_effect_100,
        "mean_freezer_duty": sub["freezer"].mean(),
        "freezer_effect": beta[2] * 12,  # °C/hr when ON
    }

    print(f"\n  {phase_name} (N={len(sub)}, R²={r2:.4f}):")
    print(f"    Mean T_above_wb: {mean_T_above:+.1f}°C, mean fan: {mean_fan:.0f} PWM")
    print(f"    β_fan: {beta[1]*12:+.4f} °C/hr/PWM")
    print(f"    β_freezer: {beta[2]*12:+.3f} °C/hr")
    print(f"    β_fan×Twb: {beta[3]*12:+.6f} °C/hr/PWM/°C")
    print(f"    Fan crossover: T_above_wb = {crossover:+.1f}°C")
    print(f"    Fan effect at 100 PWM (at mean Twb): {fan_effect_100:+.2f} °C/hr")
    print(f"    Freezer effect: {beta[2]*12:+.2f} °C/hr")


# ---------- stratified humidity regression ----------
# Model: dH/dt = β0 + β1·fan + β2·freezer + β3·fan×T_above_wb + ε
print("\n" + "="*70)
print("STRATIFIED HUMIDITY REGRESSION BY CIRCADIAN PHASE")
print("dH/dt = β0 + β1·fan + β2·freezer + β3·fan×T_above_wb")
print("="*70)

phase_results_H = {}
for phase_name, (h_start, h_end) in phases.items():
    if h_end > h_start:
        mask = (df["hour"] >= h_start) & (df["hour"] < h_end)
    else:
        mask = (df["hour"] >= h_start) | (df["hour"] < h_end)

    sub = df[mask]
    if len(sub) < 50:
        continue

    X = np.column_stack([
        sub["fan"].values,
        sub["freezer"].values,
        sub["fan"].values * sub["T_above_wb"].values,
    ])
    y = sub["dH"].values
    beta, r2 = ols_regression(X, y)

    mean_fan = sub["fan"].mean()
    mean_T_above = sub["T_above_wb"].mean()
    fan_effect_100 = (beta[1] + beta[3] * mean_T_above) * 100 * 12

    phase_results_H[phase_name] = {
        "n": len(sub), "r2": r2, "beta": beta,
        "mean_fan": mean_fan, "mean_T_above": mean_T_above,
        "fan_effect_100": fan_effect_100,
    }

    print(f"\n  {phase_name} (N={len(sub)}, R²={r2:.4f}):")
    print(f"    β_fan: {beta[1]*12:+.4f} %/hr/PWM")
    print(f"    β_freezer: {beta[2]*12:+.3f} %/hr")
    print(f"    Fan effect at 100 PWM: {fan_effect_100:+.2f} %RH/hr (humidity reduction)")


# ---------- plot ----------
plt.style.use('default')
fig, axes = plt.subplots(2, 2, figsize=(16, 12))
fig.suptitle("Circadian-Stratified Fan Effectiveness (23 clean days)",
             fontsize=14, fontweight='bold')

# Panel 1: Fan temperature effect by phase
ax = axes[0, 0]
phase_names = list(phase_results_T.keys())
fan_effects_T = [phase_results_T[p]["fan_effect_100"] for p in phase_names]
crossovers = [phase_results_T[p]["crossover"] for p in phase_names]
colors_T = ['#e32400' if e > 0 else '#0056d6' for e in fan_effects_T]

bars = ax.barh(range(len(phase_names)), fan_effects_T, color=colors_T, alpha=0.7)
ax.axvline(0, color='black', ls='-', alpha=0.3)
ax.set_yticks(range(len(phase_names)))
ax.set_yticklabels(phase_names, fontsize=9)
ax.set_xlabel("Fan temperature effect at 100 PWM (°C/hr)")
ax.set_title("Fan Effect on Temperature by Phase")

for i, (effect, xover) in enumerate(zip(fan_effects_T, crossovers)):
    label = f'{effect:+.2f}°C/hr'
    if not np.isnan(xover):
        label += f' (xover:{xover:+.0f}°C)'
    ax.text(effect + (0.02 if effect >= 0 else -0.02), i,
            label, va='center', ha='left' if effect >= 0 else 'right', fontsize=7)

# Panel 2: Fan humidity effect by phase
ax = axes[0, 1]
fan_effects_H = [phase_results_H[p]["fan_effect_100"] for p in phase_names if p in phase_results_H]
names_H = [p for p in phase_names if p in phase_results_H]
colors_H = ['#2ca02c' if e < 0 else '#e32400' for e in fan_effects_H]

ax.barh(range(len(names_H)), fan_effects_H, color=colors_H, alpha=0.7)
ax.axvline(0, color='black', ls='-', alpha=0.3)
ax.set_yticks(range(len(names_H)))
ax.set_yticklabels(names_H, fontsize=9)
ax.set_xlabel("Fan humidity effect at 100 PWM (%RH/hr)")
ax.set_title("Fan Effect on Humidity by Phase")

for i, effect in enumerate(fan_effects_H):
    label = f'{effect:+.2f}%/hr'
    ax.text(effect + (0.05 if effect >= 0 else -0.05), i,
            label, va='center', ha='left' if effect >= 0 else 'right', fontsize=7)

# Panel 3: T_above_wb and fan speed by hour (context)
ax = axes[1, 0]
hourly = df.groupby(df.index.hour).agg(
    T_above_wb=("T_above_wb", "mean"),
    T_above_wb_std=("T_above_wb", "std"),
    fan=("fan", "mean"),
)
ax2 = ax.twinx()

ax.fill_between(hourly.index, hourly["T_above_wb"] - hourly["T_above_wb_std"],
                hourly["T_above_wb"] + hourly["T_above_wb_std"], alpha=0.15, color='#0eb8c0')
ax.plot(hourly.index, hourly["T_above_wb"], 'o-', color='#0eb8c0', markersize=4, label='T above WBT')
ax.axhline(0, color='red', ls='--', alpha=0.5, label='WBT boundary')
ax2.plot(hourly.index, hourly["fan"], 's--', color='#0056d6', markersize=3, alpha=0.7, label='Fan speed')

ax.set_xlabel("Hour of Day")
ax.set_ylabel("T above Room WBT (°C)", color='#0eb8c0')
ax2.set_ylabel("Fan Speed (PWM)", color='#0056d6')
ax.set_title("Context: WBT Distance & Fan Speed by Hour")
ax.set_xticks(range(0, 24, 3))
lines1, labels1 = ax.get_legend_handles_labels()
lines2, labels2 = ax2.get_legend_handles_labels()
ax.legend(lines1 + lines2, labels1 + labels2, fontsize=7, loc='upper left')

# Shade phases
phase_colors = ['#cccccc', '#ffe0b0', '#fff5cc', '#e0f0e0', '#d0e0f0', '#cccccc']
for (pname, (h1, h2)), pc in zip(phases.items(), phase_colors):
    if h2 > h1:
        ax.axvspan(h1, h2, alpha=0.15, color=pc)

# Panel 4: Summary table
ax = axes[1, 1]
ax.axis('off')

summary_lines = [
    "Circadian-Stratified Regression Summary",
    "=" * 48, "",
    "Phase               Fan→T      Fan→H     Twb",
    "                   (°C/hr)   (%RH/hr)   (°C)",
    "-" * 48,
]
for pname in phase_names:
    t_eff = phase_results_T[pname]["fan_effect_100"]
    h_eff = phase_results_H.get(pname, {}).get("fan_effect_100", float('nan'))
    twb = phase_results_T[pname]["mean_T_above"]
    t_str = f'{t_eff:+6.2f}'
    h_str = f'{h_eff:+6.2f}' if not np.isnan(h_eff) else '   N/A'
    # Truncate phase name
    short = pname[:20].ljust(20)
    summary_lines.append(f"{short} {t_str}    {h_str}   {twb:+.1f}")

summary_lines.extend([
    "-" * 48, "",
    "Key findings:",
    "  Fans warm terrarium at ALL phases",
    "  Fans reduce humidity at morning+midday",
    "  Fans increase humidity at night",
    "  (exchanging dry room air vs moist terrarium)",
    "",
    "  Temperature cost is the price of",
    "  humidity control — not a design flaw.",
])

ax.text(0.05, 0.95, '\n'.join(summary_lines), transform=ax.transAxes,
        fontsize=9, va='top', fontfamily='monospace',
        bbox=dict(boxstyle='round', facecolor='#f0f0f5', alpha=0.9))

plt.tight_layout()
outpath = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stratified_wbt_regression.pdf")
plt.savefig(outpath, bbox_inches='tight')
print(f"\nSaved: {outpath}")
