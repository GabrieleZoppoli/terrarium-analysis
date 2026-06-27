# Deliverable 4: hunting sign-flips, last 14 local days, valid epochs.
# Rule: within each local day, take valid-epoch 5-min fan_speed rows in time order.
# Delta d[i] = fs[i]-fs[i-1], only defined when gap <= 600s.
# Flip = pair of successive defined deltas (d1: t0->t1, d2: t1->t2) with
# |d1|>=20, |d2|>=20, opposite signs, and t2-t0 <= 900s.
def aabs: if . < 0 then -. else . end;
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
