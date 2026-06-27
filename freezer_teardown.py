"""Post 4 — freezer control teardown.

The freezer runs target-relative ±0.5 °C hysteresis (ON at target+0.5, OFF at
target-0.5). Each ON→OFF→ON is a limit cycle. We characterise the limit cycle
(period, duty, amplitude, switch thresholds) and how it saturates as the cooling
demand (room − target) approaches the Post-1 capacity ceiling (ΔT_max ≈ 8.9 °C).

Reuses terrarium_data.build_grid + the night masking from Post 1.
"""
import numpy as np
import pandas as pd

import terrarium_data as td

COLS = {"T": "local_temperature", "Troom": "room_temperature",
        "Ttgt": "target_temperature_computed", "frz": "freezer_status",
        "light": "light_status", "mist": "mister_status"}


def night_segments(df, min_len=30):
    """Contiguous night runs (lights off) with T/frz/target present, no >120 s gap."""
    ok = (td.night_mask(df) & df["T"].notna() & df["frz"].notna()
          & df["Ttgt"].notna() & (~df["gap"]))
    segs, cur, idx = [], [], df.index
    for i in range(len(df)):
        if ok.iloc[i]:
            if cur and (idx[i] - idx[cur[-1]]).total_seconds() > 120:
                segs.append(cur); cur = []
            cur.append(i)
        else:
            if cur:
                segs.append(cur); cur = []
    if cur:
        segs.append(cur)
    return [s for s in segs if len(s) >= min_len]


def detect_cycles(df):
    """Per-cycle records (ON-start to next ON-start) within night segments."""
    cyc = []
    for seg in night_segments(df):
        sub = df.iloc[seg]
        fz = (sub["frz"].values > 0.5).astype(int)
        t = sub.index
        T = sub["T"].values
        e = (sub["T"] - sub["Ttgt"]).values
        room = sub["Troom"].values
        tgt = sub["Ttgt"].values
        on_starts = np.where(np.diff(fz) == 1)[0] + 1
        off_starts = np.where(np.diff(fz) == -1)[0] + 1
        for k in range(len(on_starts) - 1):
            i0, i1 = on_starts[k], on_starts[k + 1]
            offs = off_starts[(off_starts > i0) & (off_starts < i1)]
            if len(offs) != 1:
                continue  # skip irregular/multi-toggle cycles
            ioff = offs[0]
            period = (t[i1] - t[i0]).total_seconds() / 60.0
            on_dur = (t[ioff] - t[i0]).total_seconds() / 60.0
            seg_T = T[i0:i1]
            demand = np.nanmean(room[i0:i1]) - np.nanmean(tgt[i0:i1])
            cyc.append({
                "t": t[i0], "period_min": period, "on_min": on_dur,
                "duty": on_dur / period if period > 0 else np.nan,
                "amp": np.nanmax(seg_T) - np.nanmin(seg_T),
                "e_on": e[i0], "e_off": e[ioff],
                "room": np.nanmean(room[i0:i1]), "tgt": np.nanmean(tgt[i0:i1]),
                "demand": demand,
            })
    return pd.DataFrame(cyc)


def hourly_duty(df):
    """Night-hourly duty cycle vs cooling demand (incl. saturated hours = duty 1)."""
    n = td.night_mask(df) & df["T"].notna() & df["frz"].notna() & df["Ttgt"].notna() & df["Troom"].notna()
    nd = df[n].copy()
    nd["demand"] = nd["Troom"] - nd["Ttgt"]
    g = nd.resample("1h")
    out = pd.DataFrame({
        "duty": g["frz"].apply(lambda s: (s > 0.5).mean()),
        "demand": g["demand"].mean(),
        "n": g["frz"].count(),
    }).dropna()
    return out[out["n"] >= 40]


def main():
    may = td.build_grid("2026-05-11T22:00:00Z", "2026-06-01T22:00:00Z", cols=COLS)
    rec = td.build_grid("2026-06-17T00:00:00Z", None, cols=COLS)
    df = pd.concat([may, rec])
    cyc = detect_cycles(df)
    hd = hourly_duty(df)
    print(f"Clean limit cycles detected: {len(cyc)}")
    print(f"  period   {cyc.period_min.median():.1f} min  (IQR {cyc.period_min.quantile(.25):.1f}–{cyc.period_min.quantile(.75):.1f})")
    print(f"  duty     {cyc.duty.median():.2f}  (IQR {cyc.duty.quantile(.25):.2f}–{cyc.duty.quantile(.75):.2f})")
    print(f"  amplitude {cyc.amp.median():.2f} °C")
    print(f"  switch ON  at e=T-target = {cyc.e_on.median():+.2f} °C  (expect +0.5)")
    print(f"  switch OFF at e=T-target = {cyc.e_off.median():+.2f} °C  (expect -0.5)")
    print(f"  demand range of cycling: {cyc.demand.min():.1f}–{cyc.demand.max():.1f} °C")
    print(f"\nHourly duty bins: {len(hd)}; demand {hd.demand.min():.1f}–{hd.demand.max():.1f} °C")
    for lo in range(0, 14, 2):
        b = hd[(hd.demand >= lo) & (hd.demand < lo + 2)]
        if len(b):
            print(f"  demand {lo}-{lo+2} °C: duty {b.duty.mean():.2f}  (n={len(b)} h)")


if __name__ == "__main__":
    main()
