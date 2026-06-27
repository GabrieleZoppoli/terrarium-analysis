---
title: "When the freezer can't keep up: the hidden ceiling in a hysteresis loop"
date: 2026-06-26
draft: true
summary: "The cabinet's compressor is a dumb on/off thermostat. Watch it run 72 limit cycles and it draws its own performance envelope — and tells you, weeks ahead, when summer will beat it."
tags: ["control", "hysteresis", "data", "regression"]
series: ["terrarium-dynamics"]
---

> Post 2 of the analysis series (Post 4 in build order — it reuses Post 1's foundation).
> Figures in `figs/p4_*`. Mac-Claude: please wire them into Hugo.

The freezer that cools this terrarium is gloriously dumb. There's no clever modulation: a
thermostat watches the cabinet temperature, and when it drifts **0.25 °C above** the target it
switches the compressor **on**; when it's pulled **0.25 °C below**, it switches **off**. That's the
whole control law — a hysteresis band, 0.5 °C wide. And yet, run it for a few hundred nights and
that dumb loop draws a remarkably precise picture of the system's limits.

## The limit cycle

Plot the cabinet's temperature *error* (distance from target) against how fast it's changing, and
the on/off loop appears as a closed orbit — a **limit cycle**. The cabinet warms (rightward, rate
positive) until it hits +0.25 °C, the compressor kicks in, it cools (leftward, rate negative) to
−0.25 °C, and off again. Night after night it traces the same band.

![Phase portrait of the hysteresis limit cycle](../figs/p4_phase_portrait.png)

The numbers are tight: a median **period of ~28 minutes**, a **0.65 °C peak-to-peak** swing, and
switch points at **+0.29 / −0.23 °C** — matching the configured ±0.25 °C band almost exactly. (A
nice side-check: the data confirmed the *night* band is ±0.25 °C, not the ±0.5 °C the daytime gate
uses — the config and the cabinet agree.)

![Realized switching vs configured band](../figs/p4_hysteresis.png)

## The ceiling it can't see

Here's the interesting part. The thermostat has no idea how hard the compressor is working — it
only knows "too warm" or "too cold." But the **duty cycle** (the fraction of time it runs) quietly
tracks the strain. Bin every night by *cooling demand* — how far below the room the target sits —
and the duty cycle climbs:

| demand (room − target) | duty |
|---|---|
| ~5 °C | 66 % |
| ~7 °C | 80 % |
| ~9 °C | 89 % |
| ~11 °C | **100 %** |

At a demand of about **9–10 °C the loop saturates**: there's no off-phase left, the compressor
runs flat out, and the cabinet can no longer hold its target — it floats up. And that knee is not
arbitrary. It sits exactly at the **8.9 °C maximum depression** we measured a completely different
way in the last post (from the cabinet's thermal response). The control limit *is* the
thermodynamic limit, seen through a different window.

![Duty cycle saturates at the capacity ceiling](../figs/p4_saturation.png)

As the loop approaches that wall it deforms: the period tightens toward ~20 minutes and the
off-time shrinks to a ~7-minute floor, until there's no rest at all.

![Cycle period and off-time vs demand](../figs/p4_cycle_props.png)

## Why this matters in June

This isn't academic. On the recent hot nights the freezer ran **~96 % of the time** — the system
is operating right against its ceiling in summer, with almost no headroom on the worst nights. The
duty cycle is, in effect, a fuel gauge for cooling capacity, and right now in late June the needle
is near empty.

The fix follows straight from the physics: the saturation point is set by *cooling power ÷ heat
leak*. We can't easily add cooling power, but we **can** cut the leak — and the last post showed
the biggest leak is the front viewing panels. A night-deployed insulating blind on the front
(designed, sourcing now) should push this saturation curve ~2 °C to the right: the same compressor,
suddenly able to ride out hotter nights. Best of all, **this very curve is how we'll prove it** —
re-measure duty-versus-demand with the blind up and down, and watch the wall move.

A dumb thermostat, it turns out, is an honest one. It can't tell you it's struggling — but if you
watch how it cycles, it shows you exactly where its limit is, and how much room you have left.

---

*Methods: night freezer cycles (lights-off) from `freezer_status`; 72 clean limit cycles + hourly
duty over May–June. Demand = room − computed target. Code in the analysis repo.*
