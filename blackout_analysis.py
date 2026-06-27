"""Blackout free-response: weigh the FULL thermal mass from the 2026-06-25 outage.

Everything was off 14:58->18:48 CEST (fans too), so it's a pure passive relaxation
toward room. The logging Pi was also dead, so we have only the two endpoints + a
room trajectory reconstructed from neighbouring clean days. We solve for the
effective leak conductance U that reproduces the observed warming given the
bottom-up full mass C_total, and compare its time constant to the fast night-cycle τ.
"""
import numpy as np
import pandas as pd

import terrarium_data as td
import thermal_mass

# Blackout endpoints (UTC) — from the InfluxDB data vacuum edges.
T_START = pd.Timestamp("2026-06-25T12:58:02Z")
T_END = pd.Timestamp("2026-06-25T16:48:10Z")


def endpoints():
    Tser = td.fetch("local_temperature", "2026-06-25T12:40:00Z", "2026-06-25T17:00:00Z")
    before = Tser[Tser.index <= T_START]
    after = Tser[Tser.index >= T_END]
    return float(before.iloc[-1]), float(after.iloc[0]), Tser


def room_profile_minute_of_day(start, end):
    """Mean room_temperature by minute-of-day over clean neighbouring days."""
    r = td.fetch("room_temperature", start, end)
    if r.empty:
        return None
    mod = r.index.hour * 60 + r.index.minute
    prof = pd.Series(r.values, index=mod).groupby(level=0).mean()
    # smooth (circular-ish) with a rolling window
    prof = prof.reindex(range(1440)).interpolate().rolling(31, min_periods=1, center=True).mean()
    return prof


def integrate(T0, troom_t, U_WK, C_kJK, dt=60.0):
    C_J = C_kJK * 1000.0
    T = T0
    traj = [T]
    for Tr in troom_t:
        T = T + dt * U_WK / C_J * (Tr - T)
        traj.append(T)
    return np.array(traj)


def main():
    cen = thermal_mass.census()
    C_full = cen["C_total"]
    U_geo = cen["U_total"]

    T0, T1, _ = endpoints()
    dur = (T_END - T_START).total_seconds()
    print(f"Blackout: {T_START} → {T_END}  ({dur/3600:.2f} h)")
    print(f"Cabinet: {T0:.2f} → {T1:.2f} °C  (Δ {T1-T0:+.2f})")

    # reconstruct room across the outage from Jun 25's OWN brackets (the room sensor died
    # too, but has data up to 12:57 and from 16:48). Room rose monotonically through this
    # window, so anchor the neighbouring-day diurnal SHAPE to the two real endpoints.
    rj = td.fetch("room_temperature", "2026-06-25T06:00:00Z", "2026-06-25T22:00:00Z")
    r_pre = float(rj[rj.index <= T_START].iloc[-1])
    r_post = float(rj[rj.index >= T_END].iloc[0])
    prof = room_profile_minute_of_day("2026-06-18T00:00:00Z", "2026-06-24T23:59:00Z")
    n = int(dur // 60)
    times = [T_START + pd.Timedelta(minutes=i) for i in range(n)]
    shape = np.array([prof[t.hour * 60 + t.minute] for t in times])
    # affine-map shape so shape[0]->r_pre, shape[-1]->r_post (preserves curvature)
    s0, s1 = shape[0], shape[-1]
    if abs(s1 - s0) > 1e-6:
        troom_t = r_pre + (shape - s0) * (r_post - r_pre) / (s1 - s0)
    else:
        troom_t = np.linspace(r_pre, r_post, n)
    print(f"Room brackets (Jun25): {r_pre:.2f} (12:57) → {r_post:.2f} (16:48); "
          f"reconstructed {troom_t.min():.1f}–{troom_t.max():.1f} °C (mean {troom_t.mean():.1f})")

    # forward prediction with the RECONCILED dynamic mass (≈ water) + geometric leak.
    # This is the cross-validation: τ comes from 192 independent night cycles, not the blackout.
    C_dyn = 101.0
    traj_geo = integrate(T0, troom_t, U_geo, C_dyn)
    pred_geo = traj_geo[-1]
    tau_dyn = C_dyn * 1000.0 / U_geo / 60.0
    pred_full = integrate(T0, troom_t, U_geo, C_full)[-1]
    print(f"\nForward model, DYNAMIC mass (C_dyn={C_dyn:.0f} kJ/K, U={U_geo:.1f} W/K, τ={tau_dyn:.0f} min):")
    print(f"  predicted endpoint {pred_geo:.2f} °C  vs observed {T1:.2f} °C  (err {pred_geo-T1:+.2f})")
    print(f"  [full static mass C={C_full:.0f} (τ=288 min) would undershoot at {pred_full:.2f} °C]")

    # solve for U that hits the observed endpoint exactly (given full mass)
    from scipy.optimize import brentq
    def miss(U):
        return integrate(T0, troom_t, U, C_full)[-1] - T1
    try:
        U_blackout = brentq(miss, 1.0, 80.0)
    except ValueError:
        U_blackout = float("nan")
    tau_blackout = C_full * 1000.0 / U_blackout / 60.0
    print(f"\nBlackout-implied U (matches endpoint, C_full fixed): {U_blackout:.1f} W/K")
    print(f"  → slow time constant τ_slow = {tau_blackout:.0f} min")
    print(f"  (cf. fast night-cycle τ ≈ 133 min, and C_full/C_fast ≈ {C_full/101:.1f}"
          f" ~ τ_slow/τ_fast ≈ {tau_blackout/133:.1f})")
    return {"T0": T0, "T1": T1, "troom_t": troom_t, "times": times,
            "traj_geo": traj_geo, "pred_geo": pred_geo, "U_blackout": U_blackout,
            "tau_blackout": tau_blackout, "C_full": C_full, "U_geo": U_geo}


if __name__ == "__main__":
    main()
