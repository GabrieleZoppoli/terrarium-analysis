"""Generate the four flagship figures + a results JSON for 'The Hidden Flywheel'."""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import terrarium_data as td
from terrarium_data import COL
import thermal_mass
import thermal_twin as tw
import blackout_analysis as bo

td.apply_theme()
COLS = {"T": "local_temperature", "Troom": "room_temperature",
        "frz": "freezer_status", "light": "light_status",
        "P": "power_consumption", "mist": "mister_status"}

# Datasheet anchor (Secop BD50F, R134a, CECOMAF, evap ~ -10..-1 C at our lift)
DATASHEET_Q_W = (90, 135)      # cooling capacity range W
DATASHEET_COP = (1.4, 1.7)     # compressor COP range


def fig_cooling_fit(may, fit, out):
    a, b, c = fit["a"], fit["b"], fit["c"]
    # representative night = block with most freezer transitions
    best, ntr = None, -1
    for blk in fit["blocks"]:
        fz = (may.iloc[blk]["frz"].values > 0.5).astype(float)
        t = int(np.abs(np.diff(fz)).sum())
        if t > ntr and len(blk) > 120:
            ntr, best = t, blk
    idx, Tmeas, Tmod = tw.simulate(may, best, a, b, c)
    sub = may.iloc[best]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6.5), height_ratios=[3, 1], sharex=True)
    h = (idx - idx[0]).total_seconds() / 3600
    ax1.plot(h, sub["Troom"].values, color=COL["room"], lw=1.5, label="room (ambient)")
    ax1.plot(h, Tmeas, color=COL["cabinet"], lw=2, label="cabinet (measured)")
    ax1.plot(h, Tmod, color=COL["model"], lw=1.6, ls="--", label="gray-box model (free-run)")
    fz = (sub["frz"].values > 0.5)
    ax1.fill_between(h, ax1.get_ylim()[0], ax1.get_ylim()[1], where=fz,
                     color=COL["cabinet"], alpha=0.06, step="mid", label="freezer ON")
    ax1.set_ylabel("temperature (°C)")
    ax1.set_title(f"One night, {ntr} freezer cycles: the gray-box model free-runs on "
                  f"measured room + freezer state")
    ax1.legend(loc="upper right", ncol=2, fontsize=9)
    ax2.plot(h, (Tmod - Tmeas) * 1000, color=COL["accent"], lw=1)
    ax2.axhline(0, color="k", lw=0.6)
    ax2.set_ylabel("model−meas (mK)")
    ax2.set_xlabel("hours into night")
    fig.tight_layout(); fig.savefig(out); plt.close(fig)


def fig_reconciliation(cen, C_dyn, C_dyn_ci, out):
    fig, ax = plt.subplots(figsize=(8.4, 5))
    # left bar: static census (stacked); right bar: dynamic effective C
    parts = [("water", cen["C_water"], "#1b6ca8"),
             ("kanuma/bark", cen["C_solids"], "#8d6e63"),
             ("air", cen["C_air"], "#90caf9"),
             ("acrylic shell", cen["C_acrylic"], "#bdbdbd")]
    bottom = 0
    for name, val, color in parts:
        ax.bar(0, val, bottom=bottom, width=0.6, color=color, edgecolor="w", label=name)
        if val > 6:
            ax.text(0, bottom + val / 2, f"{name}\n{val:.0f}", ha="center", va="center", fontsize=9)
        bottom += val
    ax.errorbar(0, cen["C_total"], yerr=[[cen["C_total"]-cen["C_lo"]], [cen["C_hi"]-cen["C_total"]]],
                fmt="none", ecolor="k", capsize=6, lw=1.5)
    ax.text(0, cen["C_total"] + 8, f"static census\n{cen['C_total']:.0f} kJ/K", ha="center", fontsize=10, weight="bold")

    lo, md, hi = C_dyn_ci
    ax.bar(1, C_dyn, width=0.6, color=COL["model"], edgecolor="w")
    ax.errorbar(1, C_dyn, yerr=[[C_dyn-lo], [hi-C_dyn]], fmt="none", ecolor="k", capsize=6, lw=1.5)
    ax.text(1, C_dyn + 8, f"dynamic flywheel\n{C_dyn:.0f} kJ/K", ha="center", fontsize=10, weight="bold")
    ax.axhline(cen["C_water"], color=COL["cabinet"], ls=":", lw=1.4)
    ax.text(1.34, cen["C_water"], "  water line", color=COL["cabinet"], va="center", fontsize=9)

    ax.set_xticks([0, 1]); ax.set_xticklabels(["static bottom-up\n(everything)", "dynamic\n(freezer cycles + blackout)"])
    ax.set_xlim(-0.6, 1.7)
    ax.set_ylabel("heat capacitance  C  (kJ/K)")
    ax.set_title("The acrylic shell is on the books but not in the flywheel:\n"
                 "the cabinet *responds* with only its water mass")
    fig.tight_layout(); fig.savefig(out); plt.close(fig)


def fig_capacity(may, rec, out):
    rows = []
    for df, tag in [(may, "May"), (rec, "Jun")]:
        n = td.night_mask(df) & df["T"].notna() & df["Troom"].notna() & (df["frz"] > 0.5)
        nd = df[n].copy()
        nd["date"] = (nd.index - pd.Timedelta(hours=6)).date  # group by "night"
        for d, g in nd.groupby("date"):
            if len(g) < 60:
                continue
            cab_min = g["T"].quantile(0.05)
            room_med = g["Troom"].median()
            rows.append((room_med, room_med - cab_min, tag))
    rows = pd.DataFrame(rows, columns=["room", "dT", "tag"])
    fig, ax = plt.subplots(figsize=(8.4, 5))
    for tag, color in [("May", COL["cabinet"]), ("Jun", COL["accent"])]:
        s = rows[rows["tag"] == tag]
        ax.scatter(s["room"], s["dT"], s=42, color=color, alpha=0.8, label=f"{tag} nights", edgecolor="w")
    # forced-test point (HardwareX 3.1.1)
    ax.scatter([22.0], [8.1], marker="*", s=300, color=COL["target"], zorder=5,
               label="forced test 2026-02 (8.1 °C @ 22 °C)")
    if len(rows) > 2:
        z = np.polyfit(rows["room"], rows["dT"], 1)
        xs = np.linspace(rows["room"].min(), rows["room"].max(), 50)
        ax.plot(xs, np.polyval(z, xs), color=COL["muted"], ls="--", lw=1.3,
                label=f"trend {z[0]:+.2f} °C per °C room")
    ax.set_xlabel("room temperature (°C)")
    ax.set_ylabel("sustained depression below room  ΔT  (°C)")
    ax.set_title("Cooling capacity ceiling from natural nights\n"
                 "reproduces & extends the single forced-test point")
    ax.legend(fontsize=9)
    fig.tight_layout(); fig.savefig(out); plt.close(fig)


def fig_blackout(bres, out):
    fig, ax = plt.subplots(figsize=(8.6, 5))
    t = bres["times"]
    h = [(x - t[0]).total_seconds() / 3600 for x in t]
    ax.plot(h, bres["troom_t"], color=COL["room"], lw=1.8, label="room (reconstructed, Jun-25 brackets)")
    ax.plot(h, bres["traj_geo"][:-1], color=COL["model"], lw=2, ls="--",
            label="passive model — τ=133 min from night cycles")
    ax.scatter([0], [bres["T0"]], color=COL["cabinet"], s=80, zorder=5)
    ax.scatter([h[-1]], [bres["T1"]], color=COL["cabinet"], s=140, zorder=5, marker="D",
               label=f"cabinet observed: {bres['T0']:.2f}→{bres['T1']:.2f} °C")
    ax.scatter([h[-1]], [bres["pred_geo"]], color=COL["model"], s=90, zorder=5, marker="o",
               edgecolor="k", label=f"model predicts {bres['pred_geo']:.2f} °C  (err {bres['pred_geo']-bres['T1']:+.2f})")
    ax.set_xlabel("hours into blackout (2026-06-25 14:58 → 18:48 CEST)")
    ax.set_ylabel("temperature (°C)")
    ax.set_title("The blackout as a free experiment: passive drift predicted\n"
                 "by the cabinet's own time constant (from independent night cycles)")
    ax.legend(fontsize=9, loc="upper left")
    fig.tight_layout(); fig.savefig(out); plt.close(fig)


def main():
    cen = thermal_mass.census()
    C_phys, U_phys = cen["C_total"], cen["U_total"]
    may = td.build_grid("2026-05-11T22:00:00Z", "2026-06-01T22:00:00Z", cols=COLS)
    rec = td.build_grid("2026-06-17T00:00:00Z", "2026-06-26T00:00:00Z", cols=COLS)  # pinned pre-blackout/mist (was None=live) for reproducibility
    fit = tw.fit(may)
    d = tw._derive(fit["a"], fit["b"], fit["c"], C_phys, U_phys)
    pw = tw.night_power(may)
    ci = tw.bootstrap(may, fit, C_phys, U_phys, pw["P_comp"])
    C_dyn = d["C_fit_kJK"]
    C_dyn_ci = ci["C_fit_kJK"]
    bres = bo.main()

    fig_cooling_fit(may, fit, "figs/cooling_curve_fit.png")
    fig_reconciliation(cen, C_dyn, C_dyn_ci, "figs/C_reconciliation.png")
    fig_capacity(may, rec, "figs/cop_vs_room.png")
    fig_blackout(bres, "figs/blackout_retrodiction.png")

    Q_balance = U_phys * fit["dTmax"]
    results = {
        "C_static_kJK": round(C_phys, 0), "C_static_band": [round(cen["C_lo"]), round(cen["C_hi"])],
        "C_water_kJK": round(cen["C_water"], 0), "C_acrylic_kJK": round(cen["C_acrylic"], 0),
        "C_dynamic_kJK": round(C_dyn, 0), "C_dynamic_ci": [round(C_dyn_ci[0]), round(C_dyn_ci[2])],
        "tau_night_min": round(fit["tau_min"], 0), "tau_night_ci": [round(ci["tau_min"][0]), round(ci["tau_min"][2])],
        "tau_blackout_min": round(bres["tau_blackout"], 0),
        "dTmax_C": round(fit["dTmax"], 1), "dTmax_ci": [round(ci["dTmax"][0], 1), round(ci["dTmax"][2], 1)],
        "U_physics_WK": round(U_phys, 1), "U_front_pct": round(100*cen["U_front"]/cen["U_total"]),
        "Q_balance_W": round(Q_balance), "Q_datasheet_W": list(DATASHEET_Q_W),
        "P_comp_W": round(pw["P_comp"]), "COP_plug": round(Q_balance/pw["P_comp"], 2),
        "COP_datasheet": list(DATASHEET_COP),
        "blackout_pred_C": round(bres["pred_geo"], 2), "blackout_obs_C": round(bres["T1"], 2),
    }
    with open("results/thermal_twin_numbers.json", "w") as f:
        json.dump(results, f, indent=2)
    print(json.dumps(results, indent=2))
    print("\nFigures written to figs/.")


if __name__ == "__main__":
    main()
