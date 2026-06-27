# Build Spec — Front-Door Night Insulation (Cellular Blind)

- **Date:** 2026-06-26
- **Status:** Design approved (brainstorm 2026-06-26); ready to source & build
- **Motivation:** Post 1 ("Hidden Flywheel") found the two 8 mm front sliding panels are the
  **dominant heat-leak path — 42 % of the loss through 26 % of the surface**. They can't be
  permanently covered (they're the view), but they're only the *worst* leak at night, when
  cooling demand peaks (Post 4 saturation) and nobody's looking. A retractable, night-deployed
  insulating cover therefore costs zero daytime view and lands its benefit exactly when needed.

## Expected payoff (from `front_insulation_calc.py`)

| Build | added RSI | leak ↓ | ΔT_max | blackout τ |
|---|---|---|---|---|
| single-cell honeycomb + sealed channels | 0.20 | −17 % | 8.9 → 10.7 °C | 134 → 161 min |
| **double-cell honeycomb + sealed channels** | **0.35** | **−23 %** | **→ 11.5 °C** | **→ 173 min** |

≈ 20 % less cooling energy at a given depression, ~2 °C more capacity (fixes recent saturated
hot nights), ~30 min longer blackout coast.

## Design summary

- **Blind:** 2-cell honeycomb (*tenda a nido d'ape, doppia cella, termica*), cordless, room-side,
  covering the front opening (~1.47 × 0.95 m). One wide unit preferred over two (avoids a leaky
  center seam).
- **THE critical element — sealed side channels.** Aluminium U-profile (*profilo a U*) full height
  both sides + top/bottom, lined with brush/foam seal (*guarnizione a spazzola / adesiva*). Without
  sealed edges the trapped-air benefit collapses to ~zero — this is where the insulation lives.
- **Mount:** room-side (keeps humid 90 % RH cabinet air off the blind → no mold).
- **Deployment:** manual (cordless) for MVP; later a small 12 V *motoriduttore* + cord spool + two
  *finecorsa*, driven from the existing Arduino.

## Bill of materials (Italy)

| Item | Italian term | Source |
|---|---|---|
| Honeycomb blind, double-cell, thermal | tenda a nido d'ape doppia cella termica (su misura) | Leroy Merlin / Bricoman / Mottura / Amazon.it; IKEA HOPPVALS for a cheap single-cell prototype |
| Side channels | profilo a U in alluminio (~12–15 mm) | Leroy Merlin / ferramenta |
| Edge seals | guarnizione a spazzola / guarnizione adesiva per infissi | reparto infissi |
| Bottom seal strip | guarnizione in gomma/feltro | reparto infissi |
| Condensation fallback | gel di silice (sachets) | DIY / pharmacy |
| (Phase 2) motor | motoriduttore DC 12 V 10–30 rpm + H-bridge (L298N/TB6612) + 2 finecorsa | Amazon.it / elettronica |

## Selected product (2026-06-26)

- **Blind:** Schuette **"Thermo x Honey"** honeycomb plissé — confirmed **double-cell** ("struttura a
  doppio strato di celle" + thermal coating inside cells), Oeko-Tex, made-to-measure (EAN 5903602994621).
  Custom width to **150 cm**, so order **ONE panel at the measured full front width (~147 cm) × ~95 cm**
  — **no two-panel split, no center mullion** (a seam = thermal bridge + extra work, now avoided). ~€143+.
- **Mounting:** **frame/wall** via **Letsbond 2in1** brackets (screw, or adhesive). **NOT** the Suprafix
  clamp ("X"/"Incognito X") — those grip a glazing bead (≥30 mm for honeycomb) the 8 mm sliding front
  lacks. Final pick depends on the actual mounting surface → measure the frame; flat frame → Letsbond screw.
- **Caveat carried forward (the thermal crux):** the hidden **tension cords keep the fabric flat but do
  NOT seal the sides** → Schuette includes **no** sealed side channels. The **profilo a U + guarnizione a
  spazzola** down both sides + bottom seal is a **DIY add** (ferramenta/Leroy). This is where the
  insulation actually comes from. (Alternative with guides integrated: Bandalux guided system, dealer.)
- **Colour:** cosmetic (night-only use, back is white) — free choice; white profile for discretion.

## Measure-up checklist (before buying)

1. Front opening **W × H** (clear glass area + the frame you can mount channels onto).
2. **Depth available** room-side (blind stack + channel must not foul anything; check door swing/slide).
3. Headrail mounting surface (top frame width, fixing points).
4. Sill condition at the bottom for the bottom seal.
5. Decide one-wide vs two-panel (if two, plan the center overlap/seal).

## Build steps

1. Fit the two **side channels** (plumb, full height) + brush seal; this is the make-or-break step.
2. Mount headrail; hang the cordless blind so its edges ride **inside** the channels.
3. Fit the bottom seal strip; check the blind seats with light compression top→bottom.
4. **Manual trial: run ≥3–4 nights**, blind down at night.
5. (Phase 2) Add motor + limit switches; wire to Arduino; Node-RED automation (below).

## Phase-2 control (Node-RED)

- Deploy at `photo_light_off`, retract at `photo_light_on` (reuse existing photoperiod globals).
- **Door-open interlock:** auto-raise on the door sensor (`door_safety_001`) so access never fights
  the blind.
- **Manual override with auto-revert timeout** (per the dashboard-override rule — must self-revert).
- End-stops via the two limit switches + timed-travel backstop.

## Condensation watch (residual risk)

Room-side mount + cold panel face → on hot-humid nights the panel's outer face can approach room
dewpoint. Mitigate by keeping the channel gap small + sealed (little air exchange); **monitor for
film on the outer panel** the first weeks; add silica in the channel if it appears. Retract-on-fault
is the escape hatch.

## Validation (closes the loop with Post 4)

A/B the **duty-cycle-vs-demand curve** (re-run `make_figures_post4.py`) with blind **down vs up**:
- **Success:** the saturation curve shifts right ~2 °C (same duty at higher demand) and the cycling
  ΔT_max climbs toward ~11 °C. Measurable in a few nights — no new instrumentation needed.

## Phasing & risks

- **Phase 1 (now):** manual blind + sealed channels. De-risks fit, seal, and condensation cheaply.
- **Phase 2:** motorize + automate only after Phase 1 proves the thermal gain.
- Risks: edge-seal quality (mitigated by channels), condensation (monitored), motor torque/jams
  (limit switches + current sense), obstructing front-panel access (door interlock).
