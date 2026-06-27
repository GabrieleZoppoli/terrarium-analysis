#!/usr/bin/env python3
"""Morning A/B Experiment — Causal Analysis.

Three complementary approaches:
  1. Randomization inference (Fisher exact test for small n)
  2. Bayesian posterior (grid approximation, no PyMC needed)
  3. IV/2SLS (treatment assignment as instrument for fan speed)

Plus: penalized regression with covariates (Ridge/Lasso with LOO-CV).

Usage:
  python3 morning_ab_analysis.py          # uses current data
  python3 morning_ab_analysis.py --days 20  # override minimum days
"""

import sys, os, json, warnings
import urllib.request, urllib.parse
import numpy as np
import pandas as pd
from datetime import datetime, timezone, timedelta
from scipy import stats
from sklearn.linear_model import Ridge, Lasso, RidgeCV
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings('ignore')

sys.path.insert(0, os.path.dirname(__file__))
from common import query, wet_bulb

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

CET = timezone(timedelta(hours=2))

# ---------- config ----------
EXP_START = "2026-03-24T02:00:00Z"
# End: now or override
EXP_END = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

MORNING_START_HOUR = 4
MORNING_END_HOUR = 13
EXCESS_THRESHOLD = 0  # integrate all positive excess

# ---------- data ----------
print("Fetching experiment data...")
print(f"  Period: {EXP_START[:10]} to {EXP_END[:10]}")

series_spec = {
    "exp":     f'SELECT last("value") FROM "morning_experiment" WHERE time >= \'{EXP_START}\' AND time < \'{EXP_END}\' GROUP BY time(5m) fill(none)',
    "humi":    f'SELECT mean("value") FROM "local_humidity" WHERE time >= \'{EXP_START}\' AND time < \'{EXP_END}\' GROUP BY time(5m) fill(none)',
    "target":  f'SELECT mean("value") FROM "target_humidity_computed" WHERE time >= \'{EXP_START}\' AND time < \'{EXP_END}\' GROUP BY time(5m) fill(none)',
    "fan":     f'SELECT mean("value") FROM "fan_speed" WHERE time >= \'{EXP_START}\' AND time < \'{EXP_END}\' GROUP BY time(5m) fill(none)',
    "temp":    f'SELECT mean("value") FROM "local_temperature" WHERE time >= \'{EXP_START}\' AND time < \'{EXP_END}\' GROUP BY time(5m) fill(none)',
    "room_t":  f'SELECT mean("value") FROM "room_temperature" WHERE time >= \'{EXP_START}\' AND time < \'{EXP_END}\' GROUP BY time(5m) fill(none)',
    "room_h":  f'SELECT mean("value") FROM "room_humidity" WHERE time >= \'{EXP_START}\' AND time < \'{EXP_END}\' GROUP BY time(5m) fill(none)',
    "freezer": f'SELECT last("value") FROM "freezer_status" WHERE time >= \'{EXP_START}\' AND time < \'{EXP_END}\' GROUP BY time(5m) fill(previous)',
}

dfs = {}
for name, q in series_spec.items():
    dfs[name] = query(q)
    print(f"  {name}: {len(dfs[name])} rows")

# Align
common = dfs["humi"].index
for d in dfs.values():
    common = common.intersection(d.index)

df = pd.DataFrame(index=common)
for name in dfs:
    col = list(dfs[name].columns)[0]
    df[name] = dfs[name].loc[common, col].astype(float)
df.dropna(subset=["humi", "target", "exp"], inplace=True)
df.index = df.index.tz_convert("Europe/Rome")

# Derived
df["excess"] = df["humi"] - df["target"]
df["hour"] = df.index.hour + df.index.minute / 60
df["date"] = df.index.strftime("%Y-%m-%d")
df["room_wbt"] = wet_bulb(df["room_t"], df["room_h"])

# Morning window only
df_morn = df[(df["hour"] >= MORNING_START_HOUR) & (df["hour"] < MORNING_END_HOUR)].copy()

# Determine treatment per day (max experiment value during morning)
day_treatment = df_morn.groupby("date")["exp"].max()
day_treatment = day_treatment[day_treatment > 0]  # exclude days with no experiment
treatment_map = {d: int(v) for d, v in day_treatment.items()}

df_morn = df_morn[df_morn["date"].isin(treatment_map)]
df_morn["treatment"] = df_morn["date"].map(treatment_map)
df_morn["is_A"] = (df_morn["treatment"] == 1).astype(int)

# ---------- daily aggregates ----------
daily = df_morn.groupby("date").agg(
    is_A=("is_A", "first"),
    treatment=("treatment", "first"),
    integrated_excess=("excess", lambda x: np.sum(np.maximum(0, x)) * 5 / 60),
    peak_excess=("excess", "max"),
    mean_excess=("excess", "mean"),
    mean_fan=("fan", "mean"),
    mean_temp=("temp", "mean"),
    mean_room_t=("room_t", "mean"),
    mean_room_h=("room_h", "mean"),
    mean_room_wbt=("room_wbt", "mean"),
    mean_freezer=("freezer", "mean"),
    n_obs=("excess", "count"),
).reset_index()

n_A = int(daily["is_A"].sum())
n_B = len(daily) - n_A
n_total = len(daily)

print(f"\nDays: {n_total} total ({n_A} A, {n_B} B)")

# =====================================================================
# 1. RANDOMIZATION INFERENCE (Fisher Exact / Permutation Test)
# =====================================================================
print("\n" + "=" * 70)
print("1. RANDOMIZATION INFERENCE (Fisher Exact Test)")
print("=" * 70)
print("   H₀: Treatment has no effect (sharp null)")
print("   Test statistic: difference in means (A - B)")
print("   Reference distribution: all possible treatment assignments")

y = daily["integrated_excess"].values
z = daily["is_A"].values

# Observed test statistic
obs_diff = np.mean(y[z == 1]) - np.mean(y[z == 0])

# Exact permutation: enumerate all (n choose n_A) assignments
from itertools import combinations

n = len(y)
indices = list(range(n))
all_diffs = []
for combo in combinations(indices, n_A):
    z_perm = np.zeros(n, dtype=int)
    z_perm[list(combo)] = 1
    diff = np.mean(y[z_perm == 1]) - np.mean(y[z_perm == 0])
    all_diffs.append(diff)

all_diffs = np.array(all_diffs)
n_perms = len(all_diffs)

# Two-sided p-value
p_two_sided = np.mean(np.abs(all_diffs) >= np.abs(obs_diff))
# One-sided (A < B, which is what we hope)
p_one_sided = np.mean(all_diffs <= obs_diff)

print(f"\n  Observed Δ(A-B): {obs_diff:+.1f} %-hours")
print(f"  Permutations: {n_perms} (exact, {n} choose {n_A})")
print(f"  p-value (two-sided): {p_two_sided:.3f}")
print(f"  p-value (one-sided, A < B): {p_one_sided:.3f}")

# Also for peak excess
obs_peak_diff = np.mean(daily.loc[daily["is_A"] == 1, "peak_excess"].values) - \
                np.mean(daily.loc[daily["is_A"] == 0, "peak_excess"].values)
peak_diffs = []
peak_y = daily["peak_excess"].values
for combo in combinations(indices, n_A):
    z_perm = np.zeros(n, dtype=int)
    z_perm[list(combo)] = 1
    diff = np.mean(peak_y[z_perm == 1]) - np.mean(peak_y[z_perm == 0])
    peak_diffs.append(diff)
peak_diffs = np.array(peak_diffs)
p_peak = np.mean(np.abs(peak_diffs) >= np.abs(obs_peak_diff))

print(f"\n  Peak excess Δ(A-B): {obs_peak_diff:+.1f} %RH")
print(f"  p-value (two-sided): {p_peak:.3f}")

# Confidence interval via Hodges-Lehmann
# For each possible assignment, the difference gives a distribution
ci_lower = np.percentile(all_diffs, 2.5)
ci_upper = np.percentile(all_diffs, 97.5)
print(f"\n  95% randomization interval: [{ci_lower:+.1f}, {ci_upper:+.1f}] %-hours")
print(f"  (Our observed {obs_diff:+.1f} {'is' if abs(obs_diff) > max(abs(ci_lower), abs(ci_upper))*0.8 else 'is NOT'} near the tail)")

# =====================================================================
# 2. BAYESIAN POSTERIOR (Grid Approximation)
# =====================================================================
print("\n" + "=" * 70)
print("2. BAYESIAN POSTERIOR (Normal-Normal conjugate model)")
print("=" * 70)
print("   Model: excess_i = μ + τ·A_i + ε_i,  ε ~ N(0, σ²)")
print("   Priors: τ ~ N(0, 30²), σ ~ HalfCauchy(0, 30)")

a_vals = daily.loc[daily["is_A"] == 1, "integrated_excess"].values
b_vals = daily.loc[daily["is_A"] == 0, "integrated_excess"].values

# Grid approximation over treatment effect τ and pooled σ
tau_grid = np.linspace(-80, 80, 400)
sigma_grid = np.linspace(1, 80, 100)

# Prior on τ: N(0, 30²) — weakly informative, allows large effects
tau_prior = stats.norm.pdf(tau_grid, 0, 30)

# Marginal posterior of τ (integrating out σ)
log_posterior_tau = np.zeros_like(tau_grid)

for i, tau in enumerate(tau_grid):
    # Likelihood for each σ
    log_lik_sigma = np.zeros_like(sigma_grid)
    for j, sigma in enumerate(sigma_grid):
        ll_a = np.sum(stats.norm.logpdf(a_vals, loc=np.mean(b_vals) + tau, scale=sigma))
        ll_b = np.sum(stats.norm.logpdf(b_vals, loc=np.mean(b_vals), scale=sigma))
        # Half-Cauchy prior on σ
        log_prior_sigma = stats.halfcauchy.logpdf(sigma, scale=30)
        log_lik_sigma[j] = ll_a + ll_b + log_prior_sigma

    # Marginalise σ via log-sum-exp
    max_ll = np.max(log_lik_sigma)
    log_posterior_tau[i] = max_ll + np.log(np.sum(np.exp(log_lik_sigma - max_ll)))

# Add τ prior
log_posterior_tau += np.log(tau_prior + 1e-300)

# Normalise
log_posterior_tau -= np.max(log_posterior_tau)
posterior_tau = np.exp(log_posterior_tau)
posterior_tau /= np.trapezoid(posterior_tau, tau_grid)

# Summary statistics
post_mean = np.trapezoid(tau_grid * posterior_tau, tau_grid)
post_var = np.trapezoid((tau_grid - post_mean)**2 * posterior_tau, tau_grid)
post_sd = np.sqrt(post_var)

# Credible interval (HPD approximation via quantiles)
cdf = np.cumsum(posterior_tau) * (tau_grid[1] - tau_grid[0])
cdf /= cdf[-1]
ci_2_5 = tau_grid[np.searchsorted(cdf, 0.025)]
ci_25 = tau_grid[np.searchsorted(cdf, 0.25)]
ci_50 = tau_grid[np.searchsorted(cdf, 0.50)]
ci_75 = tau_grid[np.searchsorted(cdf, 0.75)]
ci_97_5 = tau_grid[np.searchsorted(cdf, 0.975)]

# Probability that treatment A reduces excess
prob_A_better = np.trapezoid(posterior_tau[tau_grid < 0], tau_grid[tau_grid < 0])
# Probability of practically meaningful effect (> 5 %-hours reduction)
prob_A_meaningful = np.trapezoid(posterior_tau[tau_grid < -5], tau_grid[tau_grid < -5])

print(f"\n  Posterior mean (τ):   {post_mean:+.1f} %-hours")
print(f"  Posterior SD:         {post_sd:.1f} %-hours")
print(f"  Posterior median:     {ci_50:+.1f} %-hours")
print(f"  50% CI:  [{ci_25:+.1f}, {ci_75:+.1f}]")
print(f"  95% CI:  [{ci_2_5:+.1f}, {ci_97_5:+.1f}]")
print(f"\n  P(τ < 0) = {prob_A_better:.1%}  — probability A reduces excess")
print(f"  P(τ < -5) = {prob_A_meaningful:.1%}  — probability of >5 %-hours reduction")
print(f"  P(τ > 0) = {1 - prob_A_better:.1%}  — probability B is better")

# =====================================================================
# 3. IV/2SLS (Treatment as instrument for fan speed)
# =====================================================================
print("\n" + "=" * 70)
print("3. IV/2SLS (Treatment assignment → Fan speed → Humidity excess)")
print("=" * 70)
print("   Instrument: treatment assignment (exogenous, random)")
print("   Endogenous: mean morning fan speed")
print("   Outcome: integrated humidity excess")

try:
    from linearmodels.iv import IV2SLS

    # Daily level IV
    daily["const"] = 1
    iv_model = IV2SLS(
        dependent=daily["integrated_excess"],
        exog=daily[["const"]],
        endog=daily[["mean_fan"]],
        instruments=daily[["is_A"]]
    )
    iv_result = iv_model.fit(cov_type="unadjusted")

    print(f"\n  First stage: fan_speed = α + γ·treatment + ε")
    # Manual first stage for diagnostics
    X_fs = np.column_stack([np.ones(n_total), daily["is_A"].values])
    beta_fs = np.linalg.lstsq(X_fs, daily["mean_fan"].values, rcond=None)[0]
    y_hat = X_fs @ beta_fs
    ss_res = np.sum((daily["mean_fan"].values - y_hat) ** 2)
    ss_tot = np.sum((daily["mean_fan"].values - np.mean(daily["mean_fan"].values)) ** 2)
    r2_fs = 1 - ss_res / ss_tot

    # F-statistic for first stage
    n_fs = len(daily)
    k_fs = 1  # one instrument
    f_stat = (r2_fs / k_fs) / ((1 - r2_fs) / (n_fs - k_fs - 1)) if r2_fs < 1 else float('inf')

    print(f"    γ (treatment → fan): {beta_fs[1]:+.1f} PWM")
    print(f"    R² (first stage): {r2_fs:.3f}")
    print(f"    F-statistic: {f_stat:.1f} {'(strong ≥ 10)' if f_stat >= 10 else '(WEAK < 10)'}")

    print(f"\n  Second stage: excess = β₀ + β₁·fan_speed_hat + ε")
    print(f"    β₁ (causal effect of +1 PWM): {iv_result.params['mean_fan']:+.3f} %-hours")
    print(f"    SE: {iv_result.std_errors['mean_fan']:.3f}")
    print(f"    95% CI: [{iv_result.conf_int().loc['mean_fan','lower']:+.3f}, {iv_result.conf_int().loc['mean_fan','upper']:+.3f}]")
    print(f"\n    → Effect of +100 PWM: {iv_result.params['mean_fan'] * 100:+.1f} %-hours")

except Exception as e:
    print(f"\n  IV/2SLS failed: {e}")
    print("  (May need more data for reliable IV estimates)")

# =====================================================================
# 4. PENALIZED REGRESSION (Ridge/Lasso with covariates)
# =====================================================================
print("\n" + "=" * 70)
print("4. PENALIZED REGRESSION (Ridge/Lasso, LOO-CV)")
print("=" * 70)

covariates = ["mean_room_t", "mean_room_h", "mean_room_wbt", "mean_freezer"]
X_raw = np.column_stack([daily["is_A"].values] + [daily[c].values for c in covariates])

scaler = StandardScaler()
X_cov_scaled = scaler.fit_transform(X_raw[:, 1:])
X_scaled = np.column_stack([X_raw[:, 0], X_cov_scaled])
y_pen = daily["integrated_excess"].values

# Ridge LOO-CV
alphas = np.logspace(-2, 4, 100)
best_score = -1e9
best_alpha = None
for alpha in alphas:
    preds = []
    for i in range(len(y_pen)):
        X_tr = np.delete(X_scaled, i, axis=0)
        y_tr = np.delete(y_pen, i)
        m = Ridge(alpha=alpha, fit_intercept=True).fit(X_tr, y_tr)
        preds.append(m.predict(X_scaled[i:i+1])[0])
    loo_r2 = 1 - np.mean((np.array(preds) - y_pen)**2) / np.var(y_pen)
    if loo_r2 > best_score:
        best_score = loo_r2
        best_alpha = alpha

ridge = Ridge(alpha=best_alpha, fit_intercept=True).fit(X_scaled, y_pen)
print(f"\n  Ridge (alpha={best_alpha:.1f}, LOO-CV R²={best_score:.3f}):")
print(f"    Treatment A: {ridge.coef_[0]:+.1f} %-hours")
for i, c in enumerate(covariates):
    print(f"    {c:18s}: {ridge.coef_[i+1]:+.1f} (standardized)")

# Lasso LOO-CV
best_lasso_score = -1e9
best_lasso_alpha = None
for alpha in np.logspace(-2, 2, 100):
    preds = []
    for i in range(len(y_pen)):
        X_tr = np.delete(X_scaled, i, axis=0)
        y_tr = np.delete(y_pen, i)
        m = Lasso(alpha=alpha, fit_intercept=True, max_iter=10000).fit(X_tr, y_tr)
        preds.append(m.predict(X_scaled[i:i+1])[0])
    loo_r2 = 1 - np.mean((np.array(preds) - y_pen)**2) / np.var(y_pen)
    if loo_r2 > best_lasso_score:
        best_lasso_score = loo_r2
        best_lasso_alpha = alpha

lasso = Lasso(alpha=best_lasso_alpha, fit_intercept=True, max_iter=10000).fit(X_scaled, y_pen)
print(f"\n  Lasso (alpha={best_lasso_alpha:.3f}, LOO-CV R²={best_lasso_score:.3f}):")
print(f"    Treatment A: {lasso.coef_[0]:+.1f} %-hours")
selected = []
for i, c in enumerate(covariates):
    status = "SELECTED" if abs(lasso.coef_[i+1]) > 0.01 else "dropped"
    if abs(lasso.coef_[i+1]) > 0.01:
        selected.append(c)
    print(f"    {c:18s}: {lasso.coef_[i+1]:+.1f} ({status})")
print(f"  Variables selected by Lasso: {selected if selected else 'none'}")

# =====================================================================
# 5. BALANCE & DIAGNOSTICS
# =====================================================================
print("\n" + "=" * 70)
print("5. BALANCE CHECK & DIAGNOSTICS")
print("=" * 70)

for cov in ["mean_room_t", "mean_room_h", "mean_room_wbt", "mean_freezer", "mean_temp"]:
    a_m = daily.loc[daily["is_A"] == 1, cov].mean()
    b_m = daily.loc[daily["is_A"] == 0, cov].mean()
    pooled_sd = daily[cov].std()
    smd = (a_m - b_m) / pooled_sd if pooled_sd > 0 else 0
    print(f"  {cov:18s}: A={a_m:.1f}, B={b_m:.1f}, SMD={smd:+.2f} {'⚠' if abs(smd) > 0.25 else '✓'}")

print(f"\n  (SMD < 0.25 = good balance)")

# =====================================================================
# PLOT
# =====================================================================
plt.style.use('default')
fig = plt.figure(figsize=(16, 14))
fig.suptitle(f"Morning A/B Experiment — Causal Analysis ({n_total} days: {n_A}A + {n_B}B)",
             fontsize=14, fontweight='bold')
gs = fig.add_gridspec(3, 2, hspace=0.4, wspace=0.3)

# Panel 1: Hourly humidity excess profiles A vs B
ax = fig.add_subplot(gs[0, 0])
for trt, label, color in [(1, "A (blast 255)", "#e32400"), (0, "B (gentle 75)", "#0056d6")]:
    sub = df_morn[df_morn["is_A"] == trt]
    hourly = sub.groupby(sub.index.hour)["excess"].agg(["mean", "std"])
    ax.fill_between(hourly.index, hourly["mean"] - hourly["std"],
                    hourly["mean"] + hourly["std"], alpha=0.15, color=color)
    ax.plot(hourly.index, hourly["mean"], 'o-', color=color, markersize=4, label=label)
ax.axhline(0, color='gray', ls=':', alpha=0.5)
ax.axhline(3, color='green', ls='--', alpha=0.5, label='Experiment exit (3%)')
ax.set_xlabel("Hour (CET)")
ax.set_ylabel("Humidity Excess (%RH)")
ax.set_title("Morning Humidity Excess by Treatment")
ax.legend(fontsize=8)
ax.set_xticks(range(4, 14))

# Panel 2: Randomization distribution
ax = fig.add_subplot(gs[0, 1])
ax.hist(all_diffs, bins=min(50, n_perms // 2), color='#cccccc', edgecolor='gray', alpha=0.7,
        label='Permutation distribution')
ax.axvline(obs_diff, color='#e32400', lw=2, ls='-', label=f'Observed Δ = {obs_diff:+.1f}')
ax.axvline(0, color='black', ls=':', alpha=0.5)
ax.set_xlabel("Δ(A-B) integrated excess (%-hours)")
ax.set_ylabel("Count")
ax.set_title(f"Randomization Inference (p = {p_two_sided:.3f} two-sided)")
ax.legend(fontsize=8)

# Panel 3: Bayesian posterior
ax = fig.add_subplot(gs[1, 0])
ax.plot(tau_grid, posterior_tau, color='#0056d6', lw=2)
ax.fill_between(tau_grid[tau_grid < 0], posterior_tau[tau_grid < 0],
                alpha=0.3, color='#2ca02c', label=f'P(A better) = {prob_A_better:.0%}')
ax.fill_between(tau_grid[tau_grid >= 0], posterior_tau[tau_grid >= 0],
                alpha=0.3, color='#e32400', label=f'P(B better) = {1-prob_A_better:.0%}')
ax.axvline(post_mean, color='black', ls='--', alpha=0.7, label=f'Mean = {post_mean:+.1f}')
ax.axvline(ci_2_5, color='gray', ls=':', alpha=0.5)
ax.axvline(ci_97_5, color='gray', ls=':', alpha=0.5, label=f'95% CI [{ci_2_5:+.0f}, {ci_97_5:+.0f}]')
ax.set_xlabel("Treatment effect τ (%-hours)")
ax.set_ylabel("Posterior density")
ax.set_title("Bayesian Posterior of Treatment Effect")
ax.legend(fontsize=7)

# Panel 4: Daily integrated excess by treatment
ax = fig.add_subplot(gs[1, 1])
a_daily = daily.loc[daily["is_A"] == 1, "integrated_excess"].values
b_daily = daily.loc[daily["is_A"] == 0, "integrated_excess"].values
positions = [1, 2]
bp = ax.boxplot([a_daily, b_daily], positions=positions, widths=0.5,
                patch_artist=True, showmeans=True)
bp['boxes'][0].set_facecolor('#e32400')
bp['boxes'][0].set_alpha(0.3)
bp['boxes'][1].set_facecolor('#0056d6')
bp['boxes'][1].set_alpha(0.3)
# Jitter individual points
for i, (vals, pos) in enumerate(zip([a_daily, b_daily], positions)):
    jitter = np.random.uniform(-0.1, 0.1, len(vals))
    color = '#e32400' if i == 0 else '#0056d6'
    ax.scatter(np.full_like(vals, pos) + jitter, vals, color=color, alpha=0.7, s=30, zorder=5)
ax.set_xticks(positions)
ax.set_xticklabels([f'A (blast)\nn={n_A}', f'B (gentle)\nn={n_B}'])
ax.set_ylabel("Integrated Excess (%-hours)")
ax.set_title("Per-Day Integrated Excess")

# Panel 5: Fan speed profiles A vs B
ax = fig.add_subplot(gs[2, 0])
for trt, label, color in [(1, "A (blast 255)", "#e32400"), (0, "B (gentle 75)", "#0056d6")]:
    sub = df_morn[df_morn["is_A"] == trt]
    hourly = sub.groupby(sub.index.hour)["fan"].agg(["mean", "std"])
    ax.fill_between(hourly.index, hourly["mean"] - hourly["std"],
                    hourly["mean"] + hourly["std"], alpha=0.15, color=color)
    ax.plot(hourly.index, hourly["mean"], 'o-', color=color, markersize=4, label=label)
ax.set_xlabel("Hour (CET)")
ax.set_ylabel("Fan Speed (PWM)")
ax.set_title("Fan Speed by Treatment (first stage)")
ax.legend(fontsize=8)
ax.set_xticks(range(4, 14))

# Panel 6: Summary table
ax = fig.add_subplot(gs[2, 1])
ax.axis('off')
lines = [
    f"Morning A/B Experiment Summary",
    f"{'='*42}",
    f"",
    f"Days: {n_total} ({n_A} A + {n_B} B)",
    f"Period: {daily['date'].iloc[0]} to {daily['date'].iloc[-1]}",
    f"",
    f"Integrated excess (04:00-13:00):",
    f"  A (blast 255): {np.mean(a_daily):.1f} ± {np.std(a_daily):.1f}",
    f"  B (gentle 75): {np.mean(b_daily):.1f} ± {np.std(b_daily):.1f}",
    f"  Δ(A-B): {obs_diff:+.1f} %-hours",
    f"",
    f"Randomization test:",
    f"  p = {p_two_sided:.3f} (two-sided)",
    f"  p = {p_one_sided:.3f} (one-sided, A<B)",
    f"",
    f"Bayesian posterior:",
    f"  τ = {post_mean:+.1f} ± {post_sd:.1f} %-hours",
    f"  95% CI: [{ci_2_5:+.0f}, {ci_97_5:+.0f}]",
    f"  P(A better) = {prob_A_better:.0%}",
    f"  P(|τ| > 5) = {prob_A_meaningful:.0%}",
]

ax.text(0.05, 0.95, '\n'.join(lines), transform=ax.transAxes,
        fontsize=10, va='top', fontfamily='monospace',
        bbox=dict(boxstyle='round', facecolor='#f0f0f5', alpha=0.9))

plt.tight_layout()
outpath = os.path.join(os.path.dirname(os.path.abspath(__file__)), "morning_ab_analysis.pdf")
plt.savefig(outpath, bbox_inches='tight')
print(f"\nSaved: {outpath}")