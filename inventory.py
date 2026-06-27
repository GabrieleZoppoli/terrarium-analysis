"""Bottom-up thermal inventory of the highland cabinet (Road 1 / white-box).

Source of truth: collection.csv (location==highland & alive = 76 plants) + user
ground-truth on pots/substrate/saucers (2026-06-25). All Heliamphora + Brocchinia
pots are Arca-brand square black-plastic nursery pots; Nep/Dracula/Utricularia are
round net pots. All dims in cm.

Everything here is a parameter — edit and the census recomputes. Consumed by
thermal_mass.py.
"""

WATER_CP = 4.18   # kJ/kg/K
WATER_RHO = 1.0   # kg/L

# Saturated water VOLUME fraction held by each substrate mix (fraction of pot fill volume).
WFRAC = {
    "kanuma_lfs": 0.70,   # helis + Brocchinia, kanuma/LFS 50/50
    "lfs_kanuma": 0.76,   # Nepenthes, LFS/kanuma 70/30
    "bark_lfs": 0.35,     # Dracula, chopped bark + a bit of LFS (drains)
    "moss": 0.80,         # Utricularia, live moss/peat
}
WFRAC_REL_UNC = 0.20  # ±20% literature uncertainty -> propagated as a band

# Kanuma dry solids (volcanic pumice): real mass, modest Cp.
KANUMA_RHO = 0.5   # kg/L dry bulk
KANUMA_CP = 0.9    # kJ/kg/K
BARK_RHO = 0.18    # kg/L dry
BARK_CP = 1.4      # kJ/kg/K (woody)

# Pots: (label, n, shape, dims, fill_factor, substrate, kanuma_vol_frac, saucer_diam_cm)
#   square dims = (a, b, h) cm; round dims = (diam, h) cm
POTS = [
    ("Heli Godzilla",       1, "square", (16, 16, 18), 0.75, "kanuma_lfs", 0.5, 18),
    ("Heli purp×jonasii",   2, "square", (14, 14, 16), 0.75, "kanuma_lfs", 0.5, 16),
    ("Heli standard",       6, "square", (10, 10, 14), 0.75, "kanuma_lfs", 0.5, 12),
    ("Brocchinia (2 pl.)",  1, "square", (10, 10, 14), 0.75, "kanuma_lfs", 0.5, 12),
    ("Nepenthes",           9, "round",  (10, 10),     0.85, "lfs_kanuma", 0.3, None),
    ("Dracula",             6, "round",  (9, 9),       0.85, "bark_lfs",   0.0, None),
    ("Utricularia 8cm",     1, "round",  (8, 8),       0.85, "moss",       0.0, None),
    ("Utricularia 10cm",    3, "round",  (10, 10),     0.85, "moss",       0.0, None),
]
SAUCER_WATER_DEPTH_CM = 1.0  # standing water under heli/Brocchinia saucers

# Bulk water/biomass terms (kg of water-equivalent)
LIVE_SPHAGNUM_WATER_KG = 1.0   # 2 live-moss patches
STANDING_WATER_KG = 1.5        # thin veil on enclosure floor
PLANT_TISSUE_WATER_KG = 3.5    # succulent helis/neps etc. (~90% water)
EPIPHYTE_TISSUE_WATER_KG = 0.9 # ~52 mounted/mini orchids — leaf+pseudobulb (<3% of C)

# Air node (fast). Internal growing chamber ~900 L (settled); 990 L = outer envelope.
CHAMBER_VOL_L = 900.0
AIR_RHO_KG_PER_L = 0.0012   # ~1.2 g/L
AIR_CP = 1.005              # kJ/kg/K

# Acrylic shell (slow node). Internal dims (m) chosen to ~match 900 L after walls.
CHAMBER_DIMS_M = (1.46, 0.57, 1.06)   # ~0.882 m^3
ACRYLIC_RHO = 1180.0       # kg/m^3
ACRYLIC_CP = 1.5           # kJ/kg/K
WALL_THICK_M = 0.010       # 5 closed sides
FRONT_THICK_M = 0.008      # front sliding panels (~one face)
# Only part of the acrylic mass exchanges heat with the air on freezer-cycle (min-hr)
# timescales; the rest is the deep/slow body. Reported as a fast/slow split.
ACRYLIC_FAST_FRACTION = 0.40

# Insulation / leak geometry (for the bottom-up U cross-check, W/K).
K_XPS = 0.033              # W/m/K
K_ACRYLIC = 0.19           # W/m/K
XPS_THICK_M = 0.010
H_INT = 8.0                # W/m^2/K interior film coeff (still-ish air)
H_EXT = 8.0                # W/m^2/K exterior film coeff
