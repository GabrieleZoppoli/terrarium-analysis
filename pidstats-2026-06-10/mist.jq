# Deliverable 7. Inputs: $ev (slurped mist event query jsons), $dh (slurped raw 1m diff_humidity query jsons)
# pre = sample nearest T-300s within [T-450, T-150]; post_min = min of samples in (T, T+900].
# Flip: pre > 1 and post_min < -1.5.
def vals: [.[] | .results[0].series[0].values // [] | .[]];
($dh | vals | map([(.[0] | fromdateiso8601), .[1]]) | sort_by(.[0])) as $D |
($ev | vals | map(.[0] | fromdateiso8601) | sort) as $T |
[$T[] | . as $t |
  ([$D[] | select(.[0] >= $t - 450 and .[0] <= $t - 150)] |
    if length > 0 then (min_by(if (.[0] - ($t - 300)) < 0 then ($t - 300) - .[0] else .[0] - ($t - 300) end) | .[1]) else null end) as $pre |
  ([$D[] | select(.[0] > $t and .[0] <= $t + 900) | .[1]] |
    if length > 0 then min else null end) as $pmin |
  {t: ($t + 7200 | gmtime | strftime("%m-%d %H:%M")), pre: $pre, post_min: $pmin}
] |
map(select(.pre != null and .post_min != null)) as $E |
def med: sort | if length == 0 then null else
  (if length % 2 == 1 then .[length/2|floor] else (.[length/2-1] + .[length/2]) / 2 end) end;
def r2: if . == null then null else (. * 100 | round) / 100 end;
{
  events_total: ($T | length),
  events_evaluable: ($E | length),
  flips: ([$E[] | select(.pre > 1 and .post_min < -1.5)] | length),
  pre_gt1: ([$E[] | select(.pre > 1)] | length),
  median_pre: ([$E[].pre] | med | r2),
  median_post_min_all: ([$E[].post_min] | med | r2),
  median_post_min_flips: ([$E[] | select(.pre > 1 and .post_min < -1.5) | .post_min] | med | r2),
  median_drop: ([$E[] | (.post_min - .pre)] | med | r2)
}
