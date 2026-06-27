#!/bin/bash
# Read-only analysis runner: InfluxQL pulls + jq. No system writes outside this dir.
set -e
cd /home/pi/terrarium-analysis/pidstats-2026-06-10
Q='http://localhost:8086/query'

# 1) Join 5-min series
jq -n -c --slurpfile dh dh5m.json --slurpfile fs fs5m.json --slurpfile pm pm5m.json \
  --slurpfile wbt wbt5m.json --slurpfile lt lt5m.json -f join.jq > grid.ndjson
echo "JOIN rows=$(wc -l < grid.ndjson)"

# 2) Deliverables 1,2,3,6
jq -s -f stats.jq grid.ndjson > out_stats.json && echo "STATS ok"
# 3) Deliverable 4
jq -s -f hunting.jq grid.ndjson > out_hunting.json && echo "HUNT ok"
# 4) Deliverable 5
jq -s -f episodes.jq grid.ndjson > out_episodes.json && echo "EPI ok"

# 5) Deliverable 7 data: mist events + raw 1m difference_humidity, chunked 4 days
curl -sG $Q --data-urlencode 'db=highland' \
  --data-urlencode "q=SELECT value FROM mist_event WHERE time >= '2026-05-26T00:00:00Z' AND time < '2026-06-11T00:00:00Z'" > mist_events.json
: > dh1m_all.json
for r in "2026-05-26T00:00:00Z|2026-05-30T00:00:00Z" "2026-05-30T00:00:00Z|2026-06-03T00:00:00Z" \
         "2026-06-03T00:00:00Z|2026-06-07T00:00:00Z" "2026-06-07T00:00:00Z|2026-06-11T00:00:00Z"; do
  a="${r%%|*}"; b="${r##*|}"
  curl -sG $Q --data-urlencode 'db=highland' \
    --data-urlencode "q=SELECT value FROM difference_humidity WHERE time >= '$a' AND time < '$b'" >> dh1m_all.json
  echo >> dh1m_all.json
  sleep 1
done
echo "MIST pulls: events=$(wc -c < mist_events.json)B dh1m=$(wc -c < dh1m_all.json)B"
jq -n --slurpfile ev mist_events.json --slurpfile dh dh1m_all.json -f mist.jq > out_mist.json && echo "MIST ok"
echo ALL_DONE
