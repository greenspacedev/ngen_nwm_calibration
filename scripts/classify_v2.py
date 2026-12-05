"""Basin classification, test version 2: evidence-based axes, NWM checked against climate, confidence.

Why a new version (the methodology's calibration strategy §2, 2026-12-01): ngencal's classifier (ngencal/steps/classify.py)
labels from NWM's own outputs with untuned thresholds, so an NWM artifact becomes a class (VPU 06: 695 Tennessee
mainstem/reservoir catchments called "arid"), absolute SWE thresholds mislabel wet snowy basins, there is no
confidence, and flat/ag is never detected.

Design: separate what the climate is (independent data) from what NWM does (the calibration target), and gate
the second by the first.

  Axis 1, climate (PRISM 1991-2020 4 km monthly normals; Daly et al. 2008; not NWM, not AORC):
    aridity zone   AI = P / PET, UNEP (1992) zones: hyper-arid < 0.05 <= arid < 0.20 <= semi-arid < 0.50
                   <= dry sub-humid < 0.65 <= humid. PET: Hargreaves & Samani (1985), FAO-56 eq. 52 with Ra
                   from latitude (FAO-56 eq. 21), monthly (temperature-only method; PRISM has no radiation).
    Im, Im_r, fs   Knoben, Woods & Freer (2018, WRR 54) indices on a typical year: monthly moisture index
                   MI (Willmott & Feddema 1992), its mean Im and range Im_r, and the snow fraction fs =
                   P in months with mean T <= 0 C / annual P.
    snow regime    rain / mixed / snow, breakpoints of CAMELS half-flow date vs snow fraction (671 basins,
                   Addor et al. 2017): where streamflow timing starts to depend on snow, and where it
                   saturates (`evidence`, a plateau-ramp-plateau fit with bootstrap intervals). fs for the
                   rules is the CAMELS definition (P on days with mean T <= 0 C) on PRISM daily normals
                   (--prism-daily), so the breakpoints transfer directly; without daily grids, Knoben's monthly
                   fs is used with the breakpoints mapped by regression on the sweep basins (`crosswalk`).
    seasonality    Koeppen precipitation rules (Kottek et al. 2006): dry summer "s" if the driest summer
                   month has < 40 mm and < 1/3 of the wettest winter month; dry winter "w" if the driest winter
                   month has < 1/10 of the wettest summer month; else "f". As in Koeppen, only outside the
                   semi-arid / arid zones (the arid class takes precedence).
  Axis 2, landscape (hydrofabric v2.2 divide attributes = NWM's own land surface inputs):
    cropland       mode land cover in USGS 24-class codes 2-6 (dryland/irrigated/mixed crop, crop mosaics)
    flat           mean slope in the lowest CONUS quartile of hydrofabric catchments [P: no standard cut]
    wetland/water  mode land cover 16-18
    urban          impervious >= 10% (impervious cover model, Schueler 1994; Arnold & Gibbons 1996)
    lake           an NWM lake/reservoir (hydrofabric lakes table) inside the catchment
  Axis 3, the NWM target (what we calibrate to):
    runoff ratio   NWM runoff / precipitation (target_check). Low-yield below the ratio that best splits held-out
                   calibration skill on the sweep (`skill`: changepoint on KGE ranks, basin-block bootstrap;
                   0.21, 90% CI 0.20-0.22 on 2026-12-01). Named "low-yield", not "arid": the climate zone says
                   whether it is arid; what makes calibration hard is NWM's low runoff yield.
    bucket share   NWM qBucket / (qBucket + qSfcLatRunoff): how much of NWM's inflow comes from its
                   conceptual groundwater bucket (the arid-like failure mode, results/arid_mechanism)
    plausibility   NWM runoff ratio vs what the climate allows: Fu's (1981) Budyko curve with w = 2.6
                   (Zhang et al. 2004), and the 2.5-97.5% band of log(observed / Fu) over the 671 CAMELS
                   basins. Outside the band the target is "unreliable" there and the catchment is NOT given a
                   response class from it. ngencal's budget check is reported (budget_fail_share), not a gate.

Calibration group (what the pipeline and the brief use): target-unreliable first; then low-yield (arid)
with a snowmelt / rain-fed subtype from the climate snow regime; else the snow regime. Modifiers (dry summer,
dry winter, cropland/flat, lake, wetland, urban) are appended. Basin labels: area-weighted indices, plus the share
of the basin's area whose catchments get the same group (agreement) and the distance of each index from its
nearest boundary (margin); low agreement or margin = "uncertain".

usage (repo root):
  uv run --no-project --with geopandas,exactextract,rasterio,xarray,netcdf4,pandas,scipy python scripts/classify_v2.py \
      evidence --camels data/basin_search --out <dir>
  ... features --cats <csv with divide_id[,gage]> | --vpu 06  --prism data/prism_normals_4km/tif --hf <gpkg>
      [--targets <dir of target_check.csv per gage>] [--nwm data/nwm_sweep] --out <features.parquet>
  ... classify --features <parquet> --evidence <dir> --out <dir>
"""

import argparse
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

UNEP = [(0.05, "hyper-arid"), (0.20, "arid"), (0.50, "semi-arid"), (0.65, "dry sub-humid"), (np.inf, "humid")]
CROP, WATERWET = {2, 3, 4, 5, 6}, {16, 17, 18}
FU_W = 2.6
LOW_YIELD_RR = 0.10  # fallback only; `skill` derives the threshold from calibration results (0.21 on the sweep)
MONTH_DAYS = np.array([31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
MID_DOY = np.array([15, 46, 74, 105, 135, 166, 196, 227, 258, 288, 319, 349])  # FAO-56 Table 2.6 mid-month


# ---------------------------------------------------------------- climate indices
def ra_mm_day(lat_deg, doy):
    """Extraterrestrial radiation (FAO-56 eq. 21-25), as mm/day of evaporation (x 0.408)."""
    phi = np.radians(lat_deg)[:, None]
    j = doy[None, :]
    dr = 1 + 0.033 * np.cos(2 * np.pi * j / 365)
    dec = 0.409 * np.sin(2 * np.pi * j / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(dec), -1, 1))
    ra = 24 * 60 / np.pi * 0.0820 * dr * (ws * np.sin(phi) * np.sin(dec) + np.cos(phi) * np.cos(dec) * np.sin(ws))
    return 0.408 * ra


def climate_indices(ppt, tmin, tmax, lat):
    """ppt mm/month, tmin/tmax C (n x 12 arrays), lat deg -> DataFrame of indices."""
    tmean = (tmin + tmax) / 2
    pet = 0.0023 * ra_mm_day(lat, MID_DOY) * (tmean + 17.8) * np.sqrt(np.clip(tmax - tmin, 0, None))
    pet = np.clip(pet, 0, None) * MONTH_DAYS  # mm/month
    P, PET = ppt.sum(1), pet.sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        mi = np.where(ppt > pet, 1 - pet / ppt, np.where(ppt < pet, ppt / pet - 1, 0.0))
    fs = (ppt * (tmean <= 0)).sum(1) / P
    # Koeppen summer/winter half-years (Kottek et al. 2006): AMJJAS / ONDJFM in the northern hemisphere
    summer, winter = ppt[:, 3:9], np.concatenate([ppt[:, 9:], ppt[:, :3]], 1)
    s = (summer.min(1) < 40) & (summer.min(1) < winter.max(1) / 3)
    w = winter.min(1) < summer.max(1) / 10
    return pd.DataFrame({"p_mm": P, "pet_mm": PET, "ai": P / PET, "im": mi.mean(1), "im_r": mi.max(1) - mi.min(1),
                         "fs": fs, "seas": np.where(s, "s", np.where(w, "w", "f")),
                         "summer_p_frac": summer.sum(1) / P})


def unep(ai):
    for hi, name in UNEP:
        if ai < hi:
            return name
    return "humid"


# ---------------------------------------------------------------- evidence from CAMELS
def plateau_ramp(x, y, grid, min_width=0.10):
    """Fit y = c0 below a, c1 above b, linear between (grid search over a < b; c0, c1 by least squares).
    The physical form: streamflow timing ignores snow until there is enough of it, then shifts with it,
    then saturates. Each segment at least min_width wide."""
    best = (np.inf, None)
    for a in grid:
        for b in grid:
            if a < min_width or b - a < min_width or x.max() - b < min_width:
                continue
            r = np.clip((x - a) / (b - a), 0, 1)
            X = np.column_stack([1 - r, r])
            coef, *_ = np.linalg.lstsq(X, y, rcond=None)
            sse = float(((X @ coef - y) ** 2).sum())
            if sse < best[0]:
                best = (sse, (a, b, coef))
    return best[1]


def fu_runoff_ratio(dryness):
    """1 - E/P from Fu's equation, dryness = PET / P."""
    return 1 - (1 + dryness - (1 + dryness ** FU_W) ** (1 / FU_W))


def evidence(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rd = lambda n: pd.read_csv(Path(a.camels) / f"camels_{n}.txt", sep=";", dtype={"gauge_id": str}).set_index("gauge_id")  # noqa: E731
    c = rd("clim").join(rd("hydro"))
    c = c[np.isfinite(c.hfd_mean) & np.isfinite(c.frac_snow)]
    # snow regime: half-flow date vs snow fraction (days after Oct 1)
    a_, b_, coef = plateau_ramp(c.frac_snow.to_numpy(), c.hfd_mean.to_numpy(), np.round(np.arange(0.02, 0.8, 0.01), 2))
    rng = np.random.default_rng(0)
    boot = []
    xs, ys = c.frac_snow.to_numpy(), c.hfd_mean.to_numpy()
    for _ in range(200):
        i = rng.integers(0, len(xs), len(xs))
        boot.append(plateau_ramp(xs[i], ys[i], np.round(np.arange(0.02, 0.8, 0.01), 2))[:2])
    boot = np.array(boot)
    # Budyko plausibility band: observed runoff ratio vs Fu's expectation at the basin's dryness
    ok = c.runoff_ratio > 0
    lr = np.log(c.runoff_ratio[ok] / fu_runoff_ratio(c.aridity[ok]))
    ev = {
        "source": "CAMELS (Addor et al. 2017), 671 basins; Daymet forcing, Priestley-Taylor PET, daily snow fraction",
        "snow_breaks_camels_frac_snow": [a_, b_],
        "snow_breaks_bootstrap_90ci": [list(np.quantile(boot[:, 0], [0.05, 0.95])), list(np.quantile(boot[:, 1], [0.05, 0.95]))],
        "snow_fit_halfflow_days": {"rain_plateau": float(coef[0]), "snow_plateau": float(coef[1])},
        "budyko_w": FU_W,
        "budyko_logratio_band": [float(np.quantile(lr, 0.025)), float(np.quantile(lr, 0.975))],
        "budyko_n": int(ok.sum()),
    }
    (out / "evidence.json").write_text(json.dumps(ev, indent=1))
    print(json.dumps(ev, indent=1))


# ---------------------------------------------------------------- features
def divides(hf, ids=None, vpu=None):
    import geopandas as gpd
    if vpu:
        return gpd.read_file(hf, layer="divides", where=f"vpuid = '{vpu}'", columns=["divide_id", "areasqkm"])
    parts = []
    ids = list(ids)
    for i in range(0, len(ids), 800):
        q = ",".join(f"'{x}'" for x in ids[i:i + 800])
        parts.append(gpd.read_file(hf, layer="divides", where=f"divide_id in ({q})", columns=["divide_id", "areasqkm"]))
    return pd.concat(parts, ignore_index=True)


def attrs(hf, ids):
    con = sqlite3.connect(hf)
    out = []
    ids = list(ids)
    for i in range(0, len(ids), 800):
        ch = ids[i:i + 800]
        out.append(pd.read_sql(
            'select divide_id, "mean.slope" as slope, "mode.IVGTYP" as ivgtyp, "mean.impervious" as impervious '
            f'from "divide-attributes" where divide_id in ({",".join("?" * len(ch))})', con, params=ch))
    q = pd.read_sql('select "mean.slope" as s from "divide-attributes"', con).s
    con.close()
    return pd.concat(out).drop_duplicates("divide_id").set_index("divide_id"), float(q.quantile(0.25))


def lakes_in(hf, gdf):
    import geopandas as gpd
    con = sqlite3.connect(hf)
    lk = pd.read_sql("select lake_id, lake_x, lake_y from lakes", con)
    con.close()
    pts = gpd.GeoDataFrame(lk, geometry=gpd.points_from_xy(lk.lake_x, lk.lake_y), crs=5070)
    j = gpd.sjoin(pts, gdf[["divide_id", "geometry"]].to_crs(5070), predicate="within")
    return j.groupby("divide_id").size()


def bucket_share(nwm_dir: Path):
    import xarray as xr
    rows = {}
    for d in sorted(nwm_dir.glob("gage-*_WY2017-2021")):
        f = next(d.glob("nwm_chrtout_*.nc"), None)
        cw = d / "crosswalk.csv"
        if not f or not cw.exists():
            continue
        ds = xr.open_dataset(f).sel(time=slice("2017-10-01", "2021-09-30"))
        b = ds.qBucket.sum("time").to_pandas()
        s = ds.qSfcLatRunoff.sum("time").to_pandas()
        w = pd.read_csv(cw)
        w = w[w.nwm_feature_id.isin(b.index)]
        bb = (w.nwm_feature_id.map(b) * w.weight).groupby(w.cat_id).sum()
        ss = (w.nwm_feature_id.map(s) * w.weight).groupby(w.cat_id).sum()
        for k, v in (bb / (bb + ss)).items():
            rows[k] = v
    return pd.Series(rows, name="bucket_share")


def features(a):
    from exactextract import exact_extract
    import rasterio
    hf = Path(a.hf).expanduser()
    if a.vpu:
        g = divides(hf, vpu=a.vpu)
        gage = pd.Series(f"vpu{a.vpu}", index=g.divide_id)
    else:
        c = pd.read_csv(a.cats, dtype=str)
        g = divides(hf, ids=c.divide_id.unique())
        gage = c.drop_duplicates("divide_id").set_index("divide_id").get("gage", pd.Series(dtype=str))
    tifs = {}
    for v in ("ppt", "tmin", "tmax"):
        tifs[v] = [str(next(Path(a.prism).glob(f"prism_{v}_us_25m_2020{m:02d}_avg_30y.tif"))) for m in range(1, 13)]
    with rasterio.open(tifs["ppt"][0]) as r:
        crs = r.crs
    gg = g.to_crs(crs)
    lat = gg.geometry.representative_point().y.to_numpy()
    arr = {}
    for v, fl in tifs.items():
        cols = []
        for f in fl:
            with rasterio.open(f) as r:
                z = exact_extract(r, gg, "mean", include_cols=["divide_id"], output="pandas")
            cols.append(z.set_index("divide_id")["mean"].reindex(g.divide_id).to_numpy(float))
        arr[v] = np.column_stack(cols)
    ci = climate_indices(arr["ppt"], arr["tmin"], arr["tmax"], lat)
    if a.prism_daily:
        ci["fs_monthly"] = ci.fs
        ci["fs_normals_daily"] = fs_daily(Path(a.prism_daily), gg)
        ci["fs"] = ci.fs_normals_daily
        ci["fs_source"] = "PRISM daily normals"
    if a.fs_csv:  # actual daily weather (forcing_snow_fraction.py): preferred, the CAMELS definition
        fx = pd.read_csv(a.fs_csv).set_index("divide_id").fs_forcing.reindex(g.divide_id).reset_index(drop=True)
        ci["fs_forcing"] = fx.to_numpy()
        ci["fs_monthly"] = ci.get("fs_monthly", ci.fs)
        ci["fs"] = fx.fillna(ci.fs).to_numpy()
        ci["fs_source"] = np.where(fx.notna(), "AORC forcing daily", ci.get("fs_source", "PRISM monthly"))
    ci.insert(0, "divide_id", g.divide_id.to_numpy())
    ci["area_km2"] = g.areasqkm.to_numpy()
    ci["lat"] = lat
    ci = ci.set_index("divide_id")
    at, slope_q25 = attrs(hf, ci.index)
    ci = ci.join(at)
    ci["slope_q25_conus"] = slope_q25
    ci["lakes"] = lakes_in(hf, g).reindex(ci.index).fillna(0).astype(int)
    ci["gage"] = gage.reindex(ci.index).to_numpy() if len(gage) else None
    if a.targets:
        tc = pd.concat([pd.read_csv(f) for f in Path(a.targets).glob("gage-*_WY2017-2021/target_check.csv")]).drop_duplicates("divide_id")
        tc = tc.set_index("divide_id")
        ci["nwm_rr"] = tc.runoff_over_precip.reindex(ci.index)
        ci["nwm_p_mm"] = tc.precip_mm_yr.reindex(ci.index)
        ci["flag_budget"] = tc.flag_budget.reindex(ci.index)
        ci["flag_target"] = tc.flag.reindex(ci.index)
    if a.catalog:  # e.g. an ngencal VPU run's catchments.csv
        tc = pd.read_csv(a.catalog).set_index("cat_id")
        ci["nwm_rr"] = (tc.runoff_mm_yr / tc.precip_mm_yr).reindex(ci.index)
        ci["nwm_p_mm"] = tc.precip_mm_yr.reindex(ci.index)
        ci["flag_budget"] = tc.flag_budget.reindex(ci.index)
        ci["flag_target"] = tc.flag.reindex(ci.index)
    if a.nwm:
        ci["bucket_share"] = bucket_share(Path(a.nwm)).reindex(ci.index)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    ci.to_csv(a.out)
    print(f"{a.out}: {len(ci)} catchments")


def fs_daily(d: Path, gg):
    """Snow fraction from PRISM daily normals: P on days with mean T <= 0 C / annual P (the CAMELS definition,
    Addor et al. 2017, on a typical year). The threshold is applied per 4 km cell, so elevation within a
    catchment counts; then catchment means of annual snowfall and annual P, and their ratio. The two annual
    grids are cached in <d>/fs_grids/."""
    from exactextract import exact_extract
    import rasterio
    cache = d / "fs_grids"
    snow_f, p_f = cache / "snow_p_mm.tif", cache / "p_mm.tif"
    if not snow_f.exists():
        cache.mkdir(exist_ok=True)
        days = sorted(f.name.split("_")[4] for f in d.glob("prism_ppt_us_25m_2020????_avg_30y.tif"))
        if len(days) < 365:
            raise SystemExit(f"{d}: only {len(days)} daily grids")
        snow = tot = None
        for day in days:
            rd = lambda v: rasterio.open(d / f"prism_{v}_us_25m_{day}_avg_30y.tif")  # noqa: E731
            with rd("ppt") as r:
                p = r.read(1, masked=True).astype("f8")
                prof = r.profile
            with rd("tmin") as r:
                tn = r.read(1, masked=True)
            with rd("tmax") as r:
                tx = r.read(1, masked=True)
            cold = ((tn + tx) / 2) <= 0
            if snow is None:
                snow, tot = np.zeros(p.shape), np.zeros(p.shape)
            snow += np.where(cold.filled(False), p.filled(0), 0)
            tot += p.filled(0)
        mask = np.ma.getmaskarray(p)
        prof.update(dtype="float32", count=1, nodata=-9999, compress="deflate")
        for f, a in ((snow_f, snow), (p_f, tot)):
            with rasterio.open(f, "w", **prof) as w:
                w.write(np.where(mask, -9999, a).astype("float32"), 1)
    vals = []
    for f in (snow_f, p_f):
        with rasterio.open(f) as r:
            z = exact_extract(r, gg, "mean", include_cols=["divide_id"], output="pandas").set_index("divide_id")
        vals.append(z["mean"].reindex(gg.divide_id).to_numpy(float))
    return vals[0] / vals[1]


# ---------------------------------------------------------------- rules
def snow_regime(fs, br):
    return np.where(fs < br[0], "rain", np.where(fs < br[1], "mixed", "snow"))


def groups(f: pd.DataFrame, ev: dict, br):
    lo, hi = ev["budyko_logratio_band"]
    expect = fu_runoff_ratio(1 / f.ai)
    with np.errstate(divide="ignore", invalid="ignore"):
        lr = np.log(f.nwm_rr / expect)
    f["fu_rr"] = expect
    f["nwm_vs_climate"] = lr
    f["implausible"] = (lr < lo) | (lr > hi)
    # Only the climate-based check gates the class. ngencal's budget check (flag_budget) fails in many healthy
    # humid catchments (it compares NWM's own P, ET and runoff), so it is reported, not used as a gate.
    f["target_unreliable"] = f.implausible
    f["zone"] = [unep(x) for x in f.ai]
    f["snow"] = snow_regime(f.fs.to_numpy(), br)
    low = f.nwm_rr < ev.get("low_yield_rr", LOW_YIELD_RR)
    g = np.where(f.target_unreliable, "target-unreliable",
                 np.where(low, np.where(f.snow == "rain", "low-yield (rain)", "low-yield (snow)"),
                          np.where(f.snow == "snow", "snow", np.where(f.snow == "mixed", "mixed snow/rain", "rain"))))
    f["group"] = g
    mods = []
    for r in f.itertuples():
        m = []
        # Koeppen: the s/w letters apply to temperate and snow climates only; the arid (B) class takes precedence,
        # so they are not given in semi-arid / arid zones. With snow they are Ds/Dw rather than Cs (Mediterranean).
        if r.zone in ("humid", "dry sub-humid") and r.seas in ("s", "w"):
            m.append("dry summer" if r.seas == "s" else "dry winter")
        if r.ivgtyp in CROP:
            m.append("cropland" + ("/flat" if r.slope <= r.slope_q25_conus else ""))
        if r.ivgtyp in WATERWET:
            m.append("wetland/water")
        if pd.notna(r.impervious) and r.impervious >= 10:  # percent
            m.append("urban")
        if r.lakes:
            m.append("lake")
        mods.append(",".join(m))
    f["modifiers"] = mods
    return f


def basin_label(f, ev, br):
    a = f.area_km2
    wm = lambda s: float(np.nansum(s * a) / np.nansum(a[np.isfinite(s)]))  # noqa: E731
    row = {k: wm(f[k]) for k in ("p_mm", "pet_mm", "ai", "im", "im_r", "fs", "summer_p_frac", "nwm_rr")
           if k in f}
    if "bucket_share" in f:
        row["bucket_share"] = wm(f.bucket_share)
    b = pd.DataFrame([row])
    for k in ("seas", "ivgtyp", "slope_q25_conus"):
        b[k] = f[k].mode().iat[0] if k != "slope_q25_conus" else f[k].iat[0]
    b["slope"] = wm(f.slope)
    b["impervious"] = wm(f.impervious)
    b["lakes"] = int(f.lakes.sum())
    b["budget_fail_share"] = float(np.average(f.flag_budget.fillna(False).astype(float), weights=a)) \
        if "flag_budget" in f else np.nan
    b = groups(b, ev, br).iloc[0].to_dict()
    share = f.groupby("group").area_km2.sum() / a.sum()
    b["agreement"] = float(share.get(b["group"], 0.0))
    b["catchment_groups"] = "; ".join(f"{k} {v:.0%}" for k, v in share.sort_values(ascending=False).items())
    # margins: distance to the nearest boundary that would change the group, relative to that boundary
    m = {"fs": min(abs(b["fs"] - x) / max(x, 1e-6) for x in br)}
    if np.isfinite(b.get("nwm_rr", np.nan)):
        t = ev.get("low_yield_rr", LOW_YIELD_RR)
        m["nwm_rr"] = abs(b["nwm_rr"] - t) / t
    b["margin_min"] = min(m.values())
    b["margin_axis"] = min(m, key=m.get)
    b["confidence"] = "high" if (b["agreement"] >= 0.75 and b["margin_min"] >= 0.25) else \
        ("low" if (b["agreement"] < 0.5 or b["margin_min"] < 0.10) else "medium")
    return b


def crosswalk(a):
    """Put the CAMELS-derived snow breakpoints on our monthly-PRISM fs scale, via the sweep basins that are in
    CAMELS (regression of our basin fs on CAMELS frac_snow), and record how our indices compare with CAMELS."""
    evf = Path(a.evidence) / "evidence.json"
    ev = json.loads(evf.read_text())
    f = pd.read_csv(a.features, dtype={"gage": str})
    w = lambda d, c: np.average(d[c], weights=d.area_km2)  # noqa: E731
    b = f.groupby("gage").apply(lambda d: pd.Series({k: w(d, k) for k in ("p_mm", "pet_mm", "ai", "fs")}))
    rd = lambda n: pd.read_csv(Path(a.camels) / f"camels_{n}.txt", sep=";", dtype={"gauge_id": str}).set_index("gauge_id")  # noqa: E731
    j = b.join(rd("clim"), how="inner")
    slope, icpt = np.polyfit(j.frac_snow, j.fs, 1)
    ev["fs_breaks_ours"] = [float(icpt + slope * x) for x in ev["snow_breaks_camels_frac_snow"]]
    ev["fs_crosswalk"] = {"n_basins": len(j), "ours = a + b * camels": [float(icpt), float(slope)],
                          "r": float(np.corrcoef(j.fs, j.frac_snow)[0, 1]),
                          "largest_misses": {g: [round(r.fs, 2), round(r.frac_snow, 2)] for g, r in
                                             j.assign(d=(j.fs - j.frac_snow).abs()).nlargest(3, "d").iterrows()}}
    ev["index_vs_camels"] = {
        "p": {"r": float(np.corrcoef(j.p_mm, j.p_mean * 365.25)[0, 1]), "median_ratio": float(np.median(j.p_mm / (j.p_mean * 365.25)))},
        "ai": {"r": float(np.corrcoef(j.ai, 1 / j.aridity)[0, 1]), "median_ratio": float(np.median(j.ai * j.aridity))},
    }
    evf.write_text(json.dumps(ev, indent=1))
    print(json.dumps({k: ev[k] for k in ("fs_breaks_ours", "fs_crosswalk", "index_vs_camels")}, indent=1))


def skill(a):
    """Low-yield threshold from calibration results: the NWM runoff ratio that best splits held-out catchment KGE
    (vs NWM) into two groups (least squares on KGE ranks), with a basin-block bootstrap (resample basins, not
    catchments, since catchments in a basin are not independent). Uses catchments whose target passes the
    Budyko check."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent / "brief"))
    from collect import basins, catchments
    evf = Path(a.evidence) / "evidence.json"
    ev = json.loads(evf.read_text())
    b = basins(Path(a.results), a.sweep_csv).set_index("gage")
    c = catchments(Path(a.results))
    c = c[(c.window == "valid") & (c.variant != "baseline") & ~c.flag & ~c.gage.map(b.excluded)]
    f = pd.read_csv(a.features).set_index("divide_id")
    lo, hi = ev["budyko_logratio_band"]
    with np.errstate(divide="ignore", invalid="ignore"):
        lr = np.log(f.nwm_rr / fu_runoff_ratio(1 / f.ai))
    c["rr"] = c.cat_id.map(f.nwm_rr)
    c = c[c.cat_id.map((lr >= lo) & (lr <= hi)).fillna(False).astype(bool) & c.rr.notna()]
    grid = np.round(np.arange(0.05, 0.45, 0.01), 2)

    def best(x, y):
        s = [((y[x < t] - y[x < t].mean()) ** 2).sum() + ((y[x >= t] - y[x >= t].mean()) ** 2).sum() for t in grid]
        return float(grid[int(np.argmin(s))])

    x, y = c.rr.to_numpy(), c.kge.rank().to_numpy()
    t = best(x, y)
    rng = np.random.default_rng(0)
    gs = c.gage.unique()
    bs = []
    for _ in range(500):
        pick = rng.choice(gs, len(gs))
        d = pd.concat([c[c.gage == g] for g in pick])
        bs.append(best(d.rr.to_numpy(), d.kge.rank().to_numpy()))
    ev["low_yield_rr"] = t
    ev["low_yield_evidence"] = {
        "source": f"sweep held-out KGE vs NWM, {len(c)} QA-passing catchments in {len(gs)} basins (calibrated, all 13 params)",
        "basin_bootstrap_90ci": [float(x_) for x_ in np.quantile(bs, [0.05, 0.95])],
        "kge_median_below": float(c.kge[x < t].median()), "kge_median_above": float(c.kge[x >= t].median()),
        "n_below": int((x < t).sum())}
    evf.write_text(json.dumps(ev, indent=1))
    print(json.dumps({k: ev[k] for k in ("low_yield_rr", "low_yield_evidence")}, indent=1))


def classify(a):
    ev = json.loads((Path(a.evidence) / "evidence.json").read_text())
    f = pd.read_csv(a.features, dtype={"gage": str}).set_index("divide_id")
    # daily fs (CAMELS definition) -> CAMELS breakpoints as they are; monthly fs -> the crosswalked ones
    br = ev["snow_breaks_camels_frac_snow"] if "fs_monthly" in f else ev["fs_breaks_ours"]
    print(f"snow breakpoints: {br} ({'daily fs' if 'fs_monthly' in f else 'monthly fs, crosswalked'})")
    f = groups(f, ev, br)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    f.to_csv(out / "catchments_v2.csv")
    rows = []
    for g, sub in f.groupby("gage"):
        b = basin_label(sub, ev, br)
        b["gage"] = g
        b["catchments"] = len(sub)
        rows.append(b)
    pd.DataFrame(rows).to_csv(out / "basins_v2.csv", index=False)
    print(f"{out}: {len(f)} catchments, {len(rows)} basins")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    e = sp.add_parser("evidence")
    e.add_argument("--camels", required=True)
    e.add_argument("--out", required=True)
    ft = sp.add_parser("features")
    ft.add_argument("--cats")
    ft.add_argument("--vpu")
    ft.add_argument("--prism", required=True)
    ft.add_argument("--hf", required=True)
    ft.add_argument("--targets")
    ft.add_argument("--nwm")
    ft.add_argument("--catalog")
    ft.add_argument("--prism-daily")
    ft.add_argument("--fs-csv")
    ft.add_argument("--out", required=True)
    x = sp.add_parser("crosswalk")
    x.add_argument("--features", required=True)
    x.add_argument("--evidence", required=True)
    x.add_argument("--camels", required=True)
    k = sp.add_parser("skill")
    k.add_argument("--features", required=True)
    k.add_argument("--evidence", required=True)
    k.add_argument("--results", required=True)
    k.add_argument("--sweep-csv", required=True)
    c = sp.add_parser("classify")
    c.add_argument("--features", required=True)
    c.add_argument("--evidence", required=True)
    c.add_argument("--out", required=True)
    a = ap.parse_args()
    {"evidence": evidence, "features": features, "crosswalk": crosswalk, "skill": skill, "classify": classify}[a.cmd](a)


if __name__ == "__main__":
    main()
