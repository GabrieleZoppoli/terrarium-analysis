# Results — Thermal Digital Twin of the Highland Cabinet ("The Hidden Flywheel")

Generated 2026-06-25 from `thermal_mass.py`, `thermal_twin.py`, `blackout_analysis.py`,
`make_figures.py`. Raw numbers in `results/thermal_twin_numbers.json`.

## Headline numbers

| Quantity | Value | Source / method |
|---|---|---|
| Static thermal mass `C_static` | **217 kJ/K** (201–234) | bottom-up census (`inventory.py`) |
| — of which water | 111 kJ/K | 26.7 kg water × 4.18 |
| — of which acrylic shell | 100 kJ/K | 66.8 kg PMMA × 1.5 |
| **Dynamic flywheel `C_dynamic`** | **101 kJ/K** (91–113) | night-cycle τ × bottom-up leak |
| Thermal time constant τ (night) | **133 min** (120–150) | OLS on 188 night blocks, 10 767 steps |
| Thermal time constant τ (blackout) | **136 min** | 2026-06-25 outage free-response |
| Max depression ΔT_max | **8.9 °C** (8.6–9.2) | steady freezer-on, night cycles |
| Leak conductance U | **12.6 W/K** | geometry + materials; ⟂ check `Q/ΔT_max` = 12.4 |
| — front viewing panels | 42 % of leak / 26 % of area | front-panel-dominated |
| Cooling power Q | **112 W** (`U·ΔT_max`); 90–135 W datasheet | energy balance + Secop BD50F tables |
| Compressor draw P (night) | 96 W (115 ON − 19 OFF) | Meross MSS310 |
| **COP** | **1.2 (wall) / ~1.5 (compressor)** | `Q/P`; datasheet CECOMAF |
| Blackout endpoint | predicted **27.56 °C** vs observed **27.55 °C** | passive model, night-cycle τ |

## The central finding

The cabinet **contains 217 kJ/K of thermal mass but *behaves* like 101 kJ/K** — almost
exactly its water content (111 kJ/K). The 100 kJ/K acrylic shell, though comparable on
paper, does **not** function as a working thermal flywheel on operational timescales
(minutes to the 4-hour blackout). The water — wet kanuma/LFS substrate, saucers, plant
tissue — is the climate flywheel.

This is the quantitative completion of HardwareX §3.1.1, which observed a two-time-constant
cooling curve and *hypothesised* a two-body model (air vs. mass) but never fit it.

## Why we believe it — four independent roads to ~100 kJ/K

1. **Water census** (bottom-up inventory): 111 kJ/K.
2. **Night cycles**: τ = 133 min; with leak U = 12.6 W/K → C = U·τ = 101 kJ/K.
3. **Blackout**: the same τ (136 min) reproduces the 4-hour passive drift to 0.01 °C.
4. **Datasheet**: BD50F Q ≈ 110 W at our evaporator temp; U = Q/ΔT_max = 12.4 W/K
   (independent of geometry) → C = U·τ = 99 kJ/K.

All four land at 99–111 kJ/K. The static 217 includes the dynamically-inert shell.

## Cross-validations against prior / independent data

- **ΔT_max = 8.9 °C** from 192 natural night cycles reproduces the **8.1 °C** forced-cooling
  test (Feb 2026, 3 manual nights) — and extends it to a *curve*: depression rises ~0.25 °C
  per °C of room temperature across 21–26 °C (the compressor keeps up and widens the gap).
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
