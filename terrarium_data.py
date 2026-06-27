"""Shared data foundation for the terrarium analysis blog series.

Pulls from InfluxDB 1.8 (localhost:8086): DB 'highland' (1-yr retention) and
'highland_archive' (hourly rollups). Field is literally named `value`.

NEVER read /dev/arduino here — InfluxDB only. Reused by Posts 1-4.
"""
import json
import urllib.parse
import urllib.request

import numpy as np
import pandas as pd

INFLUX_URL = "http://localhost:8086/query"
DB = "highland"

# Mains blackout 2026-06-25, 14:58 -> 18:48 CEST (= 12:58 -> 16:48 UTC). No telemetry inside.
BLACKOUT_UTC = ("2026-06-25T12:58:00Z", "2026-06-25T16:48:00Z")

# Room sensor (DietPi) coverage: two clean blocks split by the dead-PSU hole (Jun 2-16).
# Boundaries in UTC (CEST = UTC+2). Inner-join on room presence auto-drops the May 20-21 gap.
ROOM_WINDOWS_UTC = [
    ("2026-05-11T22:00:00Z", "2026-06-01T22:00:00Z"),
    ("2026-06-17T00:00:00Z", None),  # None -> now
]

# Standard measurement -> short column name used across the series.
COLUMNS = {
    "T": "local_temperature",
    "RH": "local_humidity",
    "VPD": "vpd",
    "Troom": "room_temperature",
    "RHroom": "room_humidity",
    "Ttgt": "target_temperature_computed",
    "frz": "freezer_status",
    "light": "light_status",
    "mist": "mister_status",
    "P": "power_consumption",
    "fan": "fan_speed",
    "water": "water_level_local",
}
STATE_COLS = {"frz", "light", "mist"}  # 0/1 step signals -> ffill, round


def query(q, db=DB, epoch="ms"):
    params = urllib.parse.urlencode({"db": db, "q": q, "epoch": epoch})
    url = f"{INFLUX_URL}?{params}"
    with urllib.request.urlopen(url, timeout=120) as r:
        return json.load(r)


def _now_utc_iso():
    return pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch(measurement, start, end=None, field="value", db=DB):
    """Fetch a single measurement as a numeric Series (UTC index), chunked to dodge
    any server-side row cap. `start`/`end` are RFC3339 UTC strings; end None -> now."""
    if end is None:
        end = _now_utc_iso()
    t0 = pd.Timestamp(start)
    t1 = pd.Timestamp(end)
    pieces = []
    step = pd.Timedelta(days=5)
    a = t0
    while a < t1:
        b = min(a + step, t1)
        q = (f'SELECT "{field}" FROM "{measurement}" '
             f"WHERE time >= '{a.strftime('%Y-%m-%dT%H:%M:%SZ')}' "
             f"AND time < '{b.strftime('%Y-%m-%dT%H:%M:%SZ')}'")
        res = query(q, db=db)
        for st in res.get("results", []):
            for s in st.get("series", []):
                cols = s["columns"]
                vals = s["values"]
                df = pd.DataFrame(vals, columns=cols)
                pieces.append(df)
        a = b
    if not pieces:
        return pd.Series(dtype=float, name=measurement)
    alldf = pd.concat(pieces, ignore_index=True)
    idx = pd.to_datetime(alldf["time"], unit="ms", utc=True)
    s = pd.Series(pd.to_numeric(alldf[field], errors="coerce").values, index=idx, name=measurement)
    return s[~s.index.duplicated(keep="last")].sort_index()


def build_grid(start, end=None, freq="60s", cols=None):
    """Aligned DataFrame on a fixed time grid. Sensors -> resample mean; state signals
    (frz/light/mist) -> ffill (short gaps) + round. Adds `gap` flag where T was missing."""
    if end is None:
        end = _now_utc_iso()
    cols = cols or COLUMNS
    idx = pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq=freq)
    out = pd.DataFrame(index=idx)
    raw_cov = {}
    for key, meas in cols.items():
        s = fetch(meas, start, end)
        raw_cov[key] = int(s.notna().sum())
        if s.empty:
            out[key] = np.nan
            continue
        r = s.resample(freq).mean()
        out[key] = r.reindex(idx)
    for key in (STATE_COLS & set(cols)):
        out[key] = out[key].ffill(limit=5).round()
    # gap flag: T absent for this grid cell (real sensor outage incl. blackout)
    out["gap"] = out["T"].isna()
    out.attrs["raw_coverage"] = raw_cov
    return out


def in_blackout(ts_index):
    a, b = (pd.Timestamp(BLACKOUT_UTC[0]), pd.Timestamp(BLACKOUT_UTC[1]))
    return (ts_index >= a) & (ts_index <= b)


def night_mask(df):
    """True where lights are OFF (LED heat load absent) -> clean thermal energy balance."""
    return df["light"].fillna(1).astype(float) < 0.5


# Matplotlib theme for consistent blog figures.
THEME = {
    "figure.figsize": (9, 5.2),
    "figure.dpi": 120,
    "savefig.dpi": 150,
    "savefig.bbox": "tight",
    "font.size": 11,
    "axes.titlesize": 13,
    "axes.titleweight": "bold",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "axes.prop_cycle": __import__("cycler").cycler(
        color=["#1b6ca8", "#d1495b", "#2e7d32", "#e6a817", "#6a4c93", "#555555"]),
}

COL = {"cabinet": "#1b6ca8", "room": "#2e7d32", "target": "#d1495b",
       "model": "#e6a817", "accent": "#6a4c93", "muted": "#888888"}


def apply_theme():
    import matplotlib.pyplot as plt
    plt.rcParams.update(THEME)
