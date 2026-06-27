# Deliverable 5: saturation episodes (fan_speed >= 250) in valid epochs.
# Run = consecutive valid rows with fs>=250 and 300s spacing; episode if >= 6 rows (>=30 min coverage).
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
    mean_dh_last10: ([.[-2:][] | .dh | select(. != null)] | if length>0 then (add/length*100|round/100) else null end)
  })
}
