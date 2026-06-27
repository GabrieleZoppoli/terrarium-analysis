#!/usr/bin/env python3
"""Morning A/B Experiment — Interim report after 2026-04-15 fix.

Only includes days where the PWM forcing fix (2026-04-15) was active.
Reports per-day morning humidity excess 04:00–13:00 CEST, fan PWM
actually observed during the treatment window, and a back-of-envelope
comparison of A vs B means with a reproducibility-randomization p-value.
"""

import sys
import os
import urllib.parse
import urllib.request
import json
from datetime import datetime, timezone, timedelta

import numpy as np

CET = timezone(timedelta(hours=2))
EXP_START = datetime(2026, 4, 15, 2, 0, tzinfo=timezone.utc)  # 04:00 CEST on 2026-04-15
EXP_END = datetime.now(timezone.utc)
DB = "highland"
INFLUX = "http://localhost:8086/query"

MORNING_START_H = 4
MORNING_END_H = 13


def query(q):
    params = {"db": DB, "q": q}
    url = f"{INFLUX}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=10) as r:
        js = json.load(r)
    series = js["results"][0].get("series", [])
    if not series:
        return [], []
    rows = series[0]["values"]
    times = [datetime.fromisoformat(r[0].replace("Z", "+00:00")) for r in rows]
    vals = [r[1] for r in rows]
    return times, vals


def fetch_morning(measurement, day_utc_04_start, agg="mean"):
    start = day_utc_04_start
    end = start + timedelta(hours=MORNING_END_H - MORNING_START_H)
    fn = "mean" if agg == "mean" else "last"
    q = (
        f'SELECT {fn}("value") FROM "{measurement}" '
        f'WHERE time >= \'{start.isoformat().replace("+00:00","Z")}\' '
        f'AND time < \'{end.isoformat().replace("+00:00","Z")}\' '
        f'GROUP BY time(5m) fill(none)'
    )
    return query(q)


def integrate_excess(times, humi, target):
    """∫ max(0, humi - target) dt, in %RH·hours."""
    if not times or not humi:
        return float("nan")
    # align lengths; both come from same 5m grid but target can have more
    n = min(len(times), len(humi), len(target))
    if n < 2:
        return float("nan")
    total = 0.0
    for i in range(n - 1):
        if humi[i] is None or target[i] is None:
            continue
        dt_h = (times[i + 1] - times[i]).total_seconds() / 3600.0
        excess = max(0.0, humi[i] - target[i])
        total += excess * dt_h
    return total


def main():
    print(f"Morning A/B interim report — {EXP_START.date()} → {EXP_END.date()}")
    print(f"(post-fix data only; fix landed 2026-04-15)")
    print()

    # Iterate each day since EXP_START, compute metrics for the 04:00–13:00 CEST window.
    results = []
    day_utc = EXP_START.replace(hour=2, minute=0, second=0, microsecond=0)
    while day_utc < EXP_END:
        local_date = (day_utc + timedelta(hours=2)).date()
        doy = local_date.timetuple().tm_yday
        treatment = "A (255)" if doy % 2 == 0 else "B (75)"

        t_h, humi = fetch_morning("local_humidity", day_utc)
        t_g, targ = fetch_morning("target_humidity_computed", day_utc)
        t_f, fan = fetch_morning("fan_speed", day_utc)
        t_e, exp = fetch_morning("morning_experiment", day_utc, agg="last")

        if not humi or not targ:
            print(f"  {local_date}  DoY {doy}  {treatment:8s}  no data yet")
            day_utc += timedelta(days=1)
            continue

        # Align target to humi grid
        targ_by_t = dict(zip(t_g, targ))
        targ_aligned = [targ_by_t.get(t) for t in t_h]
        excess = integrate_excess(t_h, humi, targ_aligned)

        fan_vals = [v for v in fan if v is not None]
        fan_mean = float(np.mean(fan_vals)) if fan_vals else float("nan")

        exp_vals = [v for v in exp if v is not None]
        any_active = int(max(exp_vals)) if exp_vals else 0
        active_frac = sum(1 for v in exp_vals if v) / max(1, len(exp_vals))

        coverage_h = (t_h[-1] - t_h[0]).total_seconds() / 3600.0 if len(t_h) > 1 else 0.0

        results.append({
            "date": local_date,
            "doy": doy,
            "treatment": treatment,
            "excess_pct_h": excess,
            "fan_mean_pwm": fan_mean,
            "active_frac": active_frac,
            "coverage_h": coverage_h,
        })

        print(
            f"  {local_date}  DoY {doy}  {treatment:8s}  "
            f"excess={excess:6.2f} %·h  fan⟨⟩={fan_mean:6.1f} PWM  "
            f"coverage={coverage_h:.1f}h  expActive={active_frac:.0%}"
        )

        day_utc += timedelta(days=1)

    if not results:
        print("No post-fix data yet.")
        return

    # Separate A and B — only days with ≥7h coverage, excess not NaN, experiment active.
    complete = [r for r in results if r["coverage_h"] >= 7.0 and not np.isnan(r["excess_pct_h"])]
    A = [r for r in complete if r["doy"] % 2 == 0]
    B = [r for r in complete if r["doy"] % 2 == 1]

    print()
    print(f"Complete days (≥7h coverage): A={len(A)}, B={len(B)}")

    if A and B:
        aA = np.array([r["excess_pct_h"] for r in A])
        aB = np.array([r["excess_pct_h"] for r in B])
        print(f"  A (blast 255): mean {aA.mean():.2f} ± {aA.std(ddof=1) if len(aA)>1 else 0:.2f} %·h  (n={len(aA)})")
        print(f"  B (gentle 75): mean {aB.mean():.2f} ± {aB.std(ddof=1) if len(aB)>1 else 0:.2f} %·h  (n={len(aB)})")
        diff = aA.mean() - aB.mean()
        print(f"  diff (A − B):  {diff:+.2f} %·h   (positive = blast WORSE)")

        # Fisher-style randomization p-value — all 2^(n_A+n_B) label swaps
        all_vals = np.concatenate([aA, aB])
        n_tot = len(all_vals)
        n_A = len(aA)
        from itertools import combinations
        obs_diff = diff
        count = 0
        total = 0
        for idx in combinations(range(n_tot), n_A):
            mask = np.zeros(n_tot, bool)
            mask[list(idx)] = True
            d = all_vals[mask].mean() - all_vals[~mask].mean()
            total += 1
            if abs(d) >= abs(obs_diff):
                count += 1
        p = count / total
        print(f"  randomization p (two-sided, exact): {p:.3f}   "
              f"[{count}/{total} permutations ≥ |obs|]")
    else:
        print("  Not enough complete days in both arms yet.")

    # Data-quality check: did the fix actually force the fan?
    print()
    print("Fan PWM observed during experiment window (sanity check on forcing):")
    for r in results:
        if r["active_frac"] > 0 and not np.isnan(r["fan_mean_pwm"]):
            expected = 255 if r["treatment"].startswith("A") else 75
            delta = abs(r["fan_mean_pwm"] - expected)
            flag = "✓" if delta < 40 else "✗ (not forcing?)"
            print(f"  {r['date']}  expected≈{expected}  observed={r['fan_mean_pwm']:.0f}  {flag}")


if __name__ == "__main__":
    main()
