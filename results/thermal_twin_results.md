# Results — Thermal Digital Twin of the Highland Cabinet ("The Hidden Flywheel")

Generated 2026-06-25 from `thermal_mass.py`, `thermal_twin.py`, `blackout_analysis.py`,
`make_figures.py`. Raw numbers in `results/thermal_twin_numbers.json`.

## Headline numbers

| Quantity | Value | Source / method |
|---|---|---|
| Static thermal mass `C_static` | **223 kJ/K** (206–240) | bottom-up census (`inventory.py`) |
| — of which water | 114 kJ/K | 27.3 kg water × 4.18 |
| — of which acrylic shell | 100 kJ/K | 66.8 kg PMMA × 1.5 |
| — of which substrate solids + air | 9 kJ/K | kanuma/bark + Phrag marble/dolomite + air |
| **Dynamic flywheel `C_dynamic`** | **101 kJ/K** (91–113) | night-cycle τ × bottom-up leak |
| Thermal time constant τ (night) | **134 min** (120–150) | OLS on 188 night blocks, 10 767 steps |
| Thermal time constant τ (blackout) | **136 min** | 2026-06-25 outage free-response |
| Max depression ΔT_max | **8.9 °C** (8.6–9.2) | steady freezer-on, night cycles |
| Leak conductance U | **12.6 W/K** | geometry + materials; ⟂ check `Q/ΔT_max` = 12.4 |
| — front viewing panels | 42 % of leak / 26 % of area | front-panel-dominated |
| Cooling power Q | **112 W** (`U·ΔT_max`); 90–135 W datasheet | energy balance + Secop BD50F tables |
| Compressor draw P (night) | 96 W (115 ON − 19 OFF) | Meross MSS310 |
| **COP** | **1.2 (wall) / ~1.5 (compressor)** | `Q/P`; datasheet CECOMAF |
| Blackout endpoint | predicted **27.56 °C** vs observed **27.55 °C** | passive model, night-cycle τ |

## The central finding

The cabinet **contains 223 kJ/K of thermal mass but *behaves* like 101 kJ/K** — close to
its water content (114 kJ/K). The 100 kJ/K acrylic shell, though comparable on
paper, does **not** function as a working thermal flywheel on operational timescales
(minutes to the 4-hour blackout). The water — wet kanuma/LFS substrate, saucers, plant
tissue — is the climate flywheel.

This is the quantitative completion of HardwareX §3.1.1, which observed a two-time-constant
cooling curve and *hypothesised* a two-body model (air vs. mass) but never fit it.

## Why we believe it — two independent estimates, plus two cross-checks

1. **Water census** (bottom-up inventory): 114 kJ/K.
2. **Night cycles**: τ = 134 min; with leak U = 12.6 W/K → C = U·τ = 101 kJ/K.
   (1 and 2 are the two genuinely independent estimates of C; 3 and 4 below are cross-checks.)
3. **Blackout**: the night-cycle τ reproduces the 4-hour drift and *rules out* the full static
   mass (τ ≈ 290 min would undershoot the endpoint by >1 °C).
4. **Datasheet**: BD50F Q ≈ 110 W at our evaporator temp; U = Q/ΔT_max = 12.4 W/K
   (independent of geometry) → C = U·τ = 99 kJ/K.

All four land at 99–114 kJ/K. The static 223 includes the dynamically-inert shell + substrate/mineral/air.

## Cross-validations against prior / independent data

- **ΔT_max = 8.9 °C** from 188 night blocks reproduces the **8.1 °C** forced-cooling
  test (Feb 2026, 3 manual nights) — and extends it to a *curve*: apparent depression rises ~0.25 °C
  per °C of room temperature across 21–26 °C. Note this is partly a duty-cycle sampling effect —
  warm nights run near 100 % duty and reach the asymptote, mild nights don't; the ceiling itself is
  close to fixed.
- **Leak U = 12.6 W/K** (conduction geometry) agrees with **Q/ΔT_max = 12.4 W/K** (datasheet
  cooling power ÷ measured depression) — two unrelated routes.
- **Blackout** predicted within the room-reconstruction uncertainty (~±0.3 °C); the central
  estimate is essentially exact.

## Efficiency

System COP ≈ **1.2 at the wall** (Q 112 W / P 96 W); compressor COP ≈ **1.5** (Secop BD50F
CECOMAF tables at evaporator −10…−1 °C). Modest because the system sustains a large thermal
lift — a deep depression below a warm room is intrinsically expensive. The front viewing
panels carry ~42 % of the steady heat load through 26 % of the surface; the XPS+Mylar walls
do the rest.

## Assumptions & caveats (artefact-pinned)

- Cabinet population: `collection.csv` `location==highland & alive` = 76 plants; pots/substrate
  per user ground-truth 2026-06-25 (Arca square pots; kanuma/LFS, LFS/kanuma, bark mixes;
  saturated water fractions 0.70/0.76/0.35 ±20 %). Epiphytes thermally negligible (<3 %).
  One *Phragmipedium kovachii* in dense marble/dolomite/charcoal (16 cm pot) adds ~6 kJ/K (added 2026-06-28).
- Internal chamber ~900 L; acrylic 10 mm walls / 8 mm front; 1 cm XPS + Mylar on 5 closed sides.
- Night = lights-off (`light_status==0`); mist-active minutes excluded from fits.
- 60-s differences are autocorrelated → CIs are night-block bootstraps, not OLS SEs.
- First-order lumped model; residual structure (±200 mK within a cycle) is the expected
  signature of finite mixing, not model failure. A latent two-node fit was unnecessary: the
  blackout shows no extra slow body engages even at 4 h.
- Blackout room trajectory reconstructed from Jun-25's own pre/post brackets (26.6 → 28.25 °C);
  the room sensor died with the Pi during the outage.

## Feeds

- HardwareX §3.1.1: replace the qualitative two-body sketch with C_dynamic, τ, ΔT_max curve, COP.
- See `pending-amendments-papers-website.md` for propagation; front-panel-dominated leak is a
  new publishable point.
