#!/bin/bash
# Run 7 (2026-11-28): 10-yr record (WY2012-2021) for a basin already set up by setup_arid_basin.sh,
# as run 4 did for Susie Ck: basin copy, NWM target + land ET, budget check, Noah series
# (make_noah_series.py), and the Rust bundle runs/bundles/stage2_<gage>_10yr (WY2018-19 window;
# rewindow_bundle.py makes the others).
#   bash scripts/setup_arid_basin_10yr.sh <gage>
set -euo pipefail
G=$1
W="$(cd "$(dirname "$0")/.." && pwd)"
RW="$W/../cfe-rust"
cd "$W"
PY="uv run --no-project --with pandas,numpy,xarray,netcdf4"
L=runs/setup_${G}_10yr; mkdir -p $L
B=basins/gage-${G}_10yr
N=data/nwm/gage-${G}_10yr
[ -d $B ] || rsync -a --exclude raw_gridded_data.nc ~/ngiab_preprocess_output/gage-${G}_10yr/ $B/
[ -f $N/target_check.csv ] || uv run --no-project --with "xarray,zarr>=3,s3fs,dask,netcdf4,pandas" python -I scripts/fetch_nwm.py $B 2011-10-01 2021-10-01 $N > $L/fetch_nwm.log 2>&1
ls $N/nwm_ldasout_*.nc >/dev/null 2>&1 || uv run --no-project --with "geopandas,pyogrio,xarray,zarr>=3,s3fs,dask,netcdf4" python -I scripts/fetch_nwm_land.py $B 2011-10-01 2021-10-01 $N > $L/fetch_land.log 2>&1
$PY python -I scripts/check_budget.py $B $N > $L/budget.log 2>&1
[ -d runs/noah_series/gage-${G}_10yr/run ] || $PY python -I scripts/make_noah_series.py $B runs/noah_series/gage-${G}_10yr > $L/noah.log 2>&1
sed -e "s|basins/gage-${G}_5yr|basins/gage-${G}_10yr|" -e "s|data/nwm/gage-${G}\"|data/nwm/gage-${G}_10yr\"|" -e "1s/.*/# Run 7: ref config for gage $G on the 10-yr record (WY2018-19 window)./" config/run7/ref_s1_$G.toml > config/run7/ref10_s1_$G.toml
mkdir -p runs/stage2_${G}_10yr && cp config/run7/ref10_s1_$G.toml runs/stage2_${G}_10yr/config.toml
(cd "$RW" && $PY python -I rust/validation/make_bundle.py runs/stage2_${G}_10yr/config.toml runs/noah_series/gage-${G}_10yr/run runs/bundles/stage2_${G}_10yr > "$W/$L/bundle.log" 2>&1)
echo "$G 10yr ready: runs/bundles/stage2_${G}_10yr"
