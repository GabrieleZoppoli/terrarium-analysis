# Design Spec — Cooling Mist (peak-hour evaporative punch)

- **Date:** 2026-06-27
- **Status:** DEPLOYED + verified live 2026-06-27 (MIST_LEN=45 s, DAILY_CAP=3, WINDOW 08:00–20:00, no RH ceiling)
- **Related:** `mist-burst-ab-2026-05-31` (active 10/20 s A/B), `nr-changes-2026-06-26` (`mist_long`), front-door-insulation (sibling cooling lever), blog Post 5 (evaporative cooling), `incident-2026-06-27-false-freezer-alerts` (freezer daytime gate).

## 1. Motivation
On hot days the daytime cabinet floats in the **24–25 °C** band: the freezer is gated OFF below 25 °C (daytime emergency-only, to prevent stale-target runaway), and the T-PID fans (active at T≥24) defend the ceiling but can't always hold it. The "third cooling lever" — evaporative misting — adds **rate-limited punches** to shave the peak and reduce freezer trips. Operator has observed long manual mists dropping cabinet temp ~1.5 °C, **even at high RH** (see §6).

## 2. Control map (verified from flows 2026-06-27)
- `T < 24` → **H-PID** (fans serve humidity); freezer per night hysteresis.
- `T ≥ 24` → **T-PID**: fans accelerate, `error=(T−24)×5` (PID Controller H/T, `TEMP_PID_THRESHOLD=24.0`).
- `T ≥ 25` (daytime) → freezer emergency override ON (hysteresis ON 25.0 / OFF 24.5); T-PID fans keep assisting.

The Cooling Mist operates in the **24–25 daytime band, layered on top of the T-PID fans** (which carry the continuous load; the mist supplies peak punches).

## 3. Trigger — fire one cooling mist when ALL hold
1. `pid_control_mode == 'temperature'` (i.e. `T ≥ 24.0`)
2. daytime window **08:00–20:00** (at night the freezer cools freely; a mist would only over-humidify)
3. cooldown elapsed since last cooling mist (`COOLDOWN`)
4. today's cooling-mist count `< DAILY_CAP`
5. existing safety gates: water ≥ 15 %, door closed, `manual_fan_mode == auto`

**No RH ceiling** (see §6).

On fire: open the mister for `MIST_LEN`; the existing **"Mist fan stop (selective)"** interlock applies automatically (T-PID → outlet P45/impeller P46 = 50, coil P44/circ P12 = 0, so the mist evaporates into gentle circulation instead of condensing on the cold coil). Set `mist_long=1`; log `cooling_mist=1` (stamped temp+RH); increment the daily counter.

## 4. Parameters
| Param | Value | Notes |
|---|---|---|
| `TRIGGER_T` | 24.0 °C | = T-PID engagement; pre-empts the climb to the 25 °C freezer trip |
| `WINDOW` | 08:00–20:00 | aligns with the freezer daytime gate |
| `MIST_LEN` | **45 s** | trimmed from the operator's 60 s instinct for bottom-water runoff only; instrument via tank-depletion + upcoming webcam, then re-tune |
| `DAILY_CAP` | **3** | up to 3 cooling mists/day (+ the 90 s dawn = ≤ 4 long mists; ~135 s cooling water ≈ the original 2×60 s budget at the shorter 45 s length) |
| `COOLDOWN` | 60 min | min interval between cooling mists |
| `RH_CEILING` | **none** | operator override — §6 |

## 5. Logging / experiment isolation
- Fires on its **own** trigger node — it does **not** pass through the auto humidity-burst 10/20 s coin-flip, so it **will not confound** the active `mist-burst-ab-2026-05-31`.
- Sets `mist_long=1` (reuses the `mistlong_on/off` path) and writes a **new `cooling_mist`** measurement (1 at fire, with temp + RH) so Post 5 separates cooling mists from the dawn mist and the auto bursts.
- Daily counter resets at midnight (reuse the existing mist-counter midnight-reset inject).

## 6. Why no RH ceiling (operator override)
The operator has repeatedly observed misting cooling the cabinet **even at high RH**. Two non-exclusive reasons: (a) the RH probe likely **over-reads near saturation**; (b) evaporative cooling depends on **local airflow / surface geometry** a single bulk-RH number can't capture. A humidity-only gate would wrongly suppress effective cooling. The mist is bounded instead by **`DAILY_CAP` + `COOLDOWN`** (total cooling-mist water/day = `DAILY_CAP × MIST_LEN`, small and fixed). Future closed-loop refinement: gate on **bottom-water runoff** via the upcoming webcam CV, not RH.

## 7. Safety / reuse
- **Reuses:** mister on/off path, fan interlock, water + door gates, `mist_long`, midnight-reset.
- Mister-failsafe (alerts if mister ON > 150 s) is unaffected (`MIST_LEN ≤ 60 s`).
- Water bounded: ≤ `DAILY_CAP × MIST_LEN` per day for cooling (≤ 90 s at defaults), plus the 90 s dawn mist.

## 8. Validation (feeds blog Post 5)
- Event-study: `cooling_mist` events vs ΔT(cabinet) over the following N minutes; split freezer-on vs freezer-off subsets.
- Track freezer daytime-start frequency before/after; tank-depletion rate; (later) bottom-water via webcam.

## 9. Implementation sketch (for writing-plans)
- New function node **"Cooling Mist Trigger"** on the temp-update path: evaluates the §3 gates; holds daily counter + last-fire timestamp in context; on fire → existing "on mister" path with an off-timer at `MIST_LEN`, plus `mist_long=1` and the `cooling_mist` log.
- New `influxdb out` for `cooling_mist` (reuse an existing influx config).
- Wire daily-counter reset to the existing midnight reset.
- **Backup flows before editing**; verify with a forced (gated) test fire + log check.

## Decided (2026-06-27)
- `MIST_LEN` = 45 s, `DAILY_CAP` = 3 cooling mists/day, `WINDOW` = 08:00–20:00, no RH ceiling.

## Deployment (2026-06-27, LIVE)
Hot-deployed via the NR admin API (`POST /flows`, type `nodes`) — no restart, existing control untouched. Backup: `~/.node-red/flows_backup_20260627_before_coolmist.json`.

New nodes on the **Humidity tab** (`1bbee654a669e6d5`):
`coolmist_tick_001` (inject, 30 s) → `coolmist_trigger_001` (function: gates + date-keyed daily counter + 60 min cooldown) → [`on mister` `1576519cb390dfb9`, `mistlong_on_001`, `coolmist_on_log_001`, `coolmist_offdelay_001` (delay 45 s)] → off path [`off mister` `20105c065a720527`, `mistlong_off_001`, `coolmist_off_log_001`]; logging via `coolmist_influx_001` → measurement **`cooling_mist`** (1 on / 0 off).

**Tuning:** edit the `const`s at the top of `Cooling Mist Trigger` (`DAILY_CAP`, `COOLDOWN_MS`, `TRIGGER_T`); `MIST_LEN` = the `coolmist_offdelay_001` delay timeout. Re-deploy via the editor or `POST /flows`.

**First live fire verified:** 16:14:16 CEST at T=24.43 °C → mister ON (verified) → OFF at +47 s → `cooling_mist`/`mist_long` 1→0 logged → Tapo polled OFF. Bounded 1/3 today.
