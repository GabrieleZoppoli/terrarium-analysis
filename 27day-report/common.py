"""Shared helpers for 27-day terrarium analyses."""

import requests
import pandas as pd
import numpy as np

INFLUX = "http://localhost:8086/query"
DB = "highland"
START = "2026-02-22T00:00:00Z"
END = "2026-03-21T12:00:00Z"

# Outlier days: forced cooling tests (Feb 26-28) + WiFi outage (Mar 04)
OUTLIER_DAYS = {"2026-02-26", "2026-02-27", "2026-02-28", "2026-03-04"}

def query(q):
    r = requests.post(INFLUX, params={"db": DB, "epoch": "s"}, data={"q": q})
    results = r.json().get("results", [{}])[0]
    if "series" not in results:
        return pd.DataFrame()
    s = results["series"][0]
    df = pd.DataFrame(s["values"], columns=s["columns"])
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df.set_index("time", inplace=True)
    return df

def exclude_outliers(df):
    """Remove outlier days from a timezone-aware DataFrame."""
    date_str = df.index.strftime("%Y-%m-%d")
    mask = ~pd.Series(date_str, index=df.index).isin(OUTLIER_DAYS)
    removed = (~mask).sum()
    if removed > 0:
        print(f"  Excluded {removed} rows from {len(OUTLIER_DAYS)} outlier days")
    return df[mask]

def wet_bulb(T, RH):
    """Stull (2011) wet-bulb temperature approximation."""
    return T * np.arctan(0.151977 * np.sqrt(RH + 8.313659)) + \
           np.arctan(T + RH) - np.arctan(RH - 1.676331) + \
           0.00391838 * RH**1.5 * np.arctan(0.023101 * RH) - 4.686035
