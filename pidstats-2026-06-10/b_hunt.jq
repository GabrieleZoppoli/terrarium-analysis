# Single-pass: join then deliverable 4 (hunting flips), last 14 local days, valid epochs.
# Delta d[i] = fs[i]-fs[i-1] defined when row gap <= 600s.
# Flip = successive deltas over three consecutive rows, |d1|>=20, |d2|>=20,
# opposite signs, total span t0->t2 <= 900s. Counted per local day.
def tomap: (.[0].results[0].series[0].values // []) | map({key: .[0], value: .[1]}) | from_entries;
def aabs: if . < 0 then -. else . end;
($dh | tomap) as $DH |
($fs | tomap) as $FS |
($pm | tomap) as $PM |
($wbt | tomap) as $WBT |
[($FS | keys_unsorted | sort)[] | . as $ts |
  ($ts | fromdateiso8601) as $ep | ($ep + 7200) as $lep |
  { ep: $ep,
    lh: (($lep % 86400) / 3600 | floor),
    ld: ($lep | gmtime | strftime("%Y-%m-%d")),
    fs: $FS[$ts], pm: ($PM[$ts] // null), wbt: ($WBT[$ts] // null) }
] |
[.[] | select(.lh >= 5 and .lh < 20 and .wbt == 0 and .pm == 0 and .fs != null)] |
map(select(.ld >= "2026-05-28")) |
group_by(.ld) | map(
  . as $rows |
  ([range(1; $rows | length) |
    {i: ., gap: ($rows[.].ep - $rows[.-1].ep), d: ($rows[.].fs - $rows[.-1].fs)} |
    select(.gap <= 600)]) as $deltas |
  {
    day: $rows[0].ld,
    n_rows: ($rows | length),
    flips: ([range(1; $deltas | length) |
      $deltas[.] as $b | $deltas[. - 1] as $a |
      select($b.i == $a.i + 1
        and ($rows[$b.i].ep - $rows[$a.i - 1].ep) <= 900
        and ($a.d | aabs) >= 20 and ($b.d | aabs) >= 20
        and ($a.d * $b.d) < 0)] | length)
  })
