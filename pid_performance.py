#!/usr/bin/env python3
"""
PID Three-Regime Performance Analysis
Analyzes 27 days of terrarium PID controller data.
Run: python3 ~/terrarium-analysis/pid_performance.py
Output: ~/terrarium-analysis/pid_performance.png
"""

import json, subprocess, numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec
import warnings
warnings.filterwarnings("ignore")

def query_influx(q):
    result = subprocess.run(["curl","-s","-X","POST","http://localhost:8086/query?db=highland","--data-urlencode","q="+q], capture_output=True, text=True)
    return json.loads(result.stdout)

def influx_to_series(response, stmt=0):
    try:
        sd = response["results"][stmt]["series"][0]
        vals = sd["values"]
        idx = pd.to_datetime([v[0] for v in vals])
        s = pd.Series([v[1] for v in vals], index=idx, dtype=float)
        s.index = s.index.tz_localize(None)
        return s
    except (KeyError, IndexError):
        return pd.Series(dtype=float)

print("Fetching data from InfluxDB (27 days)...")
humi_err = influx_to_series(query_influx("SELECT mean(\"value\") FROM \"difference_humidity\" WHERE time > now() - 27d GROUP BY time(1m) fill(none)"))
temp_err = influx_to_series(query_influx("SELECT mean(\"value\") FROM \"difference_temperature\" WHERE time > now() - 27d GROUP BY time(1m) fill(none)"))
fan_speed = influx_to_series(query_influx("SELECT mean(\"value\") FROM \"fan_speed\" WHERE time > now() - 27d GROUP BY time(1m) fill(none)"))
pid_mode = influx_to_series(query_influx("SELECT last(\"value\") FROM \"pid_control_mode\" WHERE time > now() - 27d GROUP BY time(1m) fill(previous)"))
freezer = influx_to_series(query_influx("SELECT last(\"value\") FROM \"freezer_status\" WHERE time > now() - 27d GROUP BY time(1m) fill(previous)"))
local_temp = influx_to_series(query_influx("SELECT mean(\"value\") FROM \"local_temperature\" WHERE time > now() - 27d GROUP BY time(1m) fill(none)"))
print("Script stub saved - run the inline version for full analysis.")
