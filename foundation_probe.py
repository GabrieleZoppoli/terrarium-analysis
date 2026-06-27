"""Validate terrarium_data.build_grid against real InfluxDB data and report how much
fittable night freezer-cycle data exists in each clean window."""
import numpy as np
import pandas as pd
import terrarium_data as td


def probe(start, end, label):
    cols = {"T": "local_temperature", "Troom": "room_temperature",
            "frz": "freezer_status", "light": "light_status",
            "P": "power_consumption", "mist": "mister_status"}
    df = td.build_grid(start, end, cols=cols)
    print(f"\n===== {label}  ({start} .. {end or 'now'}) =====")
    print(f"grid rows (60s): {len(df)}")
    print("raw coverage:", df.attrs["raw_coverage"])
    for c in cols:
        print(f"  {c:6s} non-null on grid: {int(df[c].notna().sum()):6d} "
              f"({100*df[c].notna().mean():.0f}%)")
    night = td.night_mask(df)
    print(f"night rows (light off): {int(night.sum())}")
    nd = df[night]
    # freezer transitions at night
    frz = nd["frz"].dropna()
    trans = int((frz.diff().abs() > 0.5).sum())
    print(f"  night freezer ON fraction: {frz.mean():.2f}   ON/OFF transitions: {trans}")
    # rows usable for the ODE fit: need T, Troom, frz all present at night, no gap
    usable = nd[(nd["T"].notna()) & (nd["Troom"].notna()) & (nd["frz"].notna()) & (~nd["gap"])]
    print(f"  night rows with T+Troom+frz (fittable): {len(usable)}")
    if len(usable):
        print(f"  cabinet T range night: {usable['T'].min():.1f}–{usable['T'].max():.1f} °C; "
              f"room {usable['Troom'].min():.1f}–{usable['Troom'].max():.1f} °C")
        print(f"  mean night power: {nd['P'].mean():.0f} W "
              f"(ON {nd[nd['frz']>0.5]['P'].mean():.0f} W / OFF {nd[nd['frz']<0.5]['P'].mean():.0f} W)")
    return df


if __name__ == "__main__":
    probe("2026-06-17T00:00:00Z", None, "RECENT window")
    probe("2026-05-11T22:00:00Z", "2026-06-01T22:00:00Z", "MAY window")
