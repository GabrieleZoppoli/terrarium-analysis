.results as $R
| def V($i): ($R[$i].series[0].values // []);
  def MAP($i): (V($i) | map({key: (.[0]|tostring), value: .[1]}) | from_entries);
  def SEED($i): (V($i) | if length>0 then .[0][1] else null end);
  1779314400 as $T0
| 6048 as $N
| ([range(0;$N)] | map($T0 + (. * 300))) as $G
| ($G | map((. + 7200) % 86400)) as $SOD
| ($SOD | map((. / 3600) | floor)) as $H
| def FF($m; $seed): [foreach range(0;$N) as $i ($seed; ($m[(($T0 + ($i*300))|tostring)] // .); .)];
  def GV($i): MAP($i) as $m | [range(0;$N) | $m[(($T0 + (. * 300))|tostring)]];
  def mean: map(select(. != null)) | if length==0 then null else add/length end;
  def r1: if .==null then "NA" else (.*10|round/10) end;
  def r2: if .==null then "NA" else (.*100|round/100) end;
  def r4: if .==null then "NA" else (.*10000|round/10000) end;
  def pct($xs; $p): ($xs|map(select(.!=null))|sort) as $s | ($s|length) as $n
    | if $n==0 then null else (($n-1)*$p) as $k | ($k|floor) as $f | ($k|ceil) as $c
      | if $f==$c then $s[$f] else $s[$f]+($s[$c]-$s[$f])*($k-$f) end end;
  def stull($T;$RH): ($T*((0.151977*(($RH+8.313659)|sqrt))|atan))
    + (($T+$RH)|atan) - (($RH-1.676331)|atan)
    + (0.00391838*pow($RH;1.5)*((0.023101*$RH)|atan)) - 4.686035;
  def hm($s): ("0\(($s/3600)|floor)"[-2:]) + ":" + ("0\((($s%3600)/60)|floor)"[-2:]);
  FF(MAP(4)+MAP(5)+MAP(6);    SEED(0)) as $OUT
| FF(MAP(7)+MAP(8)+MAP(9);    SEED(1)) as $IMP
| FF(MAP(10)+MAP(11)+MAP(12); SEED(2)) as $CIR
| FF(MAP(13)+MAP(14)+MAP(15); SEED(3)) as $FRZ
| FF(MAP(17); SEED(16)) as $WBT
| FF(MAP(19); SEED(18)) as $FST
| GV(20) as $LT | GV(21) as $RT | GV(22) as $RHm | GV(23) as $LH
| ([V(24)[] | .[0]]) as $MIST
| (reduce $MIST[] as $e ({};
     reduce range((((($e-300-$T0)/300)|ceil) | if . < 0 then 0 else . end);
                  ((((($e+300-$T0)/300)|floor)+1) | if . > 6048 then 6048 else . end)) as $k
       (.; .[($k|tostring)]=1))) as $XM
| ($N-2016) as $L7 | ($N-4032) as $L14
| [
  "META seeds out=\(SEED(0)) imp=\(SEED(1)) cir=\(SEED(2)) frz=\(SEED(3)) wbt=\(SEED(16)) fst=\(SEED(18)) mist_n=\($MIST|length) lt_nonnull=\([$LT[]|select(.!=null)]|length) rt_nonnull=\([$RT[]|select(.!=null)]|length) lh_nonnull=\([$LH[]|select(.!=null)]|length)",
  "T1 hour,outlet,impeller,circulation,freezer",
  ( range(0;24) as $h
    | [range(0;$N) | select($H[.]==$h)] as $ix
    | "T1 \($h),\([$ix[]|$OUT[.]]|mean|r1),\([$ix[]|$IMP[.]]|mean|r1),\([$ix[]|$CIR[.]]|mean|r1),\([$ix[]|$FRZ[.]]|mean|r1)" ),
  ( [range(0;$N) | select($H[.]>=4 and $H[.]<20)] as $dix
    | [$dix[]|$OUT[.]|select(.!=null)] as $ov
    | [$dix[]|$IMP[.]] as $iv
    | ($ov|length) as $n
    | [$dix[] | select($OUT[.]==110)] as $j110
    | [ "T2 n=\($n)",
        "T2 frac_outlet_eq110=\(([$ov[]|select(.==110)]|length)/$n|r4)",
        "T2 frac_outlet_gt110=\(([$ov[]|select(.>110)]|length)/$n|r4)",
        "T2 frac_outlet_eq0=\(([$ov[]|select(.==0)]|length)/$n|r4)",
        "T2 imp_p25=\(pct($iv;0.25)|r1) imp_med=\(pct($iv;0.5)|r1) imp_p75=\(pct($iv;0.75)|r1)",
        "T2 imp_med_at_outlet110=\(pct([$j110[]|$IMP[.]];0.5)|r1) n110=\($j110|length)" ][] ),
  ( [range(0;$N) | select($WBT[.]==1)] as $wix
    | "T3a wbt_active_n=\($wix|length) violations=\([$wix[] | select((($OUT[.]//0)>0) or (($IMP[.]//0)>0))]|length)" ),
  ( [range(0;$N) | select(($XM[(.|tostring)]==null) and $CIR[.]!=null and $FRZ[.]!=null and $FST[.]!=null)] as $cix
    | "T3b checked=\($cix|length) offspec=\([$cix[] | select(if $FST[.]==1 then ($CIR[.]!=255 or $FRZ[.]!=255) else ($CIR[.]!=140 or $FRZ[.]!=140) end)]|length) excluded_mist=\([range(0;$N) | select($XM[(.|tostring)]!=null)]|length)" ),
  ( [range(0;$N) | select($H[.]<4)] as $nix
    | "T3c night_means outlet=\([$nix[]|$OUT[.]]|mean|r1) impeller=\([$nix[]|$IMP[.]]|mean|r1) circulation=\([$nix[]|$CIR[.]]|mean|r1) freezer=\([$nix[]|$FRZ[.]]|mean|r1)" ),
  ( [range(0;$N) | . as $i | if $LT[$i]!=null and $RT[$i]!=null and $RHm[$i]!=null
       then ($LT[$i] - stull($RT[$i];$RHm[$i])) else null end] as $DLT
    | "T4 hour,full,first7,last7",
      ( ([range(18;24)] + [range(0;9)])[] as $h
        | "T4 \($h),\([range(0;$N) | select($H[.]==$h) | $DLT[.]]|mean|r2),\([range(0;2016) | select($H[.]==$h) | $DLT[.]]|mean|r2),\([range($L7;$N) | select($H[.]==$h) | $DLT[.]]|mean|r2)" ) ),
  "T5 bin,humi,temp,outlet,impeller",
  ( range(0;18) as $b
    | [range($L14;$N) | select($SOD[.] >= (12600+($b*900)) and $SOD[.] < (12600+(($b+1)*900)))] as $ix
    | "T5 \(hm(12600+($b*900))),\([$ix[]|$LH[.]]|mean|r1),\([$ix[]|$LT[.]]|mean|r2),\([$ix[]|$OUT[.]]|mean|r1),\([$ix[]|$IMP[.]]|mean|r1)" ),
  "T6 bin,humi,temp",
  ( range(0;8) as $b
    | [range($L14;$N) | select($SOD[.] >= ($b*1800) and $SOD[.] < (($b+1)*1800))] as $ix
    | ([$ix[]|$LH[.]]|mean) as $rh
    | "T6 \(hm($b*1800)),\($rh|r1),\([$ix[]|$LT[.]]|mean|r2),\(if $rh!=null and $rh>=99 then "FLAG_RH>=99" else "" end)" )
  ] | .[]
