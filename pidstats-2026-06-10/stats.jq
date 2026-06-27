# Deliverables 1, 2, 3, 6. Input: slurped grid.ndjson array
def pct($q): sort | if length == 0 then null else
  (($q * (length - 1)) as $i | ($i | floor) as $lo | ($i | ceil) as $hi |
   if $lo == $hi then .[$lo] else .[$lo] * ($hi - $i) + .[$hi] * ($i - $lo) end) end;
def r2: if . == null then null else (. * 100 | round) / 100 end;
def aabs: if . < 0 then -. else . end;

[.[] | select(.lh >= 5 and .lh < 20)] as $day |
[$day[] | select(.wbt == 0 and .pm == 0 and .dh != null and .fs != null)] as $v |
($v | length) as $n |
[$v[].dh] as $dh |
[$v[].fs] as $fs |
{
  d1: {
    n_valid: $n,
    p5: ($dh | pct(0.05) | r2), p25: ($dh | pct(0.25) | r2),
    median: ($dh | pct(0.5) | r2), p75: ($dh | pct(0.75) | r2), p95: ($dh | pct(0.95) | r2),
    mean_abs_err: (($dh | map(aabs) | add / length) | r2),
    pct_within_1p5: ((($dh | map(select(aabs <= 1.5)) | length) / $n * 10000 | round) / 100),
    pct_below_m4: ((($dh | map(select(. < -4)) | length) / $n * 10000 | round) / 100),
    pct_above_p1: ((($dh | map(select(. > 1)) | length) / $n * 10000 | round) / 100)
  },
  d2: ($v | group_by(.lh) | map({
    hour: .[0].lh, n: length,
    p25: ([.[].dh] | pct(0.25) | r2),
    median: ([.[].dh] | pct(0.5) | r2),
    p75: ([.[].dh] | pct(0.75) | r2)
  })),
  d3: {
    p25: ($fs | pct(0.25) | r2), median: ($fs | pct(0.5) | r2), p75: ($fs | pct(0.75) | r2),
    pct_ge_250: ((($fs | map(select(. >= 250)) | length) / $n * 10000 | round) / 100),
    pct_le_55: ((($fs | map(select(. <= 55)) | length) / $n * 10000 | round) / 100),
    pct_gt_110: ((($fs | map(select(. > 110)) | length) / $n * 10000 | round) / 100)
  },
  d6: ([$day[] | select(.pm != null)] as $dd |
    {
      n_day_rows: ($dd | length),
      pct_tpid: ((([$dd[] | select(.pm == 1)] | length) / ($dd | length) * 10000 | round) / 100),
      tpid_days: (([$dd[] | select(.pm == 1) | .ld] | unique) as $days |
        [$dd[] | select(.ld as $d | $days | index($d))] | group_by(.ld) |
        map({day: .[0].ld, max_local_temp: ([.[].ltx | select(. != null)] | max | r2)}))
    })
}
