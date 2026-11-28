#!/bin/bash
# Run 7 (2026-11-28): bring a new basin to the same state as Susie Ck for Rust-kernel runs.
#   bash scripts/setup_arid_basin.sh <gage>
# Needs ~/ngiab_preprocess_output/gage-<gage>_5yr (data/basin_search/prep_arid2.sh).
# Steps: copy basin, NWM CHRTOUT target, NWM LDASOUT ET, budget check, USGS hourly + daily,
# results/basins/<gage>.json (outlet), run 3-style ref configs (3 seeds), baseline Noah pass
# (golden f64 output) and the stage-2 Rust bundle runs/bundles/stage2_<gage>.
set -euo pipefail
G=$1
W="$(cd "$(dirname "$0")/.." && pwd)"
RW="$W/../cfe-rust"
cd "$W"
PY="uv run --no-project --with pandas,numpy,xarray,netcdf4"
L=runs/setup_$G; mkdir -p $L
B=basins/gage-${G}_5yr
N=data/nwm/gage-$G
[ -d $B ] || rsync -a --exclude raw_gridded_data.nc ~/ngiab_preprocess_output/gage-${G}_5yr/ $B/
[ -f $N/target_check.csv ] || uv run --no-project --with "xarray,zarr>=3,s3fs,dask,netcdf4,pandas" python -I scripts/fetch_nwm.py $B 2016-10-01 2021-10-01 $N > $L/fetch_nwm.log 2>&1
ls $N/nwm_ldasout_*.nc >/dev/null 2>&1 || uv run --no-project --with "geopandas,pyogrio,xarray,zarr>=3,s3fs,dask,netcdf4" python -I scripts/fetch_nwm_land.py $B 2016-10-01 2021-10-01 $N > $L/fetch_land.log 2>&1
$PY python -I scripts/check_budget.py $B $N > $L/budget.log 2>&1
uv run --no-project --with "dataretrieval,pandas" python -I - "$G" > $L/usgs.log 2>&1 <<'EOF'
import sys, dataretrieval.nwis as nwis
g = sys.argv[1]
df, _ = nwis.get_dv(sites=g, parameterCd="00060", start="1990-10-01", end="2021-09-30")
s = df["00060_Mean"] * 0.0283168; s.index = s.index.tz_localize(None)
s.rename("q_cms").to_csv(f"data/usgs/usgs_{g}_daily_cms_1990_2021.csv")
iv, _ = nwis.get_iv(sites=g, parameterCd="00060", start="2016-09-30", end="2021-10-02")
q = iv["00060"].resample("h").mean() * 0.0283168; q.index = q.index.tz_localize(None)
q.rename("q_cms").to_csv(f"data/usgs/usgs_{g}_hourly_cms.csv")
print("daily", len(s), "hourly", q.notna().sum())
EOF
$PY python -I - "$G" <<'EOF'
import json, sqlite3, sys, glob
g = sys.argv[1]
gp = glob.glob(f"basins/gage-{g}_5yr/config/*_subset.gpkg")[0]
c = sqlite3.connect(gp)
out = c.execute("select id from 'flowpath-attributes' where gage like ?", (f"%{g}%",)).fetchall()[0][0]
n = c.execute("select count(*) from divides").fetchone()[0]
a = round(c.execute("select sum(areasqkm) from divides").fetchone()[0], 1)
lk = c.execute("select count(*) from lakes").fetchone()[0]
p = f"results/basins/{g}.json"
try:
    d = json.load(open(p))
except FileNotFoundError:
    d = {"gage": g}
d.update(catchments=n, area_km2=a, outlet=out, lakes=lk, note="run 7 setup (setup_arid_basin.sh)")
json.dump(d, open(p, "w"), indent=1)
print(g, n, "catchments", a, "km2, outlet", out, "lakes", lk)
EOF
for s in 1 2 3; do
  sed -e "s/10321590/$G/g" -e "1,4d" config/run3/ref_s${s}_10321590.toml | sed "1i # Run 7 (2026-11-28): run 3 ref config for gage $G (from config/run3/ref_s${s}_10321590.toml)." > config/run7/ref_s${s}_$G.toml
done
mkdir -p runs/stage2_$G && cp config/run7/ref_s1_$G.toml runs/stage2_$G/config.toml
[ -d runs/golden_cfe_arid2/gage-$G ] || (cd "$RW" && $PY python -I rust/validation/make_golden.py --out runs/golden_cfe_arid2 --basins $G --sets baseline > "$W/$L/golden.log" 2>&1)
(cd "$RW" && $PY python -I rust/validation/make_bundle.py runs/stage2_$G/config.toml runs/golden_cfe_arid2/gage-$G/baseline/run runs/bundles/stage2_$G > "$W/$L/bundle.log" 2>&1)
echo "$G ready: bundle runs/bundles/stage2_$G"
