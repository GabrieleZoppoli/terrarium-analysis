# Post 2 — "Seeing it coming": anticipating VPD overshoots

**Status:** design approved 2026-06-28 (brainstorming session). Awaiting operator spec review → writing-plans.
**Series slot:** Post 2 (reframed from the original "causality lag network" — see §16).
**Foundation:** reuses `terrarium_data.py`. Related: `causal-inference-lessons` (endogeneity discipline), Post 1 (`thermal_twin`, the τ=134 min flywheel).

## 1. The question

The cabinet climate sometimes drifts out of its comfort zone — VPD too **high** (air dries; desiccation risk for Dracula / Heliamphora) or too **low** (too wet / stagnant; mould risk). The controller reacts *after* the drift starts. This post asks:

> **Which of these excursions are predictable enough to head off before they happen, and how much warning does each give?**

Honest split, stated up front and carried through the post:
- **Pre-emptable** — a genuine *external or scheduled* precursor leads the excursion (lights-on, the freezer's morning shutdown, a mist burst, the room climbing). Feed-forward control is possible.
- **Not pre-emptable** — the excursion is the controller's own reaction lag (it overshot because it acted late). That is a tuning fix, not anticipation.

**Primary deliverable:** a **feed-forward shortlist** — concrete `precursor → pre-emptive action → lead-time` recommendations for the NR controller. A recommendation only; nothing is applied to NR by this work.

## 2. Scope

- Target variable: **VPD, both directions.**
- In scope: excursion detection, precursor identification, lead-time + reliability scoring, the pruned reaction-time network, the pre-emptable/not split, the feed-forward shortlist.
- Out of scope (explicit): target-*tracking* fidelity → Post 3; freezer limit-cycle internals → Post 4; any automatic change to the live NR controller.

## 3. Data foundation

Reuse `terrarium_data.build_grid` (60 s grid, the 12 standard columns). Use the two clean room blocks (`ROOM_WINDOWS_UTC`: May 11–Jun 1, Jun 17→now); exclude the blackout (`in_blackout`). Precursors needing room data are restricted to the room blocks; cabinet-only precursors use all available data. Use per-pin `fan_pwm_*` (RBE → ffill) for actuator ground truth, **not** `fan_speed` (stale at night, per schema).

## 4. Excursion band — relative to the controller's own goal (KEY METHOD CHOICE — confirm)

The system does **not** control VPD directly. It targets `target_humidity_computed` (RH, clamped 75–95 %) and `target_temperature_computed` (T, clamped 12–24 °C); there is no logged VPD target or band. A *fixed* VPD band would therefore misrepresent comfort, because the comfortable VPD moves with the diurnal target.

Define a **target VPD** from the logged targets and measure excursions relative to it:
- `target_VPD(t) = SVP(Ttgt) · (1 − RHtgt/100)`, with Tetens `SVP(T) = 0.6108·exp(17.27·T/(T+237.3))` kPa.
- Recompute **actual VPD** from local T+RH with the *same* SVP formula (cross-checked against the logged `vpd` measurement) so the residual is bias-free.
- **Residual** `r(t) = VPD_actual(t) − target_VPD(t)`.
- **Excursion** = `|r| > τ`. Direction: `r > +τ` → **too dry**; `r < −τ` → **too wet**.

`τ` (comfort deadband): set data-drivenly as ≈ 2× the median `|r|` during well-controlled periods (lights steady, no mist, no door event); **provisional ≈ 0.15 kPa**. Confirm with operator at review. τ-sensitivity reported in results.

## 5. Event detection — `overshoot_events.py`

1. Compute `r(t)` on the grid.
2. Flag candidate excursion samples (`|r| > τ`).
3. Debounce: an event must persist ≥ 3 min; merge events < 10 min apart into one.
4. Per event record: onset time, direction, peak `|r|`, duration, area `∫|r| dt`, day-phase, and **cause-type** — *disturbance* (`target_VPD` slope small at onset: the controller lost a steady target — the core of this post) vs *tracking* (`target_VPD` moving fast: the schedule stepped and the cabinet lagged — that is Post 3's subject, cross-referenced not solved here).
5. Exclude events overlapping the blackout or sensor gaps (and door-open windows if logged).
6. Output: an event table reused by A/B/C.
7. **Sanity gate:** report event counts per direction. If VPD essentially never leaves the band, that tight-control result *becomes* the headline (and the post pivots to "why the control holds").

## 6. Candidate precursors (grounded in the live schema)

**Exogenous / scheduled → eligible for an "anticipatable" claim:**
- `light_status` transitions (scheduled; the ~400 W LED heat step).
- `target_*_computed` slope (scheduled Colombian-curve movement).
- `freezer_status` OFF transitions (morning shutdown → coil condensate re-evaporates).
- `mist_event` / `mister_status` onsets (known-timing bursts, incl. the new cooling-mist).
- `room_temperature`, `room_humidity` (exogenous boundary; room-block windows only).
- OWM city temps/humidities (exogenous, weak coupling; optional — see §14).

**Endogenous (controller) → never a causal/anticipatable claim:**
- `fan_pwm_*`, `fan_speed`, `pid_control_mode`; and `freezer`/`mist` *when reacting* to cabinet state.

**Canonical expected hit:** the **morning wet-spike** (freezer OFF + lights ON + condensate, per `causal-inference-lessons`) should surface as a highly predictable, high-lead-time *too-wet* excursion. If it does not, the detector is wrong.

## 7. Method A — event study — `event_study.py`

Superposed-epoch composite: align all excursions of a given direction at onset (t=0), plot the median + IQR band of each signal over `[−60, +30]` min. Separate composites for too-wet and too-dry. The hero figure: which precursors move first, and by how long.

## 8. Method B — warning-score — `warning_score.py` → the shortlist

Scored on **disturbance** excursions (tracking excursions are deferred to Post 3, per §5). For each candidate precursor, define a simple operational trigger (e.g. "room RH rises > θ within 10 min", "lights-on scheduled in ≤ k min", "freezer just turned off"). Across the dataset measure:
- **lead time** — median minutes from trigger to excursion onset;
- **hit rate / recall** — fraction of excursions preceded by the trigger within the horizon;
- **false-alarm rate / precision** — fraction of triggers *not* followed by an excursion within the horizon.

Output: ranked table + a lead-time-vs-reliability scatter. The **feed-forward shortlist** = precursors that clear a usefulness bar (enough lead to act + acceptable false-alarm rate), each mapped to a concrete pre-emptive action (e.g. pre-ramp outlet/impeller fans N min before scheduled lights-on).

## 9. Method C — pruned lag network — `lag_network.py`

Lagged cross-correlation (peak lag + sign) and Granger-F (on differenced/detrended series for stationarity, where sample size allows) on excursion-relevant pairs only. Every edge labelled and styled by class:
- **physical** (exogenous → cabinet) — solid;
- **schedule** (target / lights → cabinet) — solid, distinct colour;
- **control-loop** (actuator ↔ sensor) — dashed/greyed, captioned "reaction, not cause".

A reaction-time map — explicitly *not* a causal claim for the control loops.

## 10. Endogeneity guardrails (these appear in the post itself)

1. Controller outputs never earn a causal/anticipatable claim; only their *scheduled / known-timing* aspect does.
2. "Anticipatable" requires the precursor to be exogenous or scheduled **and** to lead onset with a usable margin **and** to clear the false-alarm bar.
3. Bidirectional Granger on an actuator↔sensor pair is reported as the control loop's signature, never as physics.

## 11. Outputs

- `figs/p2_event_study_wet.png`, `p2_event_study_dry.png`, `p2_warning_scores.png`, `p2_lag_network.png`.
- `results/overshoot_results.md` + `overshoot_numbers.json` (event counts, τ, per-precursor lead/recall/precision, network edges).
- `posts/draft_seeing_it_coming.md`.
- The **feed-forward shortlist** (in both results and post).

## 12. Code modules (small, single-purpose, reuse the foundation)

`overshoot_events.py` (detect) → `event_study.py` (A) · `warning_score.py` (B) · `lag_network.py` (C) → `make_figures_post2.py`. Each independently testable against the event table.

## 13. Validation

- target_VPD / actual-VPD math cross-checked against the logged `vpd` (bias within a few %).
- Morning wet-spike appears as predicted (§6).
- τ-sensitivity reported (event counts + shortlist stability across a τ range).
- Warning-score false-alarm accounting audited on a held-out room block.

## 14. Open parameters (confirm at review)

- `τ` comfort deadband — provisional ≈ 0.15 kPa, data-driven.
- Shortlist "usefulness bar" — min lead time and max false-alarm rate.
- Whether to include OWM city precursors (likely weak; default: include as a labelled "weak" tier).

## 15. Non-goals

No automatic NR changes (shortlist is a recommendation). Target-tracking fidelity is Post 3. Freezer-cycle internals are Post 4.

## 16. Note on the reframe

The series plan slotted Post 2 as a broad "causality lag network (lagged CCF + Granger across all variables)". Operator review (2026-06-28) judged that a raw network would be dominated by — and confined to describing — the control loops (endogeneity), with low practical payoff given Post 1 showed the cabinet is heavily buffered. Reframed to this overshoot-anticipation question, which keeps the lag-network method (as pruned Method C) but subordinates it to an actionable feed-forward deliverable.
