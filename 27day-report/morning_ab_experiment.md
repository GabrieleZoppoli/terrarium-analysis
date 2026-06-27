# Morning Fan A/B Experiment Design

## Hypothesis

The humidity spike observed after lights-on (~07:00 CET) is driven by condensate
evaporation from surfaces heated by the 4×100W LEDs. The current morning blast
(MAX_SPEED=255 from 04:00–07:00) may worsen this by:

1. Pushing warm room air (22°C, 58% RH) into the cold terrarium (14°C),
   adding absolute moisture that raises RH in the cold environment
2. Adding convective heat that accelerates condensate evaporation
3. Having a humidity response time of 4.3 hours (from transfer function analysis),
   meaning any moisture added at 04:00–06:00 persists well into late morning

The 27-day stratified regression found fans **increase** humidity during 04:00–08:00
(+10.5 %RH/hr per 100 PWM, R²=0.14), but this needs causal confirmation.

## Treatments

### A — "Shock therapy" (full blast, no breakfast cap)

- **Fan MAX_SPEED = 255** from 04:00 continuously until PID has reduced
  humidity excess to ≤3% (i.e., until normal PID control is sufficient)
- **Ignore the weekday 180 cap** entirely — fans stay at 255 even during
  06:30–08:00
- Rationale: test whether sustained maximum air exchange can overpower the
  condensate evaporation pulse. The weekday cap currently interrupts the
  blast right when humidity is peaking.

### B — "Gentle morning" (minimal fans, let physics work)

- **Fan speed = 75 PWM** from 04:00 through the entire morning until the
  PID catches up (humidity excess ≤3%)
- Minimal air exchange — just enough to prevent stagnation
- Rationale: less warm room air pushed in means less absolute moisture
  added to the cold terrarium. The lights warm surfaces gradually,
  condensate evaporates slowly, and the system equilibrates on its own
  thermal time constant (~2 hours)

### Control period

- After PID catches up (humidity excess ≤3%), both treatments revert to
  normal PID control with the standard MAX_SPEED schedule for the rest
  of the day
- Night mode (00:00–04:00) remains unchanged: fans OFF

## Implementation

### Where to modify

**PID Controller node** (`5cfb0aa8d4fb355f`), in the MAX_SPEED scheduling
section (currently lines ~116–125 of the function).

### New code logic

```javascript
// === MORNING A/B EXPERIMENT ===
// Determine treatment for today
const now = new Date();
let experimentDate = new Date(now);
// Use "terrarium day" starting at 04:00
if (now.getHours() < 4) {
    experimentDate.setDate(experimentDate.getDate() - 1);
}
const startOfYear = new Date(experimentDate.getFullYear(), 0, 0);
const dayOfYear = Math.floor((experimentDate - startOfYear) / 86400000);
const isTreatmentA = (dayOfYear % 2 === 0);  // even=A, odd=B

// Morning experiment window: 04:00 until humidity excess ≤ 3%
const inMorningWindow = (mins >= 240);  // after 04:00
const humiExcess = actual_h - target_h;  // positive = too humid
const pidCaughtUp = (humiExcess <= 3.0);
const experimentActive = inMorningWindow && !pidCaughtUp && (mins < 720); // safety cutoff at 12:00

if (experimentActive) {
    MAX_SPEED = isTreatmentA ? 255 : 75;
} else {
    // Normal schedule for rest of day
    if (isWeekend) {
        if (mins >= 420 && mins < 600) MAX_SPEED = 180;
        else if (mins >= 600 && mins < 1020) MAX_SPEED = 255;
        else MAX_SPEED = 230;
    } else {
        if (mins >= 390 && mins < 480) MAX_SPEED = 180;
        else if (mins >= 480 && mins < 1020) MAX_SPEED = 255;
        else MAX_SPEED = 230;
    }
}

// Log experiment status
const experimentMode = experimentActive ? (isTreatmentA ? "A-blast" : "B-gentle") : "normal";
global.set('payload.morning_experiment', experimentActive ? (isTreatmentA ? 1 : 2) : 0);
```

### InfluxDB logging

Add to Data Logger (Utilities tab):

- **`morning_experiment`** measurement: 0 = normal/inactive, 1 = Treatment A active, 2 = Treatment B active
- Logged every 60s like other measurements
- This allows post-hoc identification of which treatment was active at any timestamp

### Safety

- **12:00 cutoff**: If humidity excess hasn't dropped below 3% by noon,
  experiment window closes and normal schedule resumes. This prevents
  Treatment B from keeping fans at 75 all day if conditions are unusual.
- **Door safety**: Existing door safety mode overrides everything — not affected.
- **Mister gate**: Existing mister-blocks-fans logic is upstream — not affected.

## Primary Metric

**Integrated humidity excess from 04:00 to 13:00:**

```
E = ∫₀₄:₀₀¹³:₀₀ max(0, actual_H − target_H) dt
```

Units: %-hours. Lower is better. This captures both the peak excess and how
long it takes to resolve.

## Secondary Metrics

1. **Peak humidity excess** (max of actual − target during 04:00–13:00)
2. **Time to recover** (first time humidity excess drops below 3% after lights-on)
3. **Temperature at recovery** (how warm is the terrarium when humidity normalizes)
4. **Morning temperature trajectory** (does Treatment A warm faster than B?)

## Duration

- **Minimum 7 days per treatment** (14 days total with alternation)
- **Recommended 10 per treatment** (20 days) for robustness against
  day-to-day room condition variation
- Alternating days (even day-of-year = A, odd = B) to balance weather/seasonal drift

## Analysis Plan

Script: `~/terrarium-analysis/27day-report/morning_ab_analysis.py` (to be written after data collection)

1. Export data from InfluxDB for experiment period
2. Label each day by treatment using `morning_experiment` measurement
3. Compute primary metric (integrated excess) for each day
4. Compare distributions: Welch's t-test + effect size (Cohen's d)
5. Control for room conditions (room_temperature, room_humidity) via regression
6. Plot: hourly humidity profiles A vs B with confidence bands
7. Plot: temperature profiles A vs B (check for warming difference)

## Balance Checks

Before analyzing results, verify:
- Room temperature similar across A and B days (no systematic weather bias)
- Room humidity similar across A and B days
- Freezer duty similar (no confounding from compressor differences)
- Same number of mist events per treatment

## Expected Outcomes

- **If A wins** (lower excess): brute-force air exchange overpowers the
  condensate pulse, and the weekday 180 cap was the bottleneck. Action:
  remove the weekday cap during morning hours.
- **If B wins** (lower excess): the morning blast was indeed counterproductive.
  The cold terrarium benefits from gentle air exchange while lights warm it
  gradually. Action: reduce morning MAX_SPEED to 75–100 until terrarium
  reaches ~18°C.
- **If no difference**: the morning excess is dominated by condensate
  evaporation physics and fan speed is irrelevant. Action: accept the
  excess as thermodynamically inevitable, focus on other interventions
  (e.g., misting suppression, target curve smoothing).

## Timeline

- **Day 0**: Implement code changes in Node-RED PID controller
- **Days 1–20**: Data collection (alternating A/B)
- **Day 21**: Run analysis script, evaluate results
- **Day 22+**: Implement winning treatment permanently

---

*Designed: March 23, 2026*
*Based on: 27-day circadian analysis (cosinor, transfer function, stratified regression)*
