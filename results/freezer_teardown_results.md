# Results — Freezer Control Teardown (Post 4)

Generated 2026-06-26 from `freezer_teardown.py`, `make_figures_post4.py`. Numbers in
`results/freezer_teardown_numbers.json`. Reuses the Post-1 data foundation.

## Headline numbers

| Quantity | Value | Notes |
|---|---|---|
| Clean limit cycles analysed | 72 | night, lights-off, regular ON→OFF→ON |
| Cycle period (median) | **28.5 min** (IQR 22–62) | tightens to ~20 min at high demand |
| Duty cycle (median, cycling) | **0.70** | fraction of time freezer ON |
| Swing amplitude | **0.65 °C** peak-to-peak | matches a ±0.25 band + lag |
| Realized switch band | ON +0.29 °C / OFF −0.23 °C | confirms configured **±0.25 °C** |
| Min OFF-time floor | ~7 min | shortest off-stretch before saturation |
| **Saturation onset** | **demand ≈ 9–10 °C** | duty → 100 %; = Post-1 ΔT_max (8.9 °C) |

## Findings

1. **The freezer runs a clean hysteresis limit cycle** — ~28 min period, ~0.5 °C peak-to-peak,
   switching at T = target ± 0.25 °C. The realized band (ON +0.29, OFF −0.23) matches the Node-RED
   config (`Freezer Tapo Gate`: turn-off at `target − 0.25`). *Note:* this **night** band is ±0.25 °C,
   distinct from the ±0.5 °C **daytime** gate (memory previously listed only ±0.5 — see config).

2. **Duty cycle saturates exactly at the thermodynamic capacity ceiling.** Binned night duty rises
   0.66 → 0.80 → 0.89 → 1.00 as cooling demand (room − target) goes 5 → 7 → 9 → 11 °C. The knee —
   where the freezer can no longer cycle and runs continuously — sits at demand ≈ 9–10 °C, i.e. the
   **ΔT_max ≈ 8.9 °C** measured independently in Post 1. Above it, the cabinet floats above target.

3. **The cycle deforms toward saturation:** period tightens toward ~20 min and OFF-time floors near
   ~7 min as demand rises; beyond the ceiling there is no OFF phase at all.

4. **Summer operating point is near the limit.** Recent (June) hot nights ran the freezer ~96 % duty —
   the system is operating close to saturation in summer, with little headroom on the hottest nights.

## So what (actionable)

The saturation knee is set by `ΔT_max = Q_compressor / U_total`. Two levers move it right (more
hot-night headroom): a stronger compressor (Q↑) or **less heat leak (U↓)**. The front-door insulation
build (`specs/2026-06-26-front-door-insulation-build.md`) targets U↓ ≈ 17–23 %, which would push the
saturation onset ~2 °C higher and lift ΔT_max toward ~11 °C. **This teardown's duty-vs-demand curve is
the validation instrument** — re-run it blind-up vs blind-down.

## Method / caveats

- Night = lights-off (`light_status==0`); cycles from `freezer_status` transitions within gap-free
  segments; mist minutes excluded. Demand = room − `target_temperature_computed`.
- "Clean cycle" = exactly one OFF within an ON→ON interval (multi-toggle/irregular skipped → 72 of many).
- Hourly duty (incl. saturated hours = 1.0) for the saturation curve; per-cycle metrics for the rest.
- Data: May 12–Jun 1 (cool, lots of cycling) + Jun 17–now (hot, near-saturated) — gives the demand spread.
