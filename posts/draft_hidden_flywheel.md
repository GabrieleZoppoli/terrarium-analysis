---
title: "The Hidden Flywheel: what a blackout taught us about the terrarium's thermal mass"
date: 2026-06-25
draft: true
summary: "A 4-hour power cut became a free physics experiment. Counting every pot says the cabinet holds 217 kJ/K of thermal mass — but it behaves like only 101. The difference is the story."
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

The water comes to ~27 kg → **111 kJ/K**. That is the thermal mass — the *contents*. You might be
tempted to add the acrylic too (the 10 mm walls are ~67 kg of plastic, another ~100 kJ/K), but the
acrylic-plus-polystyrene envelope is the cabinet's **wall** — a boundary and a resistance — not
internal mass. Whether a heavy wall sitting *inside* the insulation should count as thermal mass
isn't obvious from a parts list. So let's not assume it — let's *measure* which mass the cabinet
actually carries.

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

- a **time constant of 133 minutes** (the cabinet's RC "memory"), and
- a **maximum depression of 8.9 °C** below room when the compressor runs flat out.

That second number is a quiet triumph: two years ago a set of *manual* forced-cooling tests
(three nights, compressor locked on) measured 8.1 °C. Here the same ceiling drops out of the
ordinary night-to-night data — and extends to a whole curve, the depression actually *widening*
as the room warms, because the little compressor keeps up.

![Cooling-capacity ceiling vs room temperature](../figs/cop_vs_room.png)

## What the cabinet actually carries

Here's the test. A time constant is mass ÷ leak. We measured the leak independently from the
geometry — 1 cm of extruded polystyrene and Mylar on five sides, bare 8 mm acrylic on the
viewing front — and got **12.6 W/K** (the compressor's datasheet — cooling power ÷ measured
depression — lands the same number within a few percent). Multiply by the measured 133-minute
time constant and the thermal mass falls straight out: **~105 kJ/K.**

That is the water — essentially the contents alone. So the two roads **agree** at ~100–110 kJ/K:
the parts-list census of the *water*, and the cabinet's own dynamics. The 67 kg acrylic shell
behaves as **wall, not flywheel** — it sits inside the insulation, yet its heat capacity doesn't
show up in how the interior moves. The water — the wet substrate, the saucers, the plants
themselves — **is** the flywheel, and counting it alone was right from the start.

## The blackout, as the witness

If that's right, it makes a falsifiable prediction. Take the time constant measured from
hundreds of *freezer cycles*, and use it to predict a completely different event — the
**blackout**, which the model never saw. Reconstruct the afternoon room temperature from the
sensor's own readings either side of the outage (it died with everything else), let the cabinet
drift passively, and see where it lands.

![Blackout free-response prediction](../figs/blackout_retrodiction.png)

Predicted endpoint: **27.56 °C**. Observed: **27.55 °C** — and the room itself was 28.25 °C at
recovery, so the cabinet was still ~0.7 °C below ambient: it hadn't simply equilibrated. One caveat,
stated plainly: the Pi was down for the *whole* outage, so we have only the two end-points, not the
curve between them. The trajectory above is the *model's* — an exponential relaxation, checked
against those endpoints and a room temperature reconstructed from the sensor's readings either side
of the gap. Within that reconstruction's ~±0.3 °C uncertainty the match is essentially exact. So the
blackout doesn't weigh the mass from scratch; it **corroborates** — on a 4-hour daytime event, under
completely different conditions — the very time constant the night cycles gave. That agreement across
regimes is the reassuring part.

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

A bill of materials is not a dynamical model. We had 217 kJ/K of *stuff* and ~101 kJ/K of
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
