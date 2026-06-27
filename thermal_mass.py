"""Road 1 — bottom-up thermal capacitance C_physics + leak conductance U_physics.

Water-dominated census from inventory.py. Reports a term breakdown, a total C with
a ±band (from substrate water-fraction uncertainty), the air-only fast floor, and a
first-principles leak conductance split (front viewing panels vs insulated walls).
"""
import math

import inventory as inv


def _fill_volume_L(shape, dims, fill_factor):
    if shape == "square":
        a, b, h = dims
        return (a * b * h) / 1000.0 * fill_factor
    elif shape == "round":
        d, h = dims
        return (math.pi * (d / 2.0) ** 2 * h) / 1000.0 * fill_factor
    raise ValueError(shape)


def census():
    rows = []
    water_kg = 0.0
    kanuma_kg = 0.0
    bark_kg = 0.0
    saucer_kg = 0.0
    for label, n, shape, dims, ff, sub, kfrac, saucer_d in inv.POTS:
        vol = _fill_volume_L(shape, dims, ff)            # L per pot
        wfrac = inv.WFRAC[sub]
        w = n * vol * wfrac * inv.WATER_RHO               # kg water
        k = n * vol * kfrac * inv.KANUMA_RHO             # kg kanuma solids
        bk = n * vol * 0.40 * inv.BARK_RHO if sub == "bark_lfs" else 0.0
        water_kg += w
        kanuma_kg += k
        bark_kg += bk
        sw = 0.0
        if saucer_d:
            sw = n * (math.pi * (saucer_d / 2.0) ** 2 * inv.SAUCER_WATER_DEPTH_CM) / 1000.0
            saucer_kg += sw
        rows.append((label, n, round(vol, 2), wfrac, round(w, 2), round(k, 2), round(sw, 2)))

    bulk_water = (inv.LIVE_SPHAGNUM_WATER_KG + inv.STANDING_WATER_KG +
                  inv.PLANT_TISSUE_WATER_KG + inv.EPIPHYTE_TISSUE_WATER_KG)

    # Phragmipedium kovachii — explicit (dense calcareous media, outside the POTS loop).
    p = inv.PHRAG
    p_fill_L = (math.pi * (p["diam_cm"] / 2.0) ** 2 * p["height_cm"]) / 1000.0 * p["fill_factor"]
    phrag_water_kg = p_fill_L * p["vfrac_water"] * inv.WATER_RHO
    phrag_mineral_kg = p_fill_L * p["vfrac_mineral"] * inv.MINERAL_RHO
    phrag_charcoal_kg = p_fill_L * p["vfrac_charcoal"] * inv.CHARCOAL_RHO
    phrag_bark_kg = p_fill_L * p["vfrac_bark"] * inv.BARK_RHO
    C_mineral = (phrag_mineral_kg * inv.MINERAL_CP + phrag_charcoal_kg * inv.CHARCOAL_CP +
                 phrag_bark_kg * inv.BARK_CP)

    total_water = water_kg + saucer_kg + bulk_water + phrag_water_kg

    # air
    air_kg = inv.CHAMBER_VOL_L * inv.AIR_RHO_KG_PER_L
    C_air = air_kg * inv.AIR_CP

    # acrylic shell
    W, D, H = inv.CHAMBER_DIMS_M
    a_floor = W * D
    a_back = W * H
    a_side = D * H
    area_walls = 2 * a_floor + a_back + 2 * a_side       # 5 closed insulated faces
    area_front = a_back                                  # front viewing panels
    acr_kg = (area_walls * inv.WALL_THICK_M + area_front * inv.FRONT_THICK_M) * inv.ACRYLIC_RHO
    C_acrylic = acr_kg * inv.ACRYLIC_CP

    # C terms (kJ/K)
    C_water = total_water * inv.WATER_CP
    C_kanuma = kanuma_kg * inv.KANUMA_CP
    C_bark = bark_kg * inv.BARK_CP
    C_solids = C_kanuma + C_bark + C_mineral   # + Phrag marble/dolomite/charcoal

    C_total = C_water + C_solids + C_air + C_acrylic
    # uncertainty: ±20% on substrate water-fraction term (pot+saucer water dominant driver)
    C_water_unc = (water_kg + saucer_kg + phrag_water_kg) * inv.WATER_CP * inv.WFRAC_REL_UNC
    C_total_lo = C_total - C_water_unc
    C_total_hi = C_total + C_water_unc

    # leak conductance (W/K): series air-film + acrylic + (XPS for walls)
    R_wall = (1 / inv.H_INT + inv.WALL_THICK_M / inv.K_ACRYLIC +
              inv.XPS_THICK_M / inv.K_XPS + 1 / inv.H_EXT)
    R_front = (1 / inv.H_INT + inv.FRONT_THICK_M / inv.K_ACRYLIC + 1 / inv.H_EXT)
    U_walls = area_walls / R_wall
    U_front = area_front / R_front
    U_total = U_walls + U_front

    return {
        "rows": rows,
        "water_kg": water_kg, "saucer_kg": saucer_kg, "bulk_water_kg": bulk_water,
        "total_water_kg": total_water, "kanuma_kg": kanuma_kg, "bark_kg": bark_kg,
        "air_kg": air_kg, "acrylic_kg": acr_kg,
        "C_water": C_water, "C_solids": C_solids, "C_air": C_air, "C_acrylic": C_acrylic,
        "C_mineral": C_mineral, "phrag_water_kg": phrag_water_kg,
        "phrag_mineral_kg": phrag_mineral_kg,
        "C_total": C_total, "C_lo": C_total_lo, "C_hi": C_total_hi,
        "C_fast_floor": C_air,
        "area_walls": area_walls, "area_front": area_front,
        "U_walls": U_walls, "U_front": U_front, "U_total": U_total,
    }


def _fmt(c):
    r = census()
    print("=== BOTTOM-UP THERMAL CENSUS (Road 1) ===\n")
    print(f"{'group':22s}{'n':>3s}{'fill_L':>8s}{'wfrac':>7s}{'water_kg':>10s}{'kanuma':>8s}{'sauc_kg':>8s}")
    for label, n, vol, wfrac, w, k, sw in r["rows"]:
        print(f"{label:22s}{n:>3d}{vol:>8.2f}{wfrac:>7.2f}{w:>10.2f}{k:>8.2f}{sw:>8.2f}")
    print(f"\nPot water .............. {r['water_kg']:8.2f} kg")
    print(f"Saucer water ........... {r['saucer_kg']:8.2f} kg")
    print(f"Bulk water (moss/veil/tissue/epiphyte) {r['bulk_water_kg']:6.2f} kg")
    print(f"TOTAL WATER ............ {r['total_water_kg']:8.2f} kg")
    print(f"Kanuma solids .......... {r['kanuma_kg']:8.2f} kg   Bark solids {r['bark_kg']:.2f} kg")
    print(f"Phrag kovachii ......... mineral {r['phrag_mineral_kg']:5.2f} kg + water {r['phrag_water_kg']:.2f} kg"
          f"   (C_mineral {r['C_mineral']:.1f} kJ/K)")
    print(f"Acrylic shell .......... {r['acrylic_kg']:8.2f} kg")
    print(f"Air .................... {r['air_kg']:8.2f} kg\n")
    print("--- Heat capacitance terms (kJ/K) ---")
    print(f"  C_water    = {r['C_water']:7.1f}")
    print(f"  C_solids   = {r['C_solids']:7.1f}   (kanuma/bark + Phrag mineral)")
    print(f"  C_air      = {r['C_air']:7.1f}   (fast-node floor)")
    print(f"  C_acrylic  = {r['C_acrylic']:7.1f}   (mostly slow body)")
    print(f"  --------------------")
    print(f"  C_TOTAL    = {r['C_total']:7.1f}  kJ/K   (band {r['C_lo']:.0f}–{r['C_hi']:.0f})")
    print(f"\n--- Bottom-up leak conductance U (W/K) ---")
    print(f"  walls (5 insulated, {r['area_walls']:.2f} m^2): {r['U_walls']:.2f}")
    print(f"  front (viewing, {r['area_front']:.2f} m^2):      {r['U_front']:.2f}")
    print(f"  U_TOTAL = {r['U_total']:.2f} W/K   "
          f"(front = {100*r['U_front']/r['U_total']:.0f}% of leak through "
          f"{100*r['area_front']/(r['area_walls']+r['area_front']):.0f}% of area)")
    print(f"\n--- Blackout sanity ---")
    print(f"  Passive leak at 1 K over 3h50m (13800 s) with C_TOTAL = "
          f"{r['C_total']*1000/13800:.1f} W  (cf. U_total*1K = {r['U_total']:.1f} W)")


if __name__ == "__main__":
    _fmt(None)
