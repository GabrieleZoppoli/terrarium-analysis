"""Quantify front-door insulation options against the Post-1 thermal model.

The front viewing panels are the dominant leak (U_front ≈ 5.3 W/K = 42% of total).
Adding thermal resistance R (RSI, m^2K/W) to the front reduces U_front, hence total
leak — which improves capacity (ΔT_max = Q/U), blackout coast (τ = C/U), and cooling
energy (∝ U). We evaluate realistic added-R values for each candidate.
"""
import thermal_mass

cen = thermal_mass.census()
U_walls, U_front, U_tot = cen["U_walls"], cen["U_front"], cen["U_total"]
A_front = cen["area_front"]
R_front0 = A_front / U_front

# Anchors from Post 1
C_dyn = 101.0      # kJ/K dynamic flywheel
dTmax0 = 8.9       # °C capacity ceiling
tau0_min = C_dyn * 1000 / U_tot / 60
Q_comp = U_tot * dTmax0   # ≈ steady cooling power that sets the ceiling

OPTIONS = [
    ("baseline (bare 8 mm acrylic)",          0.00, "full view, no change"),
    ("cork bands (unsealed, ~5 mm)",          0.10, "natural look; edge bypass limits it"),
    ("cellular blind, single cell + edge seal",0.20, "retractable, servo-able, sealed sides"),
    ("cellular blind, DOUBLE cell + edge seal",0.35, "best retractable option"),
    ("permanent 2nd acrylic pane (air gap)",  0.19, "full view 24/7, +mass +condensation risk"),
]

print(f"Baseline: U_front={U_front:.2f} W/K ({100*U_front/U_tot:.0f}% of {U_tot:.1f}), "
      f"R_front={R_front0:.3f} m²K/W, A_front={A_front:.2f} m²")
print(f"          ΔT_max={dTmax0:.1f}°C, τ={tau0_min:.0f} min, steady cooling Q≈{Q_comp:.0f} W\n")
print(f"{'option':42s}{'+RSI':>6s}{'U_front':>8s}{'U_tot':>7s}{'leak↓':>7s}{'ΔTmax':>7s}{'τ min':>7s}")
for name, dR, _note in OPTIONS:
    R = R_front0 + dR
    Uf = A_front / R
    Ut = U_walls + Uf
    leak_drop = 1 - Ut / U_tot
    dTmax = Q_comp / Ut
    tau = C_dyn * 1000 / Ut / 60
    print(f"{name:42s}{dR:>6.2f}{Uf:>8.2f}{Ut:>7.2f}{100*leak_drop:>6.0f}%{dTmax:>7.1f}{tau:>7.0f}")
print("\nNotes:")
for name, dR, note in OPTIONS:
    if dR:
        print(f"  • {name}: {note}")
print("\nKey: night-only deployment costs ZERO daytime view, and night is exactly when")
print("cooling demand peaks (Post 4 saturation) — so benefit lands when it matters most.")
