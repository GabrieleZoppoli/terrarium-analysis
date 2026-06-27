"""Post 4 figures — freezer control teardown."""
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import terrarium_data as td
from terrarium_data import COL
import freezer_teardown as ft

td.apply_theme()
CAP_CEILING = 8.9   # ΔT_max from Post 1 (°C)
HYST = 0.25         # configured night band (target ± 0.25), confirmed in flows


def fig_saturation(hd, cyc, out):
    fig, ax = plt.subplots(figsize=(8.8, 5.2))
    sat = hd["duty"] >= 0.995
    ax.scatter(hd[~sat]["demand"], 100*hd[~sat]["duty"], s=26, color=COL["cabinet"],
               alpha=0.55, label="cycling (duty < 100%)", edgecolor="none")
    ax.scatter(hd[sat]["demand"], 100*hd[sat]["duty"], s=26, color=COL["target"],
               alpha=0.6, label="saturated (duty = 100%)", edgecolor="none")
    # binned mean curve
    bins = np.arange(2, 15, 1.0)
    cent = 0.5*(bins[:-1]+bins[1:])
    m = [100*hd[(hd.demand>=bins[i])&(hd.demand<bins[i+1])]["duty"].mean() for i in range(len(bins)-1)]
    ax.plot(cent, m, color=COL["accent"], lw=2.4, label="binned mean duty")
    ax.axvline(CAP_CEILING, color=COL["muted"], ls="--", lw=1.6)
    ax.text(CAP_CEILING-0.2, 50, f"capacity ceiling\nΔT_max = {CAP_CEILING} °C (Post 1)",
            color=COL["muted"], fontsize=9, va="center", ha="right")
    ax.axhspan(99.5, 101.5, color=COL["target"], alpha=0.06)
    ax.set_xlabel("cooling demand  (room − target)  [°C]")
    ax.set_ylabel("freezer duty cycle  [%]")
    ax.set_ylim(40, 104)
    ax.set_title("The freezer saturates exactly at the thermodynamic ceiling:\n"
                 "duty → 100% as demand reaches ΔT_max")
    ax.legend(loc="lower right", fontsize=9)
    fig.tight_layout(); fig.savefig(out); plt.close(fig)


def find_cycling_window(df, band=0.6, min_run=80):
    """Longest contiguous in-band (|e|<band) night run with >=3 freezer toggles —
    a clean limit-cycling stretch (not initial cooldown or saturated recovery)."""
    best, best_len = None, 0
    for seg in ft.night_segments(df, min_len=min_run):
        sub = df.iloc[seg]
        e = (sub["T"] - sub["Ttgt"]).values
        inband = np.abs(e) < band
        i = 0
        while i < len(inband):
            if inband[i]:
                j = i
                while j < len(inband) and inband[j]:
                    j += 1
                run = seg[i:j]
                fz = (df.iloc[run]["frz"].values > 0.5).astype(int)
                if (np.diff(fz) == 1).sum() >= 3 and len(run) > best_len:
                    best_len, best = len(run), run
                i = j
            else:
                i += 1
    return df.iloc[best]


def fig_phase(df, out):
    sub = find_cycling_window(df)
    e = (sub["T"] - sub["Ttgt"]).values
    dedt = np.convolve(np.gradient(sub["T"].values) / 60.0 * 3600.0, np.ones(3)/3, mode="same")
    fz = sub["frz"].values > 0.5
    hrs = (sub.index[-1] - sub.index[0]).total_seconds()/3600
    fig, ax = plt.subplots(figsize=(7.6, 6))
    ax.plot(e, dedt, color="#cfcfcf", lw=0.9, zorder=1)
    ax.scatter(e[fz], dedt[fz], s=22, color=COL["cabinet"], label="freezer ON (cooling)", zorder=2)
    ax.scatter(e[~fz], dedt[~fz], s=22, color=COL["target"], label="freezer OFF (warming)", zorder=2)
    ax.axvline(+HYST, color=COL["muted"], ls="--", lw=1.2)
    ax.axvline(-HYST, color=COL["muted"], ls="--", lw=1.2)
    ax.axhline(0, color="k", lw=0.6)
    ax.set_xlim(-0.65, 0.65)
    ax.text(+HYST+0.01, ax.get_ylim()[1]*0.9, "ON\nswitch", fontsize=8, color=COL["muted"])
    ax.text(-HYST-0.01, ax.get_ylim()[1]*0.9, "OFF\nswitch", fontsize=8, color=COL["muted"], ha="right")
    ax.set_xlabel("temperature error  e = T − target  [°C]")
    ax.set_ylabel("rate of change  dT/dt  [°C/hour]")
    ax.set_title(f"Limit-cycle phase portrait ({hrs:.1f} h of clean cycling):\n"
                 "warm right → switch ON → cool left → switch OFF")
    ax.legend(loc="lower left", fontsize=9)
    fig.tight_layout(); fig.savefig(out); plt.close(fig)


def fig_cycle_props(cyc, out):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.6))
    c = cyc[cyc.period_min < 150]
    ax1.scatter(c.demand, c.period_min, s=30, color=COL["cabinet"], alpha=0.7, edgecolor="w")
    ax1.set_xlabel("cooling demand (room − target) [°C]"); ax1.set_ylabel("cycle period [min]")
    ax1.set_title("Period tightens toward ~20 min as demand rises")
    off = c["period_min"] * (1 - c["duty"])
    ax2.scatter(c.demand, off, s=30, color=COL["accent"], alpha=0.7, edgecolor="w")
    ax2.axhline(0, color="k", lw=0.6)
    ax2.set_xlabel("cooling demand (room − target) [°C]"); ax2.set_ylabel("freezer OFF time per cycle [min]")
    ax2.set_title("OFF-time floors near ~7 min, then cycling stops")
    fig.tight_layout(); fig.savefig(out); plt.close(fig)


def fig_hysteresis(cyc, out):
    fig, ax = plt.subplots(figsize=(7.8, 4.8))
    ax.hist(cyc.e_on.dropna(), bins=25, color=COL["target"], alpha=0.7, label=f"ON switch (median {cyc.e_on.median():+.2f})")
    ax.hist(cyc.e_off.dropna(), bins=25, color=COL["cabinet"], alpha=0.7, label=f"OFF switch (median {cyc.e_off.median():+.2f})")
    ax.axvline(+HYST, color="k", ls="--", lw=1.4); ax.axvline(-HYST, color="k", ls="--", lw=1.4)
    ax.text(+HYST, ax.get_ylim()[1]*0.9, " +0.25 config", fontsize=9)
    ax.text(-HYST, ax.get_ylim()[1]*0.9, "−0.25 config ", fontsize=9, ha="right")
    ax.set_xlim(-0.7, 1.6)
    ax.text(1.0, ax.get_ylim()[1]*0.55, "→ tail = saturated-recovery\n   ON-switches (e ≫ band)", fontsize=8, color=COL["muted"])
    ax.set_xlabel("temperature error at switch  e = T − target  [°C]")
    ax.set_ylabel("count (cycles)")
    ax.set_title("Realized switching matches the ±0.25 °C configured band")
    ax.legend(fontsize=9)
    fig.tight_layout(); fig.savefig(out); plt.close(fig)


def main():
    may = td.build_grid("2026-05-11T22:00:00Z", "2026-06-01T22:00:00Z", cols=ft.COLS)
    rec = td.build_grid("2026-06-17T00:00:00Z", None, cols=ft.COLS)
    df = pd.concat([may, rec])
    cyc = ft.detect_cycles(df)
    hd = ft.hourly_duty(df)

    fig_saturation(hd, cyc, "figs/p4_saturation.png")
    fig_phase(may, "figs/p4_phase_portrait.png")
    fig_cycle_props(cyc, "figs/p4_cycle_props.png")
    fig_hysteresis(cyc, "figs/p4_hysteresis.png")

    # saturation onset: smallest demand at which binned duty first hits >=99%
    onset = None
    for lo in np.arange(4, 14, 0.5):
        b = hd[(hd.demand >= lo) & (hd.demand < lo + 1.0)]
        if len(b) >= 4 and b["duty"].mean() >= 0.99:
            onset = lo + 0.5; break
    res = {
        "n_cycles": int(len(cyc)),
        "period_median_min": round(float(cyc.period_min.median()), 1),
        "duty_median": round(float(cyc.duty.median()), 2),
        "amp_median_C": round(float(cyc.amp.median()), 2),
        "band_on_C": round(float(cyc.e_on.median()), 2),
        "band_off_C": round(float(cyc.e_off.median()), 2),
        "hyst_config_C": HYST,
        "saturation_onset_demand_C": onset,
        "capacity_ceiling_C": CAP_CEILING,
    }
    json.dump(res, open("results/freezer_teardown_numbers.json", "w"), indent=2)
    print(json.dumps(res, indent=2))
    print("Figures written: figs/p4_*.png")


if __name__ == "__main__":
    main()
