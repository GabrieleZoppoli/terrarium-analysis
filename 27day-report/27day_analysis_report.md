# 27-Day Terrarium Analysis Report

**Period**: February 22 – March 21, 2026 (23 clean days after excluding 4 outlier days)
**System**: Highland cloud forest terrarium "Roraima", Genoa, Italy
**Data source**: InfluxDB `highland` database, 1-minute resolution

**Outlier exclusions**: Feb 26–28 (forced cooling capacity tests with freezer locked ON) and Mar 4 (WiFi outage — Tapo plugs unreachable). These 4 days are excluded from all analyses to avoid distorting statistics from normal operation.

**Sign convention**: `difference_humidity = target − actual` (negative means actual is above target, i.e. too humid). `difference_temperature = target − actual` (positive means actual is below target, i.e. too cold).

---

## 1. Diurnal Microclimate Profile

**Plot**: `diurnal_profile.pdf` | **Script**: `diurnal_profile.py`

### Temperature

The terrarium follows a damped sinusoidal pattern driven by 15-hour time-shifted Colombian weather data. Nighttime temperatures settle to 14–16°C (coolest at 03:15 CET, mean 14.2°C), while daytime peaks reach ~21°C around 14:45 CET. The room stays flat at ~22°C, meaning the terrarium operates 2–8°C below ambient at all times.

The target temperature has sharp step-like transitions (14–23°C) that the terrarium's thermal mass cannot follow instantly. The morning transition at ~07:00 CET produces the largest tracking error — the target jumps abruptly from ~14°C to ~23°C, but the terrarium warms gradually over several hours. This is the physically correct response of a glass enclosure with high thermal mass; the plants experience a natural dawn-like ramp regardless of the target curve.

### Humidity — The Key Finding

**The terrarium runs above target humidity 100% of the time.** The system is persistently too humid, not too dry. This is the dominant performance characteristic.

| Period | Humidity Excess (actual − target) | Interpretation |
|--------|----------------------------------|----------------|
| Night 00:00–04:00 | +1–2% | Near-target, well controlled |
| Morning 05:00–06:00 | +4–9% | Rapidly increasing excess |
| **Morning 07:00–08:00** | **+11–12%** | **Worst period — target drops sharply at "sunrise" but terrarium can't shed moisture** |
| Midday 09:00–12:00 | +8–10% | Fans working to reduce excess |
| Afternoon 13:00–16:00 | +3–6% | Gradually improving |
| Evening 17:00–19:00 | +1–2% | Best daytime tracking |
| Night 20:00–23:00 | +1–2% | Good control |

The morning excess is the system's central challenge: at 07:00, the Colombian weather target drops humidity (sunrise in Colombia = afternoon drying), but the terrarium is cold (~16°C) and saturated from overnight condensation and misting. Cold air holds less moisture in absolute terms, so relative humidity stays high even as the target drops. The fans (running at MAX_SPEED=255 during the 04:00–07:00 morning blast) are the primary tool for fighting this excess — they exchange humid terrarium air with drier room air (~58% RH).

### VPD

VPD stays below 0.4 kPa for most of the day, only entering the 0.4–0.8 kPa range during the warmest afternoon hours (~10:00–18:00 CET, 21.3% of the time). For cloud forest species — Heliamphora, Dracula orchids, highland Nepenthes — persistently low VPD is appropriate and deliberate.

---

## 2. PID Three-Regime Controller Performance

**Plot**: `pid_performance.pdf` | **Script**: `pid_performance.py`

### Single-Regime Operation

The temperature PID mode was **never activated** during the entire period. T_max was 22.9°C, staying 1.1°C below the 24°C mode-switch threshold. The system operated as a single-regime **humidity** controller throughout.

### Humidity Excess (the real error metric)

| Metric | Value |
|--------|-------|
| Mean excess | +4.80% above target |
| Median excess | +2.26% |
| Std deviation | 5.99% |
| Too humid | 84.4% of the time |
| Too dry | 15.6% of the time |
| Worst hour | 07:00 (+11.8% excess) |
| Best hour | 18:00 (+0.9% excess) |

The persistent humidity excess means the PID is constantly working to **dry** the terrarium, not humidify it. Fans are the primary drying actuator — they exchange saturated terrarium air with drier room air.

### Fan Response

Fan speed correlates positively with humidity excess (r = +0.686): higher excess humidity drives higher fan output. This confirms the PID is functioning correctly — it's a humidity-reduction controller that uses fans as its actuator.

| Condition | Mean Fan Speed |
|-----------|---------------|
| Freezer OFF | 177 PWM (fans compensating without compressor cooling) |
| Freezer ON | 111 PWM (lower effort, freezer also reduces humidity via condensation) |

---

## 3. Wet-Bulb / Fan Deconvolution

**Plot**: `wetbulb_27day.pdf` | **Script**: `wetbulb_27day.py`

### The Question

Fans exchange terrarium air with room air. This achieves two things simultaneously: (1) it **reduces humidity** by replacing saturated terrarium air with drier room air, and (2) it introduces **warm** room air into a cold terrarium. The question is: at what point does the temperature penalty outweigh any evaporative cooling benefit?

### Room Conditions

| Variable | Mean |
|----------|------|
| Room dry-bulb | 22.2°C |
| Room humidity | 58.0% |
| Room wet-bulb | 16.7°C (range 14.0–18.8°C) |
| Terrarium temp | 17.8°C |
| T above WBT | +1.2°C |

The terrarium sits on average only 1.2°C above room wet-bulb, very close to the evaporative cooling limit.

### OLS Regression

| Variable | Coefficient | Interpretation |
|----------|-------------|----------------|
| Fan speed | +0.000292/PWM | Fans cause net warming at the typical operating point |
| Freezer ON | −0.054°C/5min (−0.64°C/hr) | Freezer is the dominant cooling actuator |
| Fan × T_above_wb | −0.000048/PWM/°C | Fans become more effective as T rises above WBT |

### Fan Crossover Point

Fans provide net cooling only when the terrarium is more than **~6°C above room wet-bulb** — a condition that almost never occurs in normal operation. Below this threshold, fans cause net warming.

However, this is not a problem: **the fans' primary purpose is humidity reduction, not cooling**. The temperature cost of running fans is an acceptable trade-off for maintaining humidity control. The freezer handles cooling independently.

---

## 4. Freezer Duty Cycle

**Plot**: `duty_cycle_analysis.pdf` | **Script**: `duty_cycle_analysis.py`

### Schedule

The freezer is controlled by Node-RED on a schedule linked to the photoperiod:
- **Evening ON**: ~19:17 CET (consistently, shifts by ~1 min with photoperiod)
- **Morning OFF**: ~07:00 CET
- Night duty: 60–96% (highest at 20:00)
- Day duty: 5–15% (lowest at 09:00)

The 24.75°C threshold in Node-RED was never reached during this period — the freezer's schedule-based control kept temperatures well below this safety threshold.

### Compressor Thermostat Cycling (Short Cycles)

| Metric | Value |
|--------|-------|
| Overall duty | 43.2% |
| Daily runtime | 9.6 hrs |
| Total cycles | ~200 (23 clean days) |
| ON duration: median | 13 min |
| OFF duration: median | 8 min |

The short cycles (median 13 min ON / 8 min OFF) are **not** a Node-RED hysteresis problem. They are the **chest freezer's own internal compressor thermostat** cycling at the nighttime temperature plafond.

### When Short Cycles Occur

Short cycles (<30 min) are concentrated almost exclusively at **00:00–06:00** — the nighttime plafond when the terrarium has reached its minimum temperature (~14°C). At this point:
1. The evaporator coil is cold enough
2. The compressor thermostat reaches its setpoint and shuts off
3. The coil warms slightly, thermostat triggers, compressor restarts
4. This produces rapid 10–15 minute ON/OFF cycles

By contrast, evening ON cycles (19:00–23:00) are typically **long continuous runs** (>2 hours) — the freezer working hard to cool the terrarium from its daytime peak back down toward the nighttime floor.

### Nighttime Plafond

| Metric | Value |
|--------|-------|
| Mean minimum temp | 13.9°C |
| Mean time of minimum | 03:15 CET |
| Plafond duration (within 0.3°C of min) | 42 min |
| Freezer duty during plafond | 68% |

The plafond represents the system's thermal equilibrium: heat entering from the room (at ~22°C) equals the cooling power of the freezer's intermittent compressor cycles. The 68% duty at plafond means the compressor still needs to run more than half the time just to maintain 14°C against an 8°C room-to-terrarium gradient.

---

## 5. Misting Effectiveness

**Plot**: `misting_analysis.pdf` | **Script**: `misting_analysis.py`

The mister is a **MistKing diaphragm pump** with a network of 20 nozzle points producing a fine fog, controlled by a Tapo P100 smart plug.

### Event Statistics

| Metric | Value |
|--------|-------|
| Total mist events (23 clean days) | ~400 |
| Daily mean | ~17/day |
| Mean humidity gain | +2.3% RH |
| Mean pre-mist humidity | 86.9% |
| Peak mist hour | 19:00 |

### Impulse Response

Each mist event produces a clear humidity pulse:
- **Peak**: +2.3% RH, reached 10–15 minutes after trigger
- **Decay**: Returns roughly to baseline after 25–30 minutes
- **Variance**: Large event-to-event variability (σ ~2–3%)

### Effectiveness by Conditions

- **Pre-mist humidity**: Weak inverse relationship — events at lower starting humidity produce slightly larger gains
- **Temperature**: Higher effectiveness at lower temperatures (cold air has lower absolute moisture capacity, so the same mist produces a larger relative humidity increase)
- **Time of day**: Highest gain during afternoon (15:00–16:00, ~3.5% RH) when the humidity deficit from target is largest; lowest at night when humidity is already near saturation

### Context

Given that the system is already too humid 84% of the time, misting might seem counterproductive. However, misting serves two important purposes: (1) it maintains humidity during brief dry spells (the 15.6% of time when humidity drops below target), and (2) it provides the fine fog that cloud forest species depend on for foliar moisture absorption — a benefit independent of bulk humidity levels.

---

## 6. Power Consumption

**Plot**: `power_analysis.pdf` | **Script**: `power_analysis.py`

### Overall Energy

| Metric | Value |
|--------|-------|
| Total energy (23 clean days) | ~60 kWh |
| Daily mean | 2.6 kWh |
| Mean power | 110W |
| Estimated monthly cost | ~€19.50 |
| Estimated annual cost | ~€235 |

### Component Decomposition (OLS)

| Component | Power Draw | Energy Share |
|-----------|-----------|--------------|
| Baseline (Pi, fans, sensors) | 27W | ~33% |
| Lights (4× ChilLED Logic Puck V3) | +93W | ~41% |
| Freezer (compressor) | +77W | ~26% |
| Mister (MistKing pump) | +4W | <1% |

Lights are the largest consumer at 41%, running ~8.7 hrs/day. The 93W measured draw (after potentiometer ceiling at ~60%) is consistent with 4× 100W pucks at reduced output.

The MistKing pump draws only ~4W, negligible in the energy budget. This is consistent with a small diaphragm pump that runs for brief 30-second bursts.

---

## 7. Lights-off Gate Validation

**Plot**: `lightsoff_gate_analysis.pdf` | **Script**: `lightsoff_gate_analysis.py`

### Gate Operation

The gate blocks outlet and impeller fans from lights-off (~19:47 CET) until 04:00, while allowing evaporator and circulation fans to continue.

### Cooling Rate Comparison

| Condition | Cooling Rate | N |
|-----------|-------------|---|
| Gate ON (outlet/impeller blocked) | **−0.40°C/hr** | ~1,300 |
| Gate OFF (all fans running) | **−0.16°C/hr** | ~1,200 |
| Difference | **−0.24°C/hr** | — |

The terrarium cools **2.5× faster with the gate active**. Blocking the outlet/impeller fans at night is clearly beneficial for temperature.

### Why This Works

After lights-off, the terrarium rapidly cools below room wet-bulb temperature (~16.7°C). At that point, running outlet/impeller fans pushes warm, moist room air into the terrarium, producing net warming. With these fans blocked, the terrarium cools passively via radiation and conduction — slower mechanisms, but they work in the right direction.

The gate doesn't block all fans: the evaporator fans (pin 44) and circulation fans (pin 12) continue running to distribute cold air from the freezer's evaporator coil. Only the outlet and impeller fans — which exchange terrarium air with room air — are blocked.

### WBT Crossover

The terrarium drops below room WBT around 20:00–21:00 CET and stays below until ~09:00 the next morning. The gate window (lights-off to 04:00) captures the most thermodynamically critical portion of this below-WBT period.

---

## 8. Cosinor Analysis — Circadian Rhythm Characterization

**Plot**: `cosinor_analysis.pdf` | **Script**: `cosinor_analysis.py`

### Method

Cosinor analysis (Nelson et al. 1979) fits sinusoidal models to circadian data. We fit both a single-component (24h fundamental) and multi-harmonic (24h + 12h + 8h) model to actual and target temperature and humidity. Comparing mesor (daily mean), amplitude (half the day-night swing), and acrophase (peak timing) between actual and target formally quantifies the system's tracking performance.

### Single-Component Cosinor (24h Fundamental)

| Signal | Mesor | Amplitude | Acrophase (CET) | R² |
|--------|-------|-----------|------------------|-----|
| Target T | 18.7°C | 4.35°C | 14.5h | 0.86 |
| Actual T | 17.8°C | 2.40°C | 13.4h | 0.78 |
| Target H | 78.4% | 5.86% | 03.2h | 0.60 |
| Actual H | 83.3% | 3.51% | 01.1h | 0.42 |

### Amplitude Damping & Phase Lag

| Variable | Target Amp | Actual Amp | Damping | Phase Lag |
|----------|-----------|-----------|---------|-----------|
| **Temperature** | 4.35°C | 2.40°C | **45%** | **−1.1h** (actual leads) |
| **Humidity** | 5.86% | 3.51% | **40%** | **−2.1h** (actual leads) |

The terrarium attenuates 45% of the target's daily temperature swing and 40% of the humidity swing — behaving as a low-pass filter with significant thermal mass. The negative phase lag (actual *leads* target) is counterintuitive but physically correct: the terrarium responds to the freezer schedule and solar cycle rather than tracking the Colombian weather target in real time.

### Multi-Harmonic Fit (24h + 12h + 8h)

Adding 12h and 8h harmonics captures sub-daily structure (morning/evening transitions):

| Variable | R² (single 24h) | R² (multi-harmonic) |
|----------|------------------|---------------------|
| Actual T | 0.78 | 0.78 |
| Target T | 0.86 | 0.87 |
| Actual H | 0.42 | 0.52 |
| Target H | 0.60 | 0.65 |

Humidity benefits most from the multi-harmonic model (+10 R² points), confirming that humidity has important sub-daily dynamics (morning misting pulse, afternoon drying) that the 24h fundamental alone misses. Temperature is well-described by the 24h fundamental alone — the terrarium's thermal mass filters out higher-frequency fluctuations.

---

## 9. Transfer Function & Cross-Correlation

**Plot**: `transfer_function.pdf` | **Script**: `transfer_function.py`

### Method

Treats the terrarium as a linear system where the target signal is the input and the actual microclimate is the output. Cross-correlation measures the tracking delay; spectral analysis (Bode plot) reveals the frequency-dependent gain — how well the terrarium follows fast vs. slow target changes.

### Cross-Correlation (Tracking Delay)

| Variable | Peak r | Lag |
|----------|--------|-----|
| Temperature | 0.87 | −35 min (actual leads) |
| Humidity | 0.73 | −105 min (actual leads) |

Temperature tracks the target very tightly (r = 0.87) with minimal delay. Humidity tracking is weaker (r = 0.73) with a 105-minute lead — consistent with the cosinor finding that actual humidity changes are driven by the freezer/light schedule rather than directly following the weather target.

### Bode Magnitude (Frequency Response)

| Period | Temperature |H| | Humidity |H| |
|--------|------------|------------|
| 24h | 0.54 | 0.60 |
| 12h | 0.49 | 0.52 |
| 8h | 0.30 | 0.38 |
| 6h | 0.22 | 0.33 |
| 4h | 0.15 | 0.23 |

The terrarium acts as a first-order low-pass filter. At the 24h fundamental, only ~55% of the target's amplitude passes through. Shorter-period variations are increasingly attenuated — at 4h period, only 15–23% passes through. This confirms the thermal mass provides heavy filtering of rapid target fluctuations.

### Time Constants

Estimated from the −6dB crossing frequency:

| Variable | Time Constant |
|----------|---------------|
| Temperature | ~115 min (1.9 hr) |
| Humidity | ~92 min (1.5 hr) |

### Step Response (Morning Transition)

Averaging the morning warm-up (04:00–14:00) across all 23 days:

| Variable | Step Size | 63% Response Time |
|----------|-----------|-------------------|
| Temperature | +8.2°C | +145 min (~2.4 hr) |
| Humidity | −15.2% | +255 min (~4.3 hr) |

Temperature reaches 63% of its target change in 2.4 hours — the system responds to the morning transition efficiently. Humidity takes nearly twice as long (4.3 hours), confirming it is the harder variable to control. The 4.3-hour humidity response time explains why the morning excess persists until midday.

---

## 10. Circadian-Stratified WBT Regression

**Plot**: `stratified_wbt_regression.pdf` | **Script**: `stratified_wbt_regression.py`

### Method

Instead of one pooled OLS regression (which confounds fan effects with the diurnal cycle), fits separate models for 6 circadian phases:

```
dT/dt = β₀ + β₁·fan + β₂·freezer + β₃·fan×T_above_wb + ε
dH/dt = β₀ + β₁·fan + β₂·freezer + β₃·fan×T_above_wb + ε
```

### Fan Temperature Effect by Phase

| Phase | Fan Effect (100 PWM) | Crossover | R² | N |
|-------|---------------------|-----------|-----|---|
| Night (00–04) | −2.3°C/hr | −1.2°C | 0.033 | 803 |
| Morning blast (04–08) | +11.5°C/hr | +15.1°C | 0.091 | 816 |
| Late morning (08–12) | +0.7°C/hr | +4.1°C | 0.012 | 776 |
| Afternoon (12–17) | −1.8°C/hr | +6.5°C | 0.009 | 945 |
| Evening (17–20) | −2.8°C/hr | +1.3°C | 0.152 | 575 |
| Night onset (20–00) | −1.2°C/hr | +0.8°C | 0.079 | 753 |

Key findings:
- **Morning blast (04–08)**: Fans cause strong **warming** (+11.5°C/hr per 100 PWM). At 5 AM the terrarium is ~15°C and room air is ~22°C — every fan exchange pushes warm air in. The crossover at +15.1°C above WBT is unreachable, meaning fans *always* warm during this phase.
- **Afternoon (12–17)**: Fans provide modest net **cooling** (−1.8°C/hr). The terrarium is at its warmest (~21°C) and 3.5°C above room WBT, so evaporative cooling contributes.
- **Evening (17–20)**: Strongest cooling effect (−2.8°C/hr). The freezer is running hard (−23°C/hr effect) and fans help distribute cold air. R² is highest here (0.152), indicating the model captures real dynamics.
- **Night (00–04) and night onset (20–00)**: Fans provide mild cooling (−1.2 to −2.3°C/hr), but these fans are mostly off (gate blocks outlet/impeller after lights-off).

### Fan Humidity Effect by Phase

| Phase | Fan Effect (100 PWM) | R² |
|-------|---------------------|----|
| Night (00–04) | −8.0 %RH/hr | 0.003 |
| Morning blast (04–08) | +10.5 %RH/hr | 0.140 |
| Late morning (08–12) | +1.8 %RH/hr | 0.005 |
| Afternoon (12–17) | −4.7 %RH/hr | 0.014 |
| Evening (17–20) | +6.9 %RH/hr | 0.008 |
| Night onset (20–00) | +7.8 %RH/hr | 0.033 |

- **Morning blast (04–08)**: Fans **increase** humidity (+10.5 %RH/hr). R² is highest (0.140), indicating a robust effect. This is paradoxical since the morning blast is intended to dry the terrarium. Explanation: at 04:00 the terrarium is cold and near saturation; pushing room air in (22°C, 58% RH) adds absolute moisture that raises RH in the cold terrarium environment. The fans may be **counterproductive for humidity** during the coldest morning hours.
- **Afternoon (12–17)**: Fans **reduce** humidity (−4.7 %RH/hr). The terrarium is warm enough that room air is relatively drier in terms of RH, and fans successfully exchange humid terrarium air for drier room air.
- **Night (00–04)**: Fans reduce humidity (−8.0 %RH/hr), but R² is near zero — this phase has minimal fan activity due to the night mode.

### Caution: Morning Fan→Humidity Coefficient Is Likely Biased

The stratified regression shows a positive coefficient for fans→humidity during 04:00–08:00 (+10.5 %RH/hr per 100 PWM, R²=0.14). However, **this coefficient is almost certainly biased by reverse causality (endogeneity)**. The PID controller increases fan speed *in response to* rising humidity — so high fans and high humidity co-occur not because fans cause humidity, but because humidity causes fans.

The morning humidity spike is more plausibly driven by:
1. **Freezer shutdown at ~07:00** — the evaporator coil warms, condensate on the coil evaporates back into the air, and continuous dehumidification-by-condensation stops
2. **Lights turning on** — 400W of heat evaporates overnight condensate from plants, glass, and substrate
3. **Target step change** — Colombian "sunrise" drops the humidity target, but the terrarium's 4.3-hour humidity time constant means it cannot follow

The OLS regression includes a freezer term, but the freezer's ON→OFF transition is a step change whose aftereffects (coil warming, condensate re-evaporation) unfold over ~1 hour — dynamics that a linear coefficient cannot capture.

**Causal identification requires an instrument.** The suspended night A/B experiment used day-of-year parity as an IV for fan speed, achieving a first-stage F=20.6 and a causal estimate of −0.37% humidity per +10 PWM (fans *reduce* humidity). The morning A/B experiment deployed on 2026-03-23 uses the same exogenous assignment (even day = blast 255, odd day = gentle 75) to obtain causal morning-specific estimates via IV/2SLS.

---

## Cross-Cutting Insights

### 1. Humidity Excess is the Dominant Challenge

The terrarium runs above target humidity 84% of the time, with the worst excess at 07:00 (+12%). The entire PID system is effectively a humidity-reduction controller: fans are the primary actuator for exchanging saturated terrarium air with drier room air. The morning blast (04:00–07:00, MAX_SPEED=255) is the most important fan period for fighting the overnight humidity buildup.

### 2. Fans Are Humidity Actuators, Not Cooling Devices

The wet-bulb analysis shows fans cause net warming at the typical operating point. This is acceptable because their purpose is humidity control, not temperature reduction. The freezer handles cooling independently at −0.64°C/hr.

### 3. The Freezer is the Only Reliable Cooler

The compressor provides consistent cooling regardless of conditions. It runs on a photoperiod-linked schedule (ON at ~19:17, OFF at ~07:00) and produces 8°C of depression below room temperature at thermal equilibrium. At the nighttime plafond (~14°C), it short-cycles on its internal thermostat at ~68% duty — this is normal compressor behavior, not a control problem.

### 4. The System is a Low-Pass Filter with ~2-Hour Time Constant

Cosinor analysis and spectral transfer functions show the terrarium attenuates 45% of the target's daily temperature swing. Higher-frequency variations are filtered even more aggressively (85% attenuation at 4h period). The thermal time constant is ~115 min for temperature and ~92 min for humidity. This means the system fundamentally cannot track rapid target changes — the Colombian weather curve's sharp dawn/dusk transitions will always be smoothed into gradual ramps.

### 5. The Morning Humidity Spike Is Driven by Freezer Shutdown and Condensate Evaporation

The freezer turns OFF at ~07:00, stopping dehumidification-by-condensation and releasing moisture from the warming evaporator coil. Simultaneously, lights add 400W of heat that evaporates overnight condensate from surfaces. The stratified regression's positive fan→humidity coefficient during 04:00–08:00 is most likely an endogeneity artifact — the PID cranks fans up *because* humidity is spiking, not the other way around. The A/B experiment deployed 2026-03-23 will provide causal evidence on whether fan speed matters during this transition.

### 6. The System is Remarkably Stable

Over 23 clean days with no manual intervention: power consumption varied only ±15% day-to-day, the PID never switched modes, and all equipment cycled within expected parameters.

### 7. Energy Cost is Modest

At ~€235/year (~€19.50/month), dominated by lights (41%) and baseline electronics (33%). The MistKing pump is negligible at <1%.

---

## Recommendations

### R1. A/B Test on Morning Fan Speed (DEPLOYED 2026-03-23)

**Problem**: The morning humidity spike (+12% at 07:00–08:00) coincides with freezer shutdown (~07:00), lights turning on (400W condensate evaporation), and maximum fan speed (255 PWM). The stratified regression's positive fan→humidity coefficient is endogenous — the PID increases fans *because* humidity is rising, not the other way around. We cannot determine from observational data alone whether high fan speed helps or hurts during this transition.

**Root cause of morning humidity excess**: Most likely the freezer shutting down (ending dehumidification-by-condensation, releasing coil condensate) combined with lights evaporating surface condensate. The 4.3-hour humidity time constant means recovery takes until midday regardless of fan intervention.

**Action taken**: Deployed alternating-day A/B experiment:
- **Treatment A** (even day-of-year): MAX_SPEED=255, ignoring weekday 180 cap
- **Treatment B** (odd day-of-year): MAX_SPEED=75, gentle morning
- Active from 04:00 until humidity excess ≤3% or 12:00 safety cutoff
- Logged as `morning_experiment` in InfluxDB (0=normal, 1=A, 2=B)
- Analysis via IV/2SLS after 14–20 days of data collection
- Design doc: `morning_ab_experiment.md`

### R2. Daytime WBT-Aware Fan Speed Cap

**Problem**: Fans cause net warming when the terrarium is close to room wet-bulb temperature. During late afternoon (16:00–19:00), T_above_wb drops below +3°C and fans provide minimal cooling benefit while still warming the terrarium.

**Recommendation**: Add a WBT-based cap in the PID Controller node. When T_above_wb < 2°C, limit outlet/impeller fan PWM to 80–120. This preserves humidity control while reducing the temperature penalty.

**Caveat**: Since fans' primary purpose is humidity reduction, any cap must ensure humidity doesn't rise unacceptably. Monitor humidity excess before and after implementing.

### R3. Investigate Afternoon Misting Strategy

**Problem**: Mist events are most effective in the afternoon (+3.5% gain at 15:00–16:00) when the humidity deficit from target is largest. But the system is already too humid 84% of the time.

**Question**: Is misting firing when humidity is already above target? If so, the mist trigger threshold may need raising to avoid adding unnecessary moisture. The current +2.3% gain per event is modest, but 17 events/day accumulate.

### R4. Monitor T-PID Threshold in Summer

The three-regime PID's temperature mode (24°C threshold) was never activated. This should be re-evaluated during summer when room temperatures rise. The current freezer schedule may need extension during hot periods.

---

## Summary Table

| # | Recommendation | Impact | Effort |
|---|---------------|--------|--------|
| R1 | Morning fan A/B test **(deployed)** | High | Running (14–20 days) |
| R2 | WBT-aware fan speed cap | Medium | Low |
| R3 | Review misting trigger threshold | Medium | Low |
| R4 | Monitor T-PID in summer | Info | None |

---

## Appendix: Files

All analysis files are in `~/terrarium-analysis/27day-report/`:

| File | Description |
|------|-------------|
| `diurnal_profile.pdf` | 24h microclimate profiles (T, RH, VPD, tracking error) |
| `pid_performance.pdf` | PID error distributions, fan response, freezer cycling |
| `wetbulb_27day.pdf` | Fan deconvolution, WBT crossover, OLS regression |
| `duty_cycle_analysis.pdf` | Freezer runtime, cycle durations, compressor thermostat patterns |
| `misting_analysis.pdf` | Impulse response, effectiveness by conditions |
| `power_analysis.pdf` | Energy consumption, component decomposition |
| `lightsoff_gate_analysis.pdf` | Gate validation, cooling rate comparison |
| `cosinor_analysis.pdf` | Cosinor rhythm characterization, amplitude damping, phase lag |
| `transfer_function.pdf` | Cross-correlation, Bode magnitude, step response |
| `stratified_wbt_regression.pdf` | Phase-stratified fan effectiveness, morning blast analysis |
| `common.py` | Shared helpers (InfluxDB queries, outlier exclusion, WBT formula) |
| `regenerate_pdfs.py` | Utility to regenerate all PDFs from scripts |

---

*Generated: March 23, 2026 (corrected)*
*Data: InfluxDB `highland` database, Feb 22 – Mar 21 2026*
*23 clean days after excluding 4 outlier days (forced cooling tests + WiFi outage)*
