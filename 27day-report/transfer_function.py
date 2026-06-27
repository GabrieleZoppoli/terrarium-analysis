#!/usr/bin/env python3
"""Transfer function / cross-correlation analysis of terrarium tracking.

Characterizes the terrarium as a low-pass filter: measures how well it tracks
target changes at different frequencies. Estimates thermal time constant and
formal tracking delay via cross-correlation.
"""

import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from common import query, exclude_outliers, START, END

import numpy as np
import pandas as pd
from scipy import signal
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
print(f"Analysis rows: {len(df)}")

# Sampling: 5-min intervals
dt = 5  # minutes
fs = 1 / (dt * 60)  # Hz


# ---------- cross-correlation ----------
def xcorr_normalized(x, y, max_lag_samples):
    """Normalized cross-correlation. Positive lag = y lags x."""
    x_c = x - np.mean(x)
    y_c = y - np.mean(y)
    full_corr = np.correlate(x_c, y_c, mode='full')
    norm = np.sqrt(np.sum(x_c**2) * np.sum(y_c**2))
    full_corr /= norm
    center = len(x_c) - 1
    lags = np.arange(-max_lag_samples, max_lag_samples + 1)
    return lags, full_corr[center + lags[0]: center + lags[-1] + 1]


max_lag_hours = 6
max_lag_samples = int(max_lag_hours * 60 / dt)

print("\nCross-correlation analysis:")
for var, actual, target, unit in [
    ("Temperature", "actual_T", "target_T", "°C"),
    ("Humidity", "actual_H", "target_H", "%"),
]:
    lags, corr = xcorr_normalized(df[target].values, df[actual].values, max_lag_samples)
    lag_minutes = lags * dt
    peak_idx = np.argmax(corr)
    peak_lag_min = lag_minutes[peak_idx]
    peak_corr = corr[peak_idx]
    print(f"  {var}: peak r={peak_corr:.4f} at lag={peak_lag_min:+.0f} min ({peak_lag_min/60:+.1f} hr)")


# ---------- spectral transfer function (Bode plot) ----------
def transfer_function(target_signal, actual_signal, fs, nperseg=None):
    """Estimate frequency response H(f) = S_xy(f) / S_xx(f)."""
    if nperseg is None:
        nperseg = min(len(target_signal) // 4, 2048)

    f, Pxx = signal.welch(target_signal, fs=fs, nperseg=nperseg)
    f, Pyy = signal.welch(actual_signal, fs=fs, nperseg=nperseg)
    f, Pxy = signal.csd(target_signal, actual_signal, fs=fs, nperseg=nperseg)

    H = Pxy / Pxx  # complex transfer function
    magnitude = np.abs(H)
    phase = np.angle(H)
    coherence = np.abs(Pxy)**2 / (Pxx * Pyy)

    return f, magnitude, phase, coherence


# Compute for both variables
nperseg = 576  # 2 days in 5-min samples
results = {}
for var, actual, target in [
    ("Temperature", "actual_T", "target_T"),
    ("Humidity", "actual_H", "target_H"),
]:
    x = df[target].values - np.mean(df[target].values)
    y = df[actual].values - np.mean(df[actual].values)
    f, mag, phase, coh = transfer_function(x, y, fs, nperseg=nperseg)
    results[var] = {"f": f, "mag": mag, "phase": phase, "coherence": coh}


# ---------- estimate time constant ----------
# For a first-order low-pass filter: |H(f)| = 1 / sqrt(1 + (2*pi*f*tau)^2)
# At the -3dB point: |H| = 0.707, f_3dB = 1/(2*pi*tau)
# We can estimate tau from the frequency where |H| drops to 0.5

print("\nTransfer function analysis:")
for var in ["Temperature", "Humidity"]:
    r = results[var]
    f = r["f"]
    mag = r["mag"]
    coh = r["coherence"]

    # Focus on well-resolved frequencies (coherence > 0.3)
    good = coh > 0.3

    # Find -3dB frequency (|H| ≈ 0.707)
    # Use magnitude at 24h harmonic as reference (should be close to 1)
    f_24h = 1 / (24 * 3600)
    idx_24h = np.argmin(np.abs(f - f_24h))
    mag_ref = mag[idx_24h]

    # Find where magnitude drops to 50% of 24h reference
    half_mag = mag_ref * 0.5
    crossings = np.where((mag[:-1] >= half_mag) & (mag[1:] < half_mag))[0]

    period_24h = 1 / f_24h if f_24h > 0 else float('inf')
    print(f"\n  {var}:")
    print(f"    |H| at 24h: {mag[idx_24h]:.3f}")

    # Gain at key harmonics
    for period_hr in [24, 12, 8, 6, 4]:
        f_target = 1 / (period_hr * 3600)
        idx = np.argmin(np.abs(f - f_target))
        print(f"    |H| at {period_hr}h: {mag[idx]:.3f} (coherence={coh[idx]:.3f})")

    if len(crossings) > 0:
        f_half = f[crossings[0]]
        tau_sec = 1 / (2 * np.pi * f_half)
        tau_min = tau_sec / 60
        print(f"    -6dB frequency: {f_half*3600:.4f} cycles/hr")
        print(f"    Estimated time constant: {tau_min:.0f} min ({tau_min/60:.1f} hr)")


# ---------- step response estimation ----------
# Estimate from the average morning transition (target step at ~07:00)
print("\nStep response (morning transition 05:00-12:00):")
for var, actual, target, unit in [
    ("Temperature", "actual_T", "target_T", "°C"),
    ("Humidity", "actual_H", "target_H", "%"),
]:
    # Extract morning windows (05:00-12:00 CET)
    morning_mask = (df.index.hour >= 5) & (df.index.hour < 12)
    morning = df[morning_mask].copy()
    morning["minute_of_day"] = morning.index.hour * 60 + morning.index.minute

    # Average by minute-of-day
    avg = morning.groupby("minute_of_day")[[actual, target]].mean()

    # Normalize: step starts at 05:00 value, ends at 12:00 value
    target_start = avg[target].iloc[0]
    target_end = avg[target].iloc[-1]
    actual_start = avg[actual].iloc[0]
    actual_end = avg[actual].iloc[-1]
    step_size = target_end - target_start

    if abs(step_size) > 0.5:
        # Find time to reach 63.2% of final value (1 time constant)
        target_63 = actual_start + 0.632 * (actual_end - actual_start)
        crossed = avg[actual].values
        if step_size > 0:
            cross_idx = np.where(crossed >= target_63)[0]
        else:
            cross_idx = np.where(crossed <= target_63)[0]

        if len(cross_idx) > 0:
            t63_min = avg.index[cross_idx[0]] - avg.index[0]
            print(f"  {var}: step={step_size:+.1f}{unit}, 63% response at +{t63_min} min ({t63_min/60:.1f} hr)")
        else:
            print(f"  {var}: step={step_size:+.1f}{unit}, 63% not reached in window")
    else:
        print(f"  {var}: step too small ({step_size:.2f})")


# ---------- plot ----------
plt.style.use('default')
fig = plt.figure(figsize=(16, 14))
fig.suptitle("Transfer Function & Cross-Correlation — Terrarium Tracking (23 clean days)",
             fontsize=14, fontweight='bold')

gs = fig.add_gridspec(3, 2, hspace=0.4, wspace=0.3)

# Top row: cross-correlation
for col, (var, actual, target, unit) in enumerate([
    ("Temperature", "actual_T", "target_T", "°C"),
    ("Humidity", "actual_H", "target_H", "%"),
]):
    ax = fig.add_subplot(gs[0, col])
    lags, corr = xcorr_normalized(df[target].values, df[actual].values, max_lag_samples)
    lag_hours = lags * dt / 60

    ax.plot(lag_hours, corr, '-', color='#0056d6', lw=1.5)
    peak_idx = np.argmax(corr)
    peak_lag_hr = lag_hours[peak_idx]
    peak_corr_val = corr[peak_idx]
    ax.axvline(peak_lag_hr, color='#e32400', ls='--', alpha=0.7)
    ax.annotate(f'Peak: r={peak_corr_val:.3f}\nLag: {peak_lag_hr:+.1f}h',
                xy=(peak_lag_hr, peak_corr_val), xytext=(peak_lag_hr + 1, peak_corr_val - 0.05),
                fontsize=9, arrowprops=dict(arrowstyle='->', color='#e32400'))
    ax.axvline(0, color='gray', ls=':', alpha=0.5)
    ax.set_xlabel("Lag (hours, positive = actual lags target)")
    ax.set_ylabel("Cross-correlation")
    ax.set_title(f"{var}: Cross-Correlation")
    ax.set_xlim(-max_lag_hours, max_lag_hours)

# Middle row: Bode magnitude plot
for col, (var, color) in enumerate([("Temperature", '#0056d6'), ("Humidity", '#2ca02c')]):
    ax = fig.add_subplot(gs[1, col])
    r = results[var]
    f = r["f"]
    mag = r["mag"]
    coh = r["coherence"]

    # Convert frequency to period in hours
    with np.errstate(divide='ignore'):
        period_hr = 1 / (f * 3600)

    # Only plot periods from 2h to 48h with decent coherence
    mask = (period_hr >= 2) & (period_hr <= 48) & (f > 0)
    ax.semilogx(period_hr[mask], mag[mask], '-', color=color, lw=1.5, label='|H(f)|')

    # Mark key harmonics
    for period, label in [(24, '24h'), (12, '12h'), (8, '8h'), (6, '6h'), (4, '4h')]:
        idx = np.argmin(np.abs(period_hr - period))
        ax.plot(period, mag[idx], 'o', color='#e32400', markersize=6, zorder=5)
        ax.annotate(f'{label}\n|H|={mag[idx]:.2f}', xy=(period, mag[idx]),
                   xytext=(5, 10), textcoords='offset points', fontsize=7)

    ax.axhline(1.0, color='gray', ls=':', alpha=0.5, label='Unity gain')
    ax.axhline(0.707, color='#ff7f0e', ls='--', alpha=0.5, label='-3dB')
    ax.set_xlabel("Period (hours)")
    ax.set_ylabel("Gain |H(f)|")
    ax.set_title(f"{var}: Frequency Response (Bode Magnitude)")
    ax.legend(fontsize=7)
    ax.invert_xaxis()

# Bottom row: average morning step response
for col, (var, actual, target, unit, color) in enumerate([
    ("Temperature", "actual_T", "target_T", "°C", '#0056d6'),
    ("Humidity", "actual_H", "target_H", "%", '#2ca02c'),
]):
    ax = fig.add_subplot(gs[2, col])

    morning_mask = (df.index.hour >= 4) & (df.index.hour < 14)
    morning = df[morning_mask].copy()
    morning["minute_of_day"] = morning.index.hour * 60 + morning.index.minute

    avg = morning.groupby("minute_of_day")[[actual, target]].agg(['mean', 'std'])
    t_min = avg.index.values
    t_hr = t_min / 60

    act_mean = avg[(actual, 'mean')].values
    act_std = avg[(actual, 'std')].values
    tgt_mean = avg[(target, 'mean')].values

    ax.fill_between(t_hr, act_mean - act_std, act_mean + act_std, alpha=0.15, color=color)
    ax.plot(t_hr, act_mean, '-', color=color, lw=2, label='Actual (mean±σ)')
    ax.plot(t_hr, tgt_mean, '--', color='#e32400', lw=2, label='Target')

    # Mark the tracking error
    ax.fill_between(t_hr, act_mean, tgt_mean, alpha=0.1, color='#ff7f0e',
                    label='Tracking error')

    ax.set_xlabel("Time (CET)")
    ax.set_ylabel(f"{var} ({unit})")
    ax.set_title(f"{var}: Average Morning Step Response (04:00-14:00)")
    ax.legend(fontsize=8)
    ax.set_xticks(range(4, 15))
    ax.set_xticklabels([f"{h:02d}:00" for h in range(4, 15)], rotation=45)

plt.tight_layout()
outpath = os.path.join(os.path.dirname(os.path.abspath(__file__)), "transfer_function.pdf")
plt.savefig(outpath, bbox_inches='tight')
print(f"\nSaved: {outpath}")
