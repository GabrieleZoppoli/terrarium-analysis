"""Road 2 — gray-box thermal system identification from natural night freezer cycles.

Discretised first-order lumped model (Δt = 60 s), fit by OLS on night rows
(lights off → no LED heat load):

    T[k+1] - T[k] = a·(Troom[k] - T[k]) + b·u_frz[k] + c

Anchor-free dynamics fall straight out of the coefficients:
    τ_passive = Δt / a            (= C/U, the RC time constant)
    ΔT_max    = -(b + c) / a      (steady freezer-on depression below room)

Scale is then set by the two independent bottom-ups (Road 1):
    C_fit  = U_physics · τ        (anchor on leak geometry)
    U_fit  = C_physics / τ        (anchor on mass census)
    Q      = (-b/Δt) · C          → COP = Q / P_elec

Night-block bootstrap gives CIs (60 s differences are autocorrelated, so OLS SEs lie).
"""
import numpy as np
import pandas as pd

import terrarium_data as td
import thermal_mass

DT = 60.0  # s


def _night_blocks(df):
    """Contiguous runs of night (lights-off), no >120 s gap, T+Troom+frz present, mist off."""
    ok = (td.night_mask(df) & df["T"].notna() & df["Troom"].notna()
          & df["frz"].notna() & (~df["gap"]) & (df["mist"].fillna(0) < 0.5))
    blocks = []
    cur = []
    idx = df.index
    for i in range(len(df)):
        if ok.iloc[i]:
            if cur and (idx[i] - idx[cur[-1]]).total_seconds() > 120:
                blocks.append(cur); cur = []
            cur.append(i)
        else:
            if cur:
                blocks.append(cur); cur = []
    if cur:
        blocks.append(cur)
    return [b for b in blocks if len(b) >= 5]


def _design(df, block):
    """Build (X, y) of consecutive 60 s steps within one block."""
    sub = df.iloc[block]
    T = sub["T"].values
    Tr = sub["Troom"].values
    fz = (sub["frz"].values > 0.5).astype(float)
    dT = np.diff(T)
    X = np.column_stack([(Tr[:-1] - T[:-1]), fz[:-1], np.ones(len(dT))])
    return X, dT


def fit(df):
    blocks = _night_blocks(df)
    Xs, ys = [], []
    for b in blocks:
        X, y = _design(df, b)
        Xs.append(X); ys.append(y)
    X = np.vstack(Xs); y = np.concatenate(ys)
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    a, b, c = coef
    resid = y - X @ coef
    return {"a": a, "b": b, "c": c, "n": len(y), "nblocks": len(blocks),
            "rmse": float(np.sqrt(np.mean(resid**2))),
            "tau_min": DT / a / 60.0, "dTmax": -(b + c) / a,
            "blocks": blocks}


def _derive(a, b, c, C_phys, U_phys):
    tau = DT / a                      # s
    C_fit = U_phys * tau / 1000.0     # kJ/K  (leak-anchored: W/K · s = J/K → /1000)
    U_fit_W = C_phys * 1000.0 / tau   # W/K   (mass-anchored: kJ/K·1000 / s = W/K)
    Q_massanchor = (-b / DT) * C_phys * 1000.0   # W   (C in kJ/K → ×1000 J)
    Q_leakanchor = (-b / DT) * C_fit * 1000.0
    return {"tau_s": tau, "C_fit_kJK": C_fit, "U_fit_W": U_fit_W,
            "Q_massanchor_W": Q_massanchor, "Q_leakanchor_W": Q_leakanchor}


def simulate(df, block, a, b, c):
    """Free-run the fitted model through a block using measured room+freezer; return
    (times, T_measured, T_model)."""
    sub = df.iloc[block]
    T = sub["T"].values
    Tr = sub["Troom"].values
    fz = (sub["frz"].values > 0.5).astype(float)
    Tm = np.empty(len(T)); Tm[0] = T[0]
    for k in range(len(T) - 1):
        Tm[k + 1] = Tm[k] + a * (Tr[k] - Tm[k]) + b * fz[k] + c
    return sub.index, T, Tm


def night_power(df):
    """Compressor electrical draw at night: ON minus OFF baseline (mist excluded)."""
    n = td.night_mask(df) & df["P"].notna() & (df["mist"].fillna(0) < 0.5)
    on = df[n & (df["frz"] > 0.5)]["P"]
    off = df[n & (df["frz"] < 0.5)]["P"]
    return {"P_on": on.mean(), "P_off": off.mean(), "P_comp": on.mean() - off.mean(),
            "n_on": len(on), "n_off": len(off)}


def bootstrap(df, fitres, C_phys, U_phys, P_comp, nboot=400, seed=12345):
    rng = np.random.default_rng(seed)
    blocks = fitres["blocks"]
    Xs, ys = [], []
    for b in blocks:
        X, y = _design(df, b)
        Xs.append(X); ys.append(y)
    keys = ["tau_min", "dTmax", "C_fit_kJK", "U_fit_W", "COP"]
    acc = {k: [] for k in keys}
    for _ in range(nboot):
        pick = rng.integers(0, len(blocks), len(blocks))
        X = np.vstack([Xs[i] for i in pick]); y = np.concatenate([ys[i] for i in pick])
        try:
            coef, *_ = np.linalg.lstsq(X, y, rcond=None)
        except Exception:
            continue
        a, b, c = coef
        if a <= 0:
            continue
        d = _derive(a, b, c, C_phys, U_phys)
        acc["tau_min"].append(DT / a / 60.0)
        acc["dTmax"].append(-(b + c) / a)
        acc["C_fit_kJK"].append(d["C_fit_kJK"])
        acc["U_fit_W"].append(d["U_fit_W"])
        acc["COP"].append(d["Q_leakanchor_W"] / P_comp if P_comp else np.nan)
    return {k: (np.percentile(v, 2.5), np.percentile(v, 50), np.percentile(v, 97.5))
            for k, v in acc.items() if v}


def main():
    cen = thermal_mass.census()
    C_phys, U_phys = cen["C_total"], cen["U_total"]
    print(f"Road 1 anchors: C_physics = {C_phys:.0f} kJ/K (band {cen['C_lo']:.0f}-{cen['C_hi']:.0f}), "
          f"U_physics = {U_phys:.1f} W/K\n")

    cols = {"T": "local_temperature", "Troom": "room_temperature",
            "frz": "freezer_status", "light": "light_status",
            "P": "power_consumption", "mist": "mister_status"}
    may = td.build_grid("2026-05-11T22:00:00Z", "2026-06-01T22:00:00Z", cols=cols)
    rec = td.build_grid("2026-06-17T00:00:00Z", None, cols=cols)

    for name, df in [("MAY", may), ("RECENT", rec)]:
        f = fit(df)
        d = _derive(f["a"], f["b"], f["c"], C_phys, U_phys)
        pw = night_power(df)
        cop = d["Q_leakanchor_W"] / pw["P_comp"] if pw["P_comp"] else float("nan")
        print(f"===== {name}: {f['nblocks']} night blocks, {f['n']} steps, fit RMSE {1000*f['rmse']:.1f} mK =====")
        print(f"  a={f['a']:.5f}  b={f['b']:.5f}  c={f['c']:.5f}")
        print(f"  τ_passive (C/U)     = {f['tau_min']:.1f} min")
        print(f"  ΔT_max (depression) = {f['dTmax']:.1f} °C below room")
        print(f"  C_fit  (leak-anchored U_phys·τ)  = {d['C_fit_kJK']:.0f} kJ/K   (vs C_physics {C_phys:.0f})")
        print(f"  U_fit  (mass-anchored C_phys/τ)  = {d['U_fit_W']:.1f} W/K    (vs U_physics {U_phys:.1f})")
        print(f"  Q_cool = {d['Q_leakanchor_W']:.0f} W (leak-anchor) / {d['Q_massanchor_W']:.0f} W (mass-anchor)")
        print(f"  P_comp = {pw['P_comp']:.0f} W  (ON {pw['P_on']:.0f} − OFF {pw['P_off']:.0f})  → COP ≈ {cop:.2f}")
        if name == "MAY":
            ci = bootstrap(df, f, C_phys, U_phys, pw["P_comp"])
            print("  --- night-block bootstrap 95% CI ---")
            for k in ["tau_min", "dTmax", "C_fit_kJK", "U_fit_W", "COP"]:
                if k in ci:
                    lo, md, hi = ci[k]
                    print(f"    {k:10s}: {md:.2f}  [{lo:.2f}, {hi:.2f}]")
        print()


if __name__ == "__main__":
    main()
