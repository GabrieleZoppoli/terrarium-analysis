# Build joined 5-min grid. Inputs via --slurpfile: dh, fs, pm, wbt, lt
def tomap: (.[0].results[0].series[0].values // []) | map({key: .[0], value: .[1]}) | from_entries;
($dh | tomap) as $DH |
($fs | tomap) as $FS |
($pm | tomap) as $PM |
($wbt | tomap) as $WBT |
(($lt[0].results[0].series[0].values // []) | map({key: .[0], value: {m: .[1], x: .[2]}}) | from_entries) as $LT |
($DH | keys_unsorted | sort) as $times |
$times[] |
. as $ts |
($ts | fromdateiso8601) as $ep |
(($ep + 7200) ) as $lep |
{
  t: $ts,
  ep: $ep,
  lh: (($lep % 86400) / 3600 | floor),
  ld: ($lep | gmtime | strftime("%Y-%m-%d")),
  dh: $DH[$ts],
  fs: ($FS[$ts] // null),
  pm: ($PM[$ts] // null),
  wbt: ($WBT[$ts] // null),
  ltm: ($LT[$ts].m // null),
  ltx: ($LT[$ts].x // null)
}
