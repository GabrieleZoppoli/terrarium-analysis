# Dawn-mist per-day table assembly
# Usage: jq -rs -f assemble.jq <dir>/*.txt
# Glob order (alphabetical): .[0]=cabRH .[1]=cabT .[2]=freezer .[3]=lights .[4]=mist .[5]=roomRH .[6]=roomT
# All times epoch seconds (UTC). Local = UTC+2.
# Day midnight UTC for 2026-05-16 = 1778889600.

def es(t): 6.112 * ((17.67 * t / (t + 243.5)) | exp);

def vals(x): (x.results[0].series[0].values // []);

def r2: if . == null then null else (((. * 100) | round) / 100) end;

# map of date -> mean for the 07:00-07:30Z bucket (09:00-09:30 local)
def bmap(x):
  vals(x)
  | map(select((.[0] % 86400 == 25200) and (.[1] != null))
        | {key: (.[0] | todate | .[0:10]), value: .[1]})
  | from_entries;

(bmap(.[6])) as $RT
| (bmap(.[5])) as $RH
| (bmap(.[1])) as $CT
| (bmap(.[0])) as $CH
| (vals(.[4]) | map(.[0])) as $MT
| (vals(.[2])) as $FZ
| (vals(.[3])) as $LT
| (
    (["date","data_ok","dawn_mist_fired","predawn_mists","room_T","room_RH","cab_T","cab_RH","floor_RH","gap_to_floor","freezer_min","lights_min"] | @csv),
    ( range(0; 26) as $i
      | (1778889600 + $i * 86400) as $mid
      | ($mid | todate | .[0:10]) as $d
      | $RT[$d] as $room_T
      | $RH[$d] as $room_RH
      | $CT[$d] as $cab_T
      | $CH[$d] as $cab_RH
      | (if ($room_T != null and $room_RH != null) then 1 else 0 end) as $ok
      # dawn window: local 05:29:30-05:32:00 = UTC 03:29:30-03:32:00 = mid+12570 .. mid+12720
      | (if ([ $MT[] | select(. >= $mid + 12570 and . < $mid + 12720) ] | length) > 0 then 1 else 0 end) as $dawn
      # predawn: local 04:00-05:30 = UTC 02:00-03:30 = mid+7200 .. mid+12600
      | ([ $MT[] | select(. >= $mid + 7200 and . < $mid + 12600) ] | length) as $pre
      # freezer: local 22:00 prev day - 05:30 = UTC 20:00 prev day (mid-14400) .. 03:30 (mid+12600)
      | ([ $FZ[] | select(.[0] >= $mid - 14400 and .[0] < $mid + 12600 and .[1] == 1) ] | length) as $fzm
      # lights: local 00:00-09:30 = UTC 22:00 prev day (mid-7200) .. 07:30 (mid+27000)
      | ([ $LT[] | select(.[0] >= $mid - 7200 and .[0] < $mid + 27000 and .[1] == 1) ] | length) as $ltm
      | (if ($room_T != null and $room_RH != null and $cab_T != null)
         then (es($room_T) * $room_RH / es($cab_T)) else null end) as $floor
      | (if ($floor != null and $cab_RH != null) then ($cab_RH - $floor) else null end) as $gap
      | [$d, $ok, $dawn, $pre, ($room_T|r2), ($room_RH|r2), ($cab_T|r2), ($cab_RH|r2), ($floor|r2), ($gap|r2), $fzm, $ltm]
      | @csv
    )
  )
