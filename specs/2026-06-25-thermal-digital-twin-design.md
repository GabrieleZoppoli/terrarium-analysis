# Design Spec — "The Hidden Flywheel": Thermal Digital Twin of the Highland Cabinet

- **Date:** 2026-06-25
- **Status:** Draft for review
- **Series role:** Post 1 of a 4-part blog series ("serious regression" voice). Builds the shared data foundation reused by Posts 2–4 (Freezer control teardown, Causality lag network, Genoa-vs-Colombia fidelity).
- **Output:** Python analysis in `~/terrarium-analysis/`, figures + results note, and a draft blog post handed to Mac-Claude for the Hugo build (per `website/HANDOFF.md`).

## 1. Motivation & novelty

The system's HardwareX §3.1.1 forced-cooling tests (Feb 2026) established the cabinet holds a **max sustained 8.1 °C below room** and *qualitatively* showed a two-time-constant cooling curve with a ~38-min plateau at 15.6 °C — hypothesising a two-body thermal model (air vs. substrate/water mass) **without ever fitting it**. No thermal capacitance, no time constants, no COP, no bottom-up mass estimate.

This post completes that story quantitatively, and is motivated by the **2026-06-25 mains blackout** (14:58→18:48 CEST, ~1 °C drift with all actuators off) — a free passive-decay datapoint. Novelty vs. all prior analyses (which are static/contemporaneous regressions flagged for PID endogeneity): this is **dynamical system identification** + a **first-principles thermal census**, cross-validated three ways.

## 2. Core idea — three independent anchors on the same physics

Estimate the cabinet's effective thermal capacitance *C* and freezer cooling power *Q* by three roads that over-determine each other:

1. **Bottom-up (white-box):** physical inventory → water + substrate + acrylic + air → `C_physics`.
2. **Top-down (gray-box):** fit a thermal ODE to months of natural freezer cycles → `C_fit`, leak conductance `U` (W/K), cooling power `Q` (W).
3. **Blackout (free response):** passive decay with everything off → independent `U` and `C·U` check.

Plus the **electrical anchor**: Meross watts during night freezer-ON give `P_elec`; `COP = Q / P_elec` must be physically sane (≈1.5–3 for this compressor) — which validates `C`.

Agreement across roads ⇒ the twin is trustworthy and we publish hard numbers. Divergence ⇒ *that* is the story (substrate core is a slow hidden reservoir, explaining the plateau).

## 3. Cabinet population & thermal-mass census

Source: `website/static/data/collection.csv`, filtered `location == 'highland' AND status == 'alive'` → **76 plants**. Fog-shelf bog tray and Pinguiculas (`location == 'shelves'`) are **excluded**. Standing water is a **thin veil (~couple mm)**, not a reservoir.

| Bucket | Count | Pot | Substrate | Sat. water fraction (assumed) |
|---|---:|---|---|---|
| Heliamphora — large | 3 | 16×16×18 (Godzilla), 14×14×16 (2× purp×ionasii) — square "arca" pots | kanuma/LFS 50/50 + round saucer | ~0.70 |
| Heliamphora — standard | 6 | 10×10×14 | kanuma/LFS 50/50 + saucer | ~0.70 |
| Nepenthes | 9 | 10 cm round net | LFS/kanuma 70/30 | ~0.76 |
| Dracula | 6 | 8–10 cm net | chopped bark + bit LFS | ~0.35 |
| Epiphytic orchids (mounted/mini) | ~52 | cork mount / mini net | sphagnum scraps | negligible |
| Live Sphagnum patches | 2 | — | live moss | high but small vol |
| Standing water (thin veil) | — | enclosure floor | — | ~1–2 L |

**Thermal-mass model (water-dominated; water 4.18 kJ/kg·K):**
- Pot water mass = Σ (pot volume × tapered-fill factor × saturated water fraction). Tapered pots ≈ 0.75 × bounding box; net pots ≈ 0.9.
- **Saucers (helis + Brocchinia ONLY — nep/dracula/utric have none):** transparent round dishes, ~1 cm water; ⌀ 18 cm (Godzilla), 16 cm (2× purp×ionasii), 12 cm (6 std helis + Brocchinia) → ~1.45 kg total.
- **Brocchinia:** 2 plants share one 10×10×14 pot (+ 12 cm saucer); carnivorous-bromeliad tank holds a little extra water. = +1 standard wet pot.
- **Utricularia:** netted pots — one 8 cm + three 10 cm (live moss/peat, water-holding). Small but non-zero (~1–2 kg water).
- Kanuma dry solids carry real mass (bulk ρ ≈ 0.5 g/cm³, Cp ≈ 0.9 kJ/kg·K) — included as a separate term.
- Acrylic walls: surface area from the growing-chamber internal dims (~900 L chamber), thickness **10 mm walls / 8 mm front** (build-paper panel table), ρ 1180 kg/m³, Cp 1.5 kJ/kg·K → enters as a **slow** node (partial coupling on hour timescales).
- **Wall construction & leak path (user, 2026-06-25):** insulated envelope = acrylic + **~1 cm extruded polystyrene (XPS, k≈0.033 W/m·K)** on all sides except the front viewing panels; XPS faces the interior via **mylar** (low-e ε≈0.05 + reflects PAR back in). Acrylic sits *inside* the insulation → it's part of the slow mass. The 5 XPS walls have ~10× the R of the bare front panels ⇒ **conductive leak is front-panel-dominated** (headline finding: most heat enters through the viewing windows). Bottom-up `U = U_front + U_walls(acrylic+XPS series)` cross-checks the fitted/blackout `U` (§5.2/§5.5).
- Air: **~900 L internal growing chamber (settled)** × 1.2 g/L × 1.0 kJ/kg·K ≈ 1.1 kJ/K (the **fast** node). (1.5×0.6×1.1 m = 990 L is the outer furniture envelope; chamber = box interior after 10 mm acrylic + 1 cm XPS on the 5 closed sides. Compressor compartment above, reservoir below, both outside the chamber. See `physical-layout`.)
- Plant tissue: ~90% water; helis/neps ~150–250 g each.
- **Epiphytes are fast, not reservoir:** ~52 mounted/mini orchids — leaf + pseudobulb tissue <1 kg total (~3.8 kJ/K, <3% of `C`); cork/wood mounts are low-Cp insulators, thermally decoupled. Folded into the **fast air node**, excluded from the slow mass. (Sensitivity-checked at 2 kg → still <5%.)

**Expected ballpark:** ~30 kg water → `C_physics` ≈ **150–200 kJ/K** (fast+coupled), with acrylic + kanuma cores adding the slow second body. Sanity: blackout 1 °C / 13,800 s ⇒ leak ≈ `C`/13,800 ≈ **11–15 W** (fast body) rising toward ~30 W as the slow body engages — consistent with a well-insulated 990 L box at small room ΔT.

*All counts/fractions are parameters in a single `inventory.py` dict — easy to correct; results recompute.*

## 4. Shared data foundation — `terrarium_data.py` (reused by Posts 2–4)

A single module so every post pulls data identically:
- `clean_windows(require_room: bool)` → list of (start, end) intervals. Room-required analyses use `[2026-05-12, 2026-06-01] ∪ [2026-06-17, now]` minus `2026-05-20/21` and minus the blackout `2026-06-25 14:58–18:48`. Cabinet-only uses everything minus the blackout.
- `fetch(measurement, start, end, field='value')` → InfluxDB HTTP query → pandas Series (UTC index). Note the **field is literally `value`**, not the measurement name.
- `fetch_state(measurement)` → step-interpreted state series; for RBE measurements (`fan_pwm_*`) **fill-forward** (a gap = no change, not zero).
- `merge_resample(series_dict, freq='60s')` → aligned DataFrame.
- `THEME` → consistent matplotlib style for the blog.
- Pulls from `highland` for ≤1 yr; `highland_archive` (`*_1h`) for longer.

## 5. Method detail

### 5.1 Road 1 — bottom-up `C_physics`
`inventory.py` encodes the §3 table; `thermal_mass.py` computes each term and totals `C_physics` with an uncertainty band (propagate ±20% on water fractions + acrylic thickness).

### 5.2 Road 2 — gray-box ODE from freezer cycles
- **Segment** cycles from `freezer_status` transitions (cabinet-only; **night-only** so `light_status==0` removes the LED heat load from the energy balance).
- **First-order fit (discretised, OLS):**
  `ΔT[k] = a·(T_room[k] − T[k]) + b·u_frz[k] + c`,
  with `a = U·Δt/C`, `b = −Q·Δt/C`, `c = P_int·Δt/C`. Yields the ratios `U/C`, `Q/C`, `P_int/C`.
- **Separate `C` (the fit only gives ratios):** the discretised fit fixes `U/C`, `Q/C`, `P_int/C` — everything is known once one **absolute anchor** sets the scale. Two independent absolute anchors exist:
  - **(a) inventory** `C_physics` (§5.1) → derives absolute `U`, `Q`, and a *predicted* `COP = Q/P_elec`;
  - **(b) refrigeration** — the Vitrifrigo ND50's rated cooling capacity (datasheet, at the operating evaporator temp) gives absolute `Q` → derives `C` from the fitted `Q/C`.
  The **headline test is whether (a) and (b) agree** (inventory-C vs refrigeration-implied-C). The fit ratios + the blackout (§5.5) then validate the *dynamics* independently of the scale.
- **Two-body fit (if first-order residuals show the plateau):** air node `Ca` + mass node `Cm`, sensor reads `Ta`. Fit with `scipy.optimize` over concatenated cooling segments. Compare `Ca+Cm` to `C_physics`.
- Cross-validate: fit on one window, predict held-out cycles; report RMSE.

### 5.3 Reconciliation
Bar chart: `C_physics` vs `C_fit` (first-order) vs `Ca+Cm` (two-body), with bands. Headline number = reconciled `C`.

### 5.4 Efficiency / COP
- `P_elec` = mean Meross `power_consumption` during night freezer-ON minus the night non-freezer baseline (isolates compressor + evaporator fans).
- `Q` from §5.2 (under anchor (a)). `COP = Q / P_elec` — report it and check against the ND50 datasheet COP (≈1.5–2.5). A sane COP corroborates the inventory `C`; an absurd one flags a broken anchor.
- **Capacity curve:** per-cycle (or per-night) minimum sustained ΔT-below-room vs room temperature — turns the prior single 8.1 °C point into a curve from natural data.

### 5.5 Blackout validation
- Reconstruct `T_room(t)` across 14:58–18:48 from the **diurnal room profile** of neighbouring clean days (room logging died during the outage too).
- Integrate the passive model (`u_frz=0`, lights off) from the 14:58 state; compare predicted endpoint to observed **27.55 °C** at 18:48.
- Report predicted vs observed; this is the out-of-sample test.

## 6. Outputs
1. `figs/cooling_curve_fit.png` — example cycles with first-order + two-body fits, plateau reproduced.
2. `figs/C_reconciliation.png` — three-roads bar chart.
3. `figs/cop_vs_room.png` — COP and capacity ΔT vs room temp.
4. `figs/blackout_retrodiction.png` — predicted vs observed outage drift.
5. `results/thermal_twin_results.md` — numbers + assumptions (artefact-pinned, no "presumably").
6. `posts/draft_hidden_flywheel.md` — blog draft → Mac-Claude for Hugo build/deploy.

## 7. Success criteria
- `C_physics` and `C_fit` agree within their bands (target ≤30% gap), **or** a clearly-explained divergence (slow substrate body).
- COP lands in a physically sane range (≈1.5–3); if not, flag the broken anchor.
- Blackout endpoint predicted within ~0.5 °C, **or** the miss is explained by the room-reconstruction uncertainty.
- Foundation module is genuinely reusable (Posts 2–4 import it unchanged).

## 8. Assumptions & risks
- **Sensor reads air, not substrate** → `C_fit` is the *effective* fast capacitance; substrate core may be partly invisible (this is anticipated and is the two-body story).
- Saturated water fractions for kanuma/LFS/bark are literature estimates ±20% → propagated.
- Acrylic thickness 10 mm walls / 8 mm front (build-paper table) → only a fraction couples on cycle timescales (the slow-node coupling fraction is itself a fitted/sensitivity parameter).
- Room reconstruction during the blackout is an estimate → reported with a band, not as a hard claim.
- Night non-freezer baseline assumes negligible LED/mister overlap at night → verify with `light_status`/`mister_status` gating.
- PID endogeneity is dodged by using freezer ON/OFF as an exogenous regime switch, not contemporaneous fan/PID outputs.

## 9. Sequencing & handoff
- Build order: foundation → Road 1 → Road 2 → COP → blackout → figures → draft post.
- Post 4 (freezer teardown) reuses §5.2 cycle segmentation; Posts 2–3 reuse §4 only.
- **Mac-Claude owns Hugo build/deploy** — I produce analysis + draft `.md`; hand off via `HANDOFF.md`. Do not touch `website/` build artifacts.

## 10. Parameters — RESOLVED 2026-06-25 (defaults in `inventory.py`)
- Growing-chamber internal volume — **~900 L (settled)**; 990 L = outer envelope.
- Acrylic thickness — **10 mm walls, 8 mm front** (build-paper table).
- Heliamphora big-pot fill — Godzilla 16×16×20, two purp×ionasii 16×16×18. ✓
- Saucers — **helis + Brocchinia only**, transparent ⌀ 20/18/12 cm; nep/dracula/utric none. ✓
- Brocchinia — 2 share one 10×10×14 (+ saucer). Utricularia — netted, one 8 cm + three 10 cm.
- Interior mirror panels — NEVER installed (Mylar is the only reflector); see `pending-amendments`.
- Still soft: substrate saturated water fractions (kanuma ~0.55 / LFS ~0.85 / bark ~0.35, ±20%); live-Sphagnum patch volume (~1 L water-eq).
