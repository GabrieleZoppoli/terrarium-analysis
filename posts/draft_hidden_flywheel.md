---
title: "The Hidden Flywheel: what a blackout taught us about the terrarium's thermal mass"
date: 2026-06-25
draft: true
summary: "A 4-hour power cut became a free physics experiment. Counting every pot says the cabinet holds 223 kJ/K of thermal mass — but it behaves like only 101. The difference is the story."
tags: ["thermal", "system-identification", "data", "regression"]
---

> Draft for the analysis series. Figures in `figs/`; numbers in `results/thermal_twin_numbers.json`.
> Mac-Claude: please wire the four figures into Hugo and build/deploy.

On 25 June 2026, at 14:58, the mains died. For three hours and fifty minutes the highland
cabinet had no light, no compressor, no fans — nothing. When power returned at 18:48 the
inside had drifted from 26.5 °C to just 27.55 °C. Barely a degree, across nearly four hours,
on a hot afternoon.

That number bothered me in a good way. A degree in four hours is *slow*. It means the cabinet
has serious thermal inertia — a flywheel that keeps the climate steady when everything else
stops. So: **how big is that flywheel, exactly?** And can we weigh it without ever opening the
door?

There are two honest ways to weigh thermal mass. You can **count** it — tally every litre of
water and kilo of acrylic and add up the heat capacities. Or you can **watch it move** — push
the system and see how sluggishly it responds. Good physics is when the two agree. This time
they didn't, and the disagreement is the most interesting thing we've measured all year.

## Road 1 — counting it

The cabinet holds 76 plants (the cloud-forest collection: Heliamphora, highland Nepenthes,
Dracula orchids, a scatter of miniature epiphytes). I went through them pot by pot — Arca
square pots of wet kanuma and long-fibre sphagnum for the helis, netted pots for the Neps and
Draculas, the thin film of standing water, the live moss. Thermal mass is really a water
census, because water's heat capacity dwarfs everything else.

The water comes to ~27 kg → **114 kJ/K**; the dry substrate, the *Phragmipedium*'s marble-and-dolomite
pot, and the air add ~9 kJ/K more. That is the *contents*. Now add the acrylic — the 10 mm walls are
~67 kg of plastic, another **~100 kJ/K** — and the bill of materials totals **223 kJ/K**. But should
the acrylic count? It's a real puzzle, not a bookkeeping detail. The walls are heavy enough to be a
serious flywheel *on paper* (as much capacity as all the water), yet they're also the cabinet's wall,
sitting *inside* the 1 cm of polystyrene. Heat capacity that's *present* is not the same as heat
capacity that *participates* — and a parts list can't tell them apart. So let's not assume; let's
*measure* which mass the cabinet actually carries.

![Static census vs dynamic response](../figs/C_reconciliation.png)

## Road 2 — watching it move

Every night the freezer cycles on and off under a tight ±0.25 °C thermostat, dozens of times. Each
cycle is a free step-response experiment. Over the clean May data that's **188 cooling blocks across
~18 nights — ~10,000 sixty-second steps** — so I fit the simplest honest model: the cabinet temperature
relaxes toward the room at a rate set by leak ÷ mass, and the freezer pushes it down.

```
ΔT[k] = a·(T_room − T) + b·freezer + c
```

The model free-runs against a real night below — fed only the measured room temperature and the
freezer's on/off state, it reproduces the sawtooth to within ~0.2 °C.

![One night of cycles, model overlay](../figs/cooling_curve_fit.png)

Two numbers fall straight out, with no assumptions about mass at all:

- a **time constant of 134 minutes** (the cabinet's RC "memory"), and
- a **maximum depression of 8.9 °C** below room when the compressor runs flat out.

That second number is a quiet triumph: two years ago a set of *manual* forced-cooling tests
(three nights, compressor locked on) measured 8.1 °C. Here the same ceiling drops out of the
ordinary night-to-night data. The achieved depression even *grows* on the warmer nights — though
much of that is sampling, not extra muscle: a warm night runs the compressor near 100 % duty, so
the cabinet actually reaches its asymptote, while a mild low-duty night never gets there. The
ceiling itself is close to fixed; the hot nights just let us see more of it.

![Cooling-capacity ceiling vs room temperature](../figs/cop_vs_room.png)

## What the cabinet actually carries

Here's the test. A time constant is mass ÷ leak. We measured the leak independently from the
geometry — 1 cm of extruded polystyrene and Mylar on five sides, bare 8 mm acrylic on the
viewing front — and got **12.6 W/K** (the compressor's datasheet route — cooling power ÷ measured
depression — agrees at ~12.4 W/K, within its ±20 % spread). Multiply by the measured 134-minute
time constant and the thermal mass falls straight out: **~101 kJ/K.**

That is the water alone, to within about ten percent. So the two genuinely
independent roads **agree** at ~100–115 kJ/K: the parts-list census of the *water*, and the
cabinet's own dynamics. The 67 kg acrylic shell behaves as **wall, not flywheel** — it sits inside
the insulation, yet its heat capacity barely shows up in how the interior moves. Why? At night the
air is nearly still, so it touches the smooth walls only across a sluggish boundary layer, while the
wet substrate is spread *through* the air — enormous surface area, and it sets the humidity. The air
feels the water intimately and the walls hardly at all. The water — the wet substrate, the saucers,
the plants themselves — **is** the flywheel.

## The blackout, as the witness

If that's right, the blackout can do something better than confirm — it can *referee* between the
two masses. Take the time constant from the night cycles and ask what the four-hour outage should
have done. With the **dynamic** mass (~101 kJ/K) the cabinet relaxes at τ ≈ 134 min and should drift
to about **27.6 °C** by the time power returned. With the **full static** mass (223 kJ/K) it would be
three times as sluggish (τ ≈ 290 min), barely warming at all — undershooting the real endpoint by
more than a degree. The two hypotheses make *visibly different* predictions.

![Blackout free-response prediction](../figs/blackout_retrodiction.png)

The cabinet actually rose to **27.55 °C** — the room was 28.25 °C at recovery, so it was still ~0.7 °C
below ambient: it hadn't simply equilibrated. That lands on the light-mass prediction and flatly
rules out the heavy one. The acrylic did **not** charge up, even over four hours. One caveat, stated
plainly: the Pi was down for the *whole* outage, so we have only the two end-points and a room
trajectory reconstructed from the sensor's readings either side of the gap (good to ~±0.3 °C). I
won't make much of the two-decimal coincidence on a one-point test — the force of it is the
*direction*. The heavy-mass model misses by over a degree; the water-mass model lands inside the
noise. The night cycles and the blackout, two completely different regimes, point to the same
flywheel.

## What it costs, and what it buys

The compressor (a Secop BD50F in a Vitrifrigo split unit) draws ~96 W at the wall on a cooling
night and removes ~110 W of heat — a **coefficient of performance around 1.2 at the plug, ~1.5
at the compressor.** That's modest, and it should be: holding a deep cold depression below a warm
summer room is intrinsically expensive work. The biggest single leak is the part you can't
insulate — **the front viewing panels carry ~42 % of the heat load through ~26 % of the surface.**
The windows you look through are the windows the heat comes in.

And what it buys is resilience. A ~100 kJ/K water flywheel behind 12.6 W/K of leak is why a
four-hour blackout on a hot day cost barely a degree. The plants are, quite literally, their own
backup battery — every wet pot a thermal capacitor.

## The lesson

A bill of materials is not a dynamical model. We had 223 kJ/K of *stuff* and ~101 kJ/K of
*flywheel*, and only by watching the cabinet move — and by getting a free experiment from a power
cut we'd never have run on purpose — could we tell the difference. The next three posts in this
series lean on the same data foundation: the freezer's limit cycle, the lag network between every
sensor, and how faithfully a box in Genoa reproduces a Venezuelan mountain.

---

*Methods: InfluxDB 1.8 (`highland`), May 12–Jun 1 night data (lights off), first-order lumped fit
by OLS, 95 % CIs by night-block bootstrap. Leak from conduction geometry; cooling power cross-checked
against the Secop BD50F datasheet. The model is **sensible-heat only** — it omits latent heat
(evaporation/condensation, ~2.26 MJ/kg of water), negligible across a small per-cycle ΔT but real for
misting and large swings; that latent term is the subject of a later post. Code and the full numbers
table are in the analysis repo.*
