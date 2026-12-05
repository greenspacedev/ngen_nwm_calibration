#!/usr/bin/env bash
# X3.17 kernel checks: (1) without the new keys the modified `cluster` is byte-identical to the base
# binary; (2) an all-ones hour mask (min hours 0) changes nothing; (3) seed 1 vs the Mac's t2m4 run.
#   regress.sh <old binary> <new binary> <work dir from pingpong.py prep> <t2m4 runs dir> <out dir> <gage>...
set -u
OLD=$1; NEW=$2; WORK=$3; T2=$4; OUT=$5; shift 5
mkdir -p "$OUT"
for g in "$@"; do
  d="$WORK/$g"
  args=(--bundle "$d/bundle" --inputs "$d/inputs" --lambdas "$d/inputs/lambda_none.csv"
        --member-lambdas "$d/inputs/member_m.csv" --seed 1 --threads 12 --repo "$d")
  "$OLD" cluster "$d/config_M4r_p1.toml" "${args[@]}" --out "$OUT/$g-old" > /dev/null
  "$NEW" cluster "$d/config_M4r_p1.toml" "${args[@]}" --out "$OUT/$g-new" > /dev/null
  # all-ones mask: same header as the real mask, every flag 1, min hours 0
  m="$OUT/$g-ones-mask"; mkdir -p "$m"
  python3 - "$d/form.json" "$m" <<'EOF'
import json, sys, pathlib
info = json.load(open(sys.argv[1])); out = pathlib.Path(sys.argv[2])
src = pathlib.Path(sys.argv[1]).parent
cfg = (src / "config_PP_p1.toml").read_text()
mdir = pathlib.Path([l for l in cfg.splitlines() if l.startswith("hour_mask")][0].split("=", 1)[1].strip().strip('"'))
h = json.loads((mdir / "baseflow_mask.json").read_text())
(out / "baseflow_mask.json").write_text(json.dumps(h))
(out / "baseflow_mask.u8").write_bytes(bytes([1]) * (len(h["catchments"]) * h["n_steps"]))
(out / "config.toml").write_text((src / "config_M4r_p1.toml").read_text().replace(
    "[params.CFE]", f'hour_mask = "{out}"\nmask_select = "baseflow"\nmask_min_hours = 0\n\n[params.CFE]'))
EOF
  # (the mask keys go at the end of [run], before [params.CFE])
  "$NEW" cluster "$m/config.toml" "${args[@]}" --out "$OUT/$g-ones" > /dev/null
  for f in best_params.csv members.csv cluster_objective.csv scores_cal.csv groups_cal.csv; do
    cmp -s "$OUT/$g-old/$f" "$OUT/$g-new/$f" && a=identical || a=DIFFERENT
    cmp -s "$OUT/$g-old/$f" "$OUT/$g-ones/$f" && b=identical || b=DIFFERENT
    echo "$g $f: new-vs-old $a; all-ones-mask-vs-old $b"
  done
  cmp -s "$OUT/$g-new/best_params.csv" "$T2/t2m4-$g/calibrate/seed1/best_params.csv" && c=identical || c=different
  echo "$g best_params vs the Mac's t2m4 seed1: $c"
done
