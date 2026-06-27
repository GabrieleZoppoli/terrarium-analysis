#!/usr/bin/env python3
"""Cosinor analysis of terrarium circadian rhythms.

Fits single-component (24h) and multi-harmonic (24h + 12h + 8h) cosinor models
to actual and target temperature/humidity. Compares mesor, amplitude, and
acrophase to formally quantify amplitude damping and phase lag.

Reference: Nelson et al. (1979) "Methods for cosinor-rhythmometry"
"""

import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from common import query, exclude_outliers, START, END

import numpy as np
import pandas as pd
from scipy.optimize import least_squares
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

# ---------- data ----------
print("Fetching data...")
measurements = {
    "actual_T":  ('mean', 'local_temperature'),
    "target_T":  ('mean', 'target_temperature_computed'),
    "actual_H":  ('mean', 'local_humidity'),
    "target_H":  ('mean', 'target_humidity_computed'),
}

dfs = {}
for label, (agg, meas) in measurements.items():
    dfs[label] = query(
        f'SELECT {agg}("value") FROM "{meas}" '
        f"WHERE time >= '{START}' AND time < '{END}' "
        f"GROUP BY time(5m) fill(none)"
    )
    print(f"  {label}: {len(dfs[label])} rows")

# Align + exclude outliers
common = dfs["actual_T"].index
for d in dfs.values():
    common = common.intersection(d.index)

df = pd.DataFrame(index=common)
for label in dfs:
    col = "mean" if "mean" in dfs[label].columns else dfs[label].columns[0]
    df[label] = dfs[label].loc[common, col].astype(float)

df.dropna(inplace=True)
df.index = df.index.tz_convert("Europe/Rome")
df = exclude_outliers(df)

# Fractional hour of day (0-24)
df["hour_frac"] = df.index.hour + df.index.minute / 60
print(f"Analysis rows: {len(df)}")


# ---------- cosinor fitting ----------
def cosinor_single(t, M, A, phi):
    """Single-component cosinor: 24h period."""
    return M + A * np.cos(2 * np.pi * t / 24 - phi)


def cosinor_multi(t, params):
    """Multi-harmonic cosinor: 24h + 12h + 8h."""
    M = params[0]
    y = np.full_like(t, M, dtype=float)
    periods = [24, 12, 8]
    for i, tau in enumerate(periods):
        A = params[1 + 2*i]
        phi = params[2 + 2*i]
        y += A * np.cos(2 * np.pi * t / tau - phi)
    return y


def fit_cosinor_single(t, y):
    """Fit single 24h cosinor via linearized least squares."""
    # y = M + beta*cos(wt) + gamma*sin(wt)
    w = 2 * np.pi / 24
    X = np.column_stack([np.ones(len(t)), np.cos(w * t), np.sin(w * t)])
    beta, _, _, _ = np.linalg.lstsq(X, y, rcond=None)
    M = beta[0]
    A = np.sqrt(beta[1]**2 + beta[2]**2)
    phi = np.arctan2(beta[2], beta[1])  # acrophase in radians
    acrophase_hr = (phi / (2 * np.pi) * 24) % 24
    residuals = y - (M + beta[1] * np.cos(w * t) + beta[2] * np.sin(w * t))
    r_squared = 1 - np.var(residuals) / np.var(y)
    return {"mesor": M, "amplitude": A, "acrophase_hr": acrophase_hr,
            "acrophase_rad": phi, "R2": r_squared, "beta": beta}


def fit_cosinor_multi(t, y):
    """Fit 3-harmonic cosinor (24h + 12h + 8h) via linearized LS."""
    periods = [24, 12, 8]
    cols = [np.ones(len(t))]
    for tau in periods:
        w = 2 * np.pi / tau
        cols.append(np.cos(w * t))
        cols.append(np.sin(w * t))
    X = np.column_stack(cols)
    beta, _, _, _ = np.linalg.lstsq(X, y, rcond=None)

    M = beta[0]
    components = []
    for i, tau in enumerate(periods):
        bc = beta[1 + 2*i]
        bs = beta[2 + 2*i]
        A = np.sqrt(bc**2 + bs**2)
        phi_hr = (np.arctan2(bs, bc) / (2 * np.pi) * tau) % tau
        components.append({"period": tau, "amplitude": A, "acrophase_hr": phi_hr})

    y_pred = X @ beta
    residuals = y - y_pred
    r_squared = 1 - np.var(residuals) / np.var(y)
    return {"mesor": M, "components": components, "R2": r_squared,
            "beta": beta, "y_pred": y_pred}


# ---------- fit all ----------
t = df["hour_frac"].values
results_single = {}
results_multi = {}

for label in ["actual_T", "target_T", "actual_H", "target_H"]:
    y = df[label].values
    results_single[label] = fit_cosinor_single(t, y)
    results_multi[label] = fit_cosinor_multi(t, y)


# ---------- print results ----------
print("\n" + "="*70)
print("SINGLE-COMPONENT COSINOR (24h)")
print("="*70)
for label in ["actual_T", "target_T", "actual_H", "target_H"]:
    r = results_single[label]
    unit = "°C" if "T" in label else "%"
    print(f"\n  {label}:")
    print(f"    Mesor:     {r['mesor']:.2f} {unit}")
    print(f"    Amplitude: {r['amplitude']:.2f} {unit}")
    print(f"    Acrophase: {r['acrophase_hr']:.1f}h ({int(r['acrophase_hr'])}:{int((r['acrophase_hr']%1)*60):02d} CET)")
    print(f"    R²:        {r['R2']:.4f}")

# Compare actual vs target
print("\n" + "="*70)
print("AMPLITUDE DAMPING & PHASE LAG")
print("="*70)

for var, actual, target, unit in [
    ("Temperature", "actual_T", "target_T", "°C"),
    ("Humidity", "actual_H", "target_H", "%"),
]:
    ra = results_single[actual]
    rt = results_single[target]
    amp_ratio = ra["amplitude"] / rt["amplitude"] if rt["amplitude"] > 0 else float('nan')
    phase_lag = (rt["acrophase_hr"] - ra["acrophase_hr"]) % 24
    if phase_lag > 12:
        phase_lag -= 24
    print(f"\n  {var}:")
    print(f"    Target amplitude:  {rt['amplitude']:.2f} {unit}")
    print(f"    Actual amplitude:  {ra['amplitude']:.2f} {unit}")
    print(f"    Amplitude ratio:   {amp_ratio:.2f} ({(1-amp_ratio)*100:.0f}% damping)")
    print(f"    Target acrophase:  {rt['acrophase_hr']:.1f}h")
    print(f"    Actual acrophase:  {ra['acrophase_hr']:.1f}h")
    print(f"    Phase lag:         {phase_lag:+.1f}h (actual {'lags' if phase_lag > 0 else 'leads'} target)")

print("\n" + "="*70)
print("MULTI-HARMONIC COSINOR (24h + 12h + 8h)")
print("="*70)
for label in ["actual_T", "target_T", "actual_H", "target_H"]:
    r = results_multi[label]
    unit = "°C" if "T" in label else "%"
    print(f"\n  {label} (R²={r['R2']:.4f}):")
    print(f"    Mesor: {r['mesor']:.2f} {unit}")
    for c in r["components"]:
        print(f"    {c['period']}h: amplitude={c['amplitude']:.2f} {unit}, acrophase={c['acrophase_hr']:.1f}h")


# ---------- plot ----------
plt.style.use('default')
fig, axes = plt.subplots(2, 2, figsize=(16, 12))
fig.suptitle("Cosinor Analysis — Circadian Rhythm Characterization (23 clean days)",
             fontsize=14, fontweight='bold')

hours = np.linspace(0, 24, 289)

for row, (var_name, actual_key, target_key, unit, ylabel) in enumerate([
    ("Temperature", "actual_T", "target_T", "°C", "Temperature (°C)"),
    ("Humidity", "actual_H", "target_H", "%", "Relative Humidity (%)"),
]):
    # Left: data + cosinor fits
    ax = axes[row, 0]

    # Hourly binned actual data (mean ± std)
    hourly_actual = df.groupby(df.index.hour)[actual_key].agg(['mean', 'std'])
    hourly_target = df.groupby(df.index.hour)[target_key].agg(['mean', 'std'])

    ax.fill_between(hourly_actual.index, hourly_actual['mean'] - hourly_actual['std'],
                    hourly_actual['mean'] + hourly_actual['std'], alpha=0.15, color='#0056d6')
    ax.plot(hourly_actual.index, hourly_actual['mean'], 'o', color='#0056d6',
            markersize=4, label='Actual (hourly mean±σ)')
    ax.plot(hourly_target.index, hourly_target['mean'], 's', color='#e32400',
            markersize=3, alpha=0.7, label='Target (hourly mean)')

    # Multi-harmonic cosinor fits
    rm_a = results_multi[actual_key]
    rm_t = results_multi[target_key]

    periods = [24, 12, 8]
    def eval_multi(hrs, beta):
        y = np.full_like(hrs, beta[0])
        for i, tau in enumerate(periods):
            w = 2 * np.pi / tau
            y += beta[1+2*i] * np.cos(w * hrs) + beta[2+2*i] * np.sin(w * hrs)
        return y

    ax.plot(hours, eval_multi(hours, rm_a['beta']), '-', color='#0056d6', lw=2,
            label=f'Cosinor fit (R²={rm_a["R2"]:.3f})')
    ax.plot(hours, eval_multi(hours, rm_t['beta']), '--', color='#e32400', lw=2,
            label=f'Target fit (R²={rm_t["R2"]:.3f})')

    ax.set_xlabel("Hour of Day (CET)")
    ax.set_ylabel(ylabel)
    ax.set_title(f"{var_name}: Data + Multi-Harmonic Cosinor")
    ax.set_xlim(0, 24)
    ax.set_xticks(range(0, 25, 3))
    ax.legend(fontsize=7, loc='best')

    # Right: amplitude spectrum comparison
    ax = axes[row, 1]

    periods_labels = ["24h", "12h", "8h"]
    actual_amps = [c["amplitude"] for c in rm_a["components"]]
    target_amps = [c["amplitude"] for c in rm_t["components"]]

    x_pos = np.arange(len(periods_labels))
    width = 0.35
    ax.bar(x_pos - width/2, target_amps, width, color='#e32400', alpha=0.7, label='Target')
    ax.bar(x_pos + width/2, actual_amps, width, color='#0056d6', alpha=0.7, label='Actual')

    # Annotate damping ratios
    for i in range(len(periods_labels)):
        if target_amps[i] > 0.01:
            ratio = actual_amps[i] / target_amps[i]
            ax.annotate(f'{ratio:.0%}', xy=(x_pos[i] + width/2, actual_amps[i]),
                       xytext=(0, 5), textcoords='offset points', ha='center', fontsize=8)

    ax.set_xticks(x_pos)
    ax.set_xticklabels(periods_labels)
    ax.set_xlabel("Harmonic Period")
    ax.set_ylabel(f"Amplitude ({unit})")
    ax.set_title(f"{var_name}: Harmonic Amplitude (% = damping ratio)")
    ax.legend(fontsize=9)

    # Add phase info as text
    rs_a = results_single[actual_key]
    rs_t = results_single[target_key]
    phase_lag = (rs_t["acrophase_hr"] - rs_a["acrophase_hr"]) % 24
    if phase_lag > 12:
        phase_lag -= 24
    amp_ratio = rs_a["amplitude"] / rs_t["amplitude"]

    info = (f"24h fundamental:\n"
            f"  Target peak: {rs_t['acrophase_hr']:.1f}h\n"
            f"  Actual peak: {rs_a['acrophase_hr']:.1f}h\n"
            f"  Phase lag: {phase_lag:+.1f}h\n"
            f"  Amplitude ratio: {amp_ratio:.0%}")
    ax.text(0.98, 0.98, info, transform=ax.transAxes, fontsize=9,
            va='top', ha='right', fontfamily='monospace',
            bbox=dict(boxstyle='round', facecolor='#f0f0f5', alpha=0.9))

plt.tight_layout()
outpath = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cosinor_analysis.pdf")
plt.savefig(outpath, bbox_inches='tight')
print(f"\nSaved: {outpath}")
