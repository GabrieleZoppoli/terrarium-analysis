# Single-pass: join then deliverable 5 (saturation episodes fs>=250, >=6 consecutive
# 5-min rows at exact 300s spacing, valid epochs). dh joined for last-10-min error.
def tomap: (.[0].results[0].series[0].values // []) | map({key: .[0], value: .[1]}) | from_entries;
($dh | tomap) as $DH |
($fs | tomap) as $FS |
($pm | tomap) as $PM |
($wbt | tomap) as $WBT |
[($FS | keys_unsorted | sort)[] | . as $ts |
  ($ts | fromdateiso8601) as $ep | ($ep + 7200) as $lep |
  { ep: $ep,
    lh: (($lep % 86400) / 3600 | floor),
    fs: $FS[$ts], dh: ($DH[$ts] // null), pm: ($PM[$ts] // null), wbt: ($WBT[$ts] // null) }
] |
[.[] | select(.lh >= 5 and .lh < 20 and .wbt == 0 and .pm == 0 and .fs != null and .fs >= 250)] |
sort_by(.ep) |
reduce .[] as $r ([];
  if length > 0 and ($r.ep - (.[-1][-1].ep)) == 300
  then .[:-1] + [.[-1] + [$r]]
  else . + [[$r]] end) |
map(select(length >= 6)) |
{
  count: length,
  total_hours: ((map(length) | add // 0) * 5 / 60 * 100 | round / 100),
  start_hour_hist: (group_by(.[0].lh) | map({hour: .[0].lh, episodes: length})),
  episodes: map({
    start_local: (.[0].ep + 7200 | gmtime | strftime("%m-%d %H:%M")),
    mins: (length * 5),
    mean_dh_last10: ([.[-2:][] | .dh | select(. != null)] | if length > 0 then (add / length * 100 | round / 100) else null end)
  })
}
