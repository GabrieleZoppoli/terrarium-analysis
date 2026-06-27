# Single-pass: join 5-min series then compute deliverables 1,2,3,6.
# Invoke: jq -n --slurpfile dh dh5m.json --slurpfile fs fs5m.json --slurpfile pm pm5m.json --slurpfile wbt wbt5m.json --slurpfile lt lt5m.json -f a_stats.jq
def tomap: (.[0].results[0].series[0].values // []) | map({key: .[0], value: .[1]}) | from_entries;
def pct($q): sort | if length == 0 then null else
  (($q * (length - 1)) as $i | ($i | floor) as $lo | ($i | ceil) as $hi |
   if $lo == $hi then .[$lo] else .[$lo] * ($hi - $i) + .[$hi] * ($i - $lo) end) end;
def r2: if . == null then null else (. * 100 | round) / 100 end;
def aabs: if . < 0 then -. else . end;

($dh | tomap) as $DH |
($fs | tomap) as $FS |
($pm | tomap) as $PM |
($wbt | tomap) as $WBT |
(($lt[0].results[0].series[0].values // []) | map({key: .[0], value: {m: .[1], x: .[2]}}) | from_entries) as $LT |
[($DH | keys_unsorted | sort)[] | . as $ts |
  ($ts | fromdateiso8601) as $ep | ($ep + 7200) as $lep |
  { t: $ts, ep: $ep,
    lh: (($lep % 86400) / 3600 | floor),
    ld: ($lep | gmtime | strftime("%Y-%m-%d")),
    dh: $DH[$ts], fs: ($FS[$ts] // null), pm: ($PM[$ts] // null),
    wbt: ($WBT[$ts] // null), ltx: ($LT[$ts].x // null) }
] as $G |
[$G[] | select(.lh >= 5 and .lh < 20)] as $day |
[$day[] | select(.wbt == 0 and .pm == 0 and .dh != null and .fs != null)] as $v |
($v | length) as $n |
[$v[].dh] as $dhv |
[$v[].fs] as $fsv |
{
  d1: {
    n_valid: $n,
    p5: ($dhv | pct(0.05) | r2), p25: ($dhv | pct(0.25) | r2),
    median: ($dhv | pct(0.5) | r2), p75: ($dhv | pct(0.75) | r2), p95: ($dhv | pct(0.95) | r2),
    mean_abs_err: (($dhv | map(aabs) | add / length) | r2),
    pct_within_1p5: ((($dhv | map(select(aabs <= 1.5)) | length) / $n * 10000 | round) / 100),
    pct_below_m4: ((($dhv | map(select(. < -4)) | length) / $n * 10000 | round) / 100),
    pct_above_p1: ((($dhv | map(select(. > 1)) | length) / $n * 10000 | round) / 100)
  },
  d2: ($v | group_by(.lh) | map({
    hour: .[0].lh, n: length,
    p25: ([.[].dh] | pct(0.25) | r2),
    median: ([.[].dh] | pct(0.5) | r2),
    p75: ([.[].dh] | pct(0.75) | r2)
  })),
  d3: {
    p25: ($fsv | pct(0.25) | r2), median: ($fsv | pct(0.5) | r2), p75: ($fsv | pct(0.75) | r2),
    pct_ge_250: ((($fsv | map(select(. >= 250)) | length) / $n * 10000 | round) / 100),
    pct_le_55: ((($fsv | map(select(. <= 55)) | length) / $n * 10000 | round) / 100),
    pct_gt_110: ((($fsv | map(select(. > 110)) | length) / $n * 10000 | round) / 100)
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
