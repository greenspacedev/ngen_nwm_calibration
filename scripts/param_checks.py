"""Physical checks on calibrated CFE parameter sets (Q3.13): how far calibration moved each
parameter from the catchment's a priori (.ini / hydrofabric) value, and which sets are physically
impossible, implausible, or pegged at a search-range bound. A diagnostic, not a prior.

    # one run folder (best_params.csv) against its bundle's a priori values
    python scripts/param_checks.py check --params runs/x17/c_s1_02450250/best_params.csv \
        --meta runs/bundles/stage2_02450250/meta.json --space config/x17/x17.toml [--out x.csv]
    # every X1.7 run folder -> per_catchment.csv, tables.md
    python scripts/param_checks.py x17 --root <main checkout> --space config/x17/x17.toml \
        --out results/q313_param_checks
    # hand-made rows that break each rule
    python scripts/param_checks.py selftest

Needs pandas, numpy (Python >= 3.11 for tomllib):
    uv run --no-project --with pandas --with numpy python scripts/param_checks.py ...

Flags (each one a flag, not a verdict):
  impossible   domain : a value outside the range where CFE's equations mean anything (see DOMAIN)
               wlt_ge_sat : wltsmc >= maxsmc (wilting point at or above porosity)
               fc_ge_sat  : field-capacity storage >= saturated storage (the soil reservoir can
                            never drain: CFE's percolation and lateral flow need soil > threshold)
  implausible  texture    : (b, satpsi, satdk) fits no USDA texture class of Clapp &
                            Hornberger (1978) (see CH78 and texture_class()). maxsmc is left out
                            (D3.8): CFE's soil depth is fixed, so maxsmc sets the soil store's
                            size and acts as a storage knob, not porosity. --texture-maxsmc puts
                            it back (the first-pass rule). Reported instead: soil_storage_mm
                            (maxsmc x depth) and maxsmc_below_porosity (< 0.274, info only)
               fc_le_wilt : field capacity at or below the wilting point (ET is never
                            moisture-limited above wilting point; the Budyko ramp vanishes)
               gw_fast    : the groundwater store can empty in one hourly step
                            (Cgw * (exp(expon) - 1) >= max_gw_storage)
  pegged       a value within 1% of a search-range bound (in the search's own space, log10 for
               log parameters); classified as at a physical limit, range below/above the a priori
               value, or pulled away from an a priori value inside the range.
"""
import argparse
import json
import math
import re
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd

PARAMS = ["b", "satpsi", "satdk", "maxsmc", "refkdt", "slope", "max_gw_storage", "expon", "Cgw",
          "Klf", "Kn", "wltsmc", "alpha_fc"]
# .ini key for each kernel parameter (rust/cfe-core/src/config.rs). `expon` is the groundwater
# exponent (model.rs: gw_expon = p.expon), not soil_params.expon.
INI_KEY = {"b": "soil_params.b", "satpsi": "soil_params.satpsi", "satdk": "soil_params.satdk",
           "maxsmc": "soil_params.smcmax", "refkdt": "refkdt", "slope": "soil_params.slop",
           "max_gw_storage": "max_gw_storage", "expon": "expon", "Cgw": "Cgw", "Klf": "K_lf",
           "Kn": "K_nash_subsurface", "wltsmc": "soil_params.wltsmc", "alpha_fc": "alpha_fc"}
# shifts from a priori reported as log10(value / a priori) (they span orders of magnitude)
LOG_SHIFT = {"satdk", "Cgw", "satpsi"}

# rust/cfe-core/src/model.rs constants
ATM_PA = 101325.0
WATER_SPECIFIC_WEIGHT = 9810.0
STEP_H = 1.0

# Domain where CFE's equations are defined (rust/cfe-core/src/model.rs reset() and cfe()):
#   b > 1          : soil_threshold divides by (1 - 1/b); b <= 1 flips or blows it up
#   alpha_fc       : omega = alpha_fc*ATM/gamma - 0.5 [m] must be > 0 (field-capacity head)
#   Klf, Kn in [0,1]: fraction of the store released per step (Kn > 1 makes Nash storage < 0)
#   slope in [0,1] : CFE's gradient factor at the soil bottom (0 = no flow)
#   maxsmc in (0,1], satpsi, satdk, max_gw_storage > 0; Cgw, refkdt >= 0; expon > 0
DOMAIN = {
    "b": (1.0, math.inf, "open_lo"), "satpsi": (0.0, math.inf, "open_lo"),
    "satdk": (0.0, math.inf, "open_lo"), "maxsmc": (0.0, 1.0, "open_lo"),
    "refkdt": (0.0, math.inf, ""), "slope": (0.0, 1.0, ""),
    "max_gw_storage": (0.0, math.inf, "open_lo"), "expon": (0.0, math.inf, "open_lo"),
    "Cgw": (0.0, math.inf, ""), "Klf": (0.0, 1.0, ""), "Kn": (0.0, 1.0, ""),
    "wltsmc": (0.0, 1.0, ""), "alpha_fc": (0.5 * WATER_SPECIFIC_WEIGHT / ATM_PA, math.inf, "open_lo"),
}
# bounds that are themselves physical limits: a parameter pegged there cannot be widened
PHYSICAL_BOUND = {"slope": (0.0, 1.0), "Klf": (0.0, 1.0), "Kn": (0.0, 1.0), "b": (1.0, None)}

# Clapp & Hornberger (1978, WRR 14(4) 601-604) Table 2, as reproduced in Dingman (2002) Table 6-1
# and the CSDMS TopoFlow soil-properties page (read 2026-12-05). Per USDA texture class:
# porosity theta_s (SD), Ksat [cm/s] (no SD given), psi_s [cm] (SD), b (SD). Sandy clay's b SD is
# printed as 4.45 there (same as silty clay); kept as printed.
CH78 = pd.DataFrame([
    # class,            ths,  ths_sd, ks_cms,  psi_cm, psi_sd, b,    b_sd
    ("sand",            0.395, 0.056, 1.76e-2, 12.1, 14.3, 4.05, 1.78),
    ("loamy sand",      0.410, 0.068, 1.56e-2, 9.0, 12.4, 4.38, 1.47),
    ("sandy loam",      0.435, 0.086, 3.47e-3, 21.8, 31.0, 4.90, 1.75),
    ("silt loam",       0.485, 0.056, 7.20e-4, 78.6, 51.2, 5.30, 1.96),
    ("loam",            0.451, 0.078, 6.95e-4, 47.8, 51.2, 5.39, 1.87),
    ("sandy clay loam", 0.420, 0.059, 6.30e-4, 29.9, 37.8, 7.12, 2.43),
    ("silty clay loam", 0.477, 0.057, 1.70e-4, 35.6, 37.8, 7.75, 2.77),
    ("clay loam",       0.476, 0.053, 2.45e-4, 63.0, 51.0, 8.52, 3.44),
    ("sandy clay",      0.426, 0.057, 2.17e-4, 15.3, 17.3, 10.4, 4.45),
    ("silty clay",      0.492, 0.064, 1.03e-4, 49.0, 62.1, 10.4, 4.45),
    ("clay",            0.482, 0.050, 1.28e-4, 40.5, 39.7, 11.4, 3.70),
], columns=["cls", "ths", "ths_sd", "ks_cms", "psi_cm", "psi_sd", "b", "b_sd"])
CH78["ks"] = CH78.ks_cms / 100.0      # m/s
CH78["psi"] = CH78.psi_cm / 100.0     # m
# Texture rule: a set fits a class if b and theta_s are within 2 SD of the class mean, psi_s is
# within the class mean + 2 SD (mean - 2 SD is negative for every class, so no lower limit), and
# Ksat is within one order of magnitude of the class value. CH78 gives no Ksat spread; the
# factor of 10 is our choice (Cosby et al. 1984 found within-class log10 Ksat spreads of roughly
# that size). A set that fits no class is flagged. Intentionally loose: it catches combinations
# such as clay-like b with sand-like Ksat, not ordinary calibration drift.
TEX_NSD = 2.0
TEX_KS_DECADES = 1.0
# D3.8 (Will, 2026-12-05): maxsmc is a storage knob in CFE (fixed 2 m depth), so it is not part of
# the texture rule. True restores the first-pass rule (theta_s within 2 SD of a class).
MAXSMC_IN_TEXTURE = False
# lowest CH78 porosity limit (loamy sand mean - 2 SD); maxsmc below it is reported, not flagged
POROSITY_FLOOR = 0.274


def fits_class(b, satpsi, satdk, maxsmc):
    """Boolean matrix (n sets x 11 classes): does each set fit each CH78 class?"""
    b, satpsi, satdk, maxsmc = (np.asarray(x, float)[:, None] for x in (b, satpsi, satdk, maxsmc))
    t = CH78
    ok_b = np.abs(b - t.b.values) <= TEX_NSD * t.b_sd.values
    ok_th = (np.abs(maxsmc - t.ths.values) <= TEX_NSD * t.ths_sd.values) if MAXSMC_IN_TEXTURE else True
    ok_psi = satpsi <= t.psi.values + TEX_NSD * t.psi_sd.values / 100.0
    ok_ks = np.abs(np.log10(np.maximum(satdk, 1e-300)) - np.log10(t.ks.values)) <= TEX_KS_DECADES
    return ok_b & ok_th & ok_psi & ok_ks


def texture_envelope_fail(b, satpsi, satdk, maxsmc):
    """Per parameter: True where the value fits that parameter's limits for no CH78 class at all
    (an envelope failure, as opposed to a combination that no single class has)."""
    b, satpsi, satdk, maxsmc = (np.asarray(x, float)[:, None] for x in (b, satpsi, satdk, maxsmc))
    t = CH78
    env = {"b": ~(np.abs(b - t.b.values) <= TEX_NSD * t.b_sd.values).any(axis=1),
            "satpsi": ~(satpsi <= t.psi.values + TEX_NSD * t.psi_sd.values / 100.0).any(axis=1),
            "satdk": ~(np.abs(np.log10(np.maximum(satdk, 1e-300)) - np.log10(t.ks.values))
                       <= TEX_KS_DECADES).any(axis=1)}
    if MAXSMC_IN_TEXTURE:
        env["maxsmc"] = ~(np.abs(maxsmc - t.ths.values) <= TEX_NSD * t.ths_sd.values).any(axis=1)
    return env


def texture_class(b, satpsi, satdk, maxsmc):
    """Nearest CH78 class (normalized distance over b, theta_s, log10 psi_s, log10 Ksat) and
    whether any class fits (fits_class)."""
    b, satpsi, satdk, maxsmc = (np.asarray(x, float) for x in (b, satpsi, satdk, maxsmc))
    t = CH78
    d = (((b[:, None] - t.b.values) / t.b_sd.values) ** 2
         + (((maxsmc[:, None] - t.ths.values) / t.ths_sd.values) ** 2 if MAXSMC_IN_TEXTURE else 0.0)
         + (np.log10(np.maximum(satpsi, 1e-300))[:, None] - np.log10(t.psi.values)) ** 2
         + (np.log10(np.maximum(satdk, 1e-300))[:, None] - np.log10(t.ks.values)) ** 2)
    nearest = t.cls.values[d.argmin(axis=1)]
    return nearest, fits_class(b, satpsi, satdk, maxsmc).any(axis=1)


def field_capacity(b, satpsi, maxsmc, alpha_fc, depth):
    """CFE's soil_threshold [m] (model.rs reset(), bmi_cfe.c init_soil_reservoir): water held in
    a soil column of `depth` m at field capacity, integrating the Clapp-Hornberger retention curve
    theta = maxsmc * (satpsi / psi)^(1/b) from head omega to omega + depth, where omega is the
    field-capacity head alpha_fc * ATM / gamma - 0.5 m. Returned as storage in m."""
    b, satpsi, maxsmc, alpha_fc = (np.asarray(x, float) for x in (b, satpsi, maxsmc, alpha_fc))
    omega = alpha_fc * ATM_PA / WATER_SPECIFIC_WEIGHT - 0.5
    e = 1.0 - 1.0 / b
    with np.errstate(all="ignore"):
        lower = omega ** e / e
        upper = (omega + depth) ** e / e
        return maxsmc * (1.0 / satpsi) ** (-1.0 / b) * (upper - lower)


def gw_half_time_h(cgw, expon, gwmax):
    """Hours for the groundwater store to drain from full to half full with no recharge:
    dS/dt = -Cgw (exp(expon S/Smax) - 1)  =>  t = Smax/(expon Cgw) [ln(1-e^-a) - ln(1-e^-a/2)]."""
    cgw, a, gwmax = (np.asarray(x, float) for x in (cgw, expon, gwmax))
    with np.errstate(all="ignore"):
        return gwmax / (a * cgw) * (np.log1p(-np.exp(-a)) - np.log1p(-np.exp(-a / 2.0)))


def parse_ini(text):
    """CFE .ini text -> {key: float or str}; strips unit brackets such as `3.38e-06[m s-1]`."""
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = re.sub(r"\[[^\]]*\]\s*$", "", v.strip())
        try:
            out[k.strip()] = float(v)
        except ValueError:
            out[k.strip()] = v
    return out


def load_apriori(meta_path):
    """A priori values per catchment from a cfe-bundle meta.json (its `ini` text is the basin's
    config/cat_config/CFE/<cat>.ini). Columns: PARAMS + depth."""
    meta = json.loads(Path(meta_path).read_text())
    rows = {}
    for c in meta["catchments"]:
        ini = parse_ini(c["ini"])
        r = {p: float(ini[INI_KEY[p]]) for p in PARAMS}
        r["depth"] = float(ini["soil_params.depth"])
        rows[c["id"]] = r
    return pd.DataFrame.from_dict(rows, orient="index").rename_axis("cat_id"), meta


def load_space(path):
    """[params.CFE] of a calibrate.py / cfe-calib TOML: {name: (lo, hi, log)}."""
    sp = tomllib.loads(Path(path).read_text())["params"]["CFE"]
    return {k: (float(v[0]), float(v[1]), len(v) > 2 and v[2] == "log") for k, v in sp.items()}


def to_unit(space, p, v):
    lo, hi, log = space[p]
    v = np.asarray(v, float)
    if log:
        lo, hi = math.log10(lo), math.log10(hi)
        with np.errstate(divide="ignore", invalid="ignore"):
            v = np.log10(v)
    return (v - lo) / (hi - lo)


def check(values, apriori, space, peg_tol=0.01):
    """values: DataFrame indexed by cat_id with columns PARAMS (missing ones fall back to a
    priori, i.e. not calibrated); apriori: load_apriori(); space: load_space().
    Returns one row per catchment."""
    a = apriori.reindex(values.index)
    v = pd.DataFrame(index=values.index)
    for p in PARAMS:
        v[p] = values[p] if p in values else a[p]
    depth = a["depth"].fillna(2.0).values
    out = pd.DataFrame(index=values.index)
    for p in PARAMS:
        out[f"{p}"] = v[p]
        out[f"{p}_apriori"] = a[p]
        with np.errstate(divide="ignore", invalid="ignore"):
            out[f"{p}_shift"] = np.log10(v[p] / a[p]) if p in LOG_SHIFT else v[p] - a[p]
        if p in space:
            out[f"{p}_dunit"] = to_unit(space, p, v[p]) - to_unit(space, p, a[p])

    # impossible
    dom = []
    for i in range(len(v)):
        bad = []
        for p, (lo, hi, kind) in DOMAIN.items():
            x = v[p].iat[i]
            if not np.isfinite(x) or x > hi or x < lo or (kind == "open_lo" and x <= lo):
                bad.append(p)
        dom.append(";".join(bad))
    out["imp_domain"] = [bool(s) for s in dom]
    out["imp_domain_params"] = dom
    out["imp_wlt_ge_sat"] = (v.wltsmc >= v.maxsmc).values
    fc = field_capacity(v.b, v.satpsi, v.maxsmc, v.alpha_fc, depth)
    out["fc_vol"] = fc / depth
    out["imp_fc_ge_sat"] = ~(fc < v.maxsmc.values * depth)          # NaN (bad domain) counts
    fc0 = field_capacity(a.b, a.satpsi, a.maxsmc, a.alpha_fc, depth)
    out["fc_vol_apriori"] = fc0 / depth

    # implausible
    nearest, fits = texture_class(v.b, v.satpsi, v.satdk, v.maxsmc)
    out["texture_nearest"] = nearest
    out["impl_texture"] = ~fits
    env = texture_envelope_fail(v.b, v.satpsi, v.satdk, v.maxsmc)
    out["texture_out_of_envelope"] = [";".join(p for p in env if env[p][i]) for i in range(len(v))]
    n0, f0 = texture_class(a.b, a.satpsi, a.satdk, a.maxsmc)
    out["texture_nearest_apriori"] = n0
    out["impl_texture_apriori"] = ~f0
    out["soil_storage_mm"] = v.maxsmc.values * depth * 1000.0
    out["soil_storage_mm_apriori"] = a.maxsmc.values * depth * 1000.0
    out["maxsmc_below_porosity"] = (v.maxsmc < POROSITY_FLOOR).values
    out["impl_fc_le_wilt"] = ~(fc > v.wltsmc.values * depth)
    out["impl_fc_le_wilt_apriori"] = ~(fc0 > a.wltsmc.values * depth)
    full_flux = v.Cgw * np.expm1(v.expon)
    out["gw_full_flux_ratio"] = full_flux / v.max_gw_storage      # >= 1: empties in one step
    out["gw_half_h"] = gw_half_time_h(v.Cgw, v.expon, v.max_gw_storage)
    out["impl_gw_fast"] = (full_flux >= v.max_gw_storage).values
    out["impl_gw_fast_apriori"] = (a.Cgw * np.expm1(a.expon) >= a.max_gw_storage).values

    # pegged
    peg, cls = [], []
    for i in range(len(v)):
        ps, cs = [], []
        for p in space:
            if p not in values:
                continue
            u = float(to_unit(space, p, v[p].iat[i]))
            if not (u <= peg_tol or u >= 1 - peg_tol):
                continue
            side = "lo" if u <= peg_tol else "hi"
            ps.append(f"{p}:{side}")
            cs.append(f"{p}:{side}:{peg_class(p, side, space, a[p].iat[i])}")
        peg.append(";".join(ps))
        cls.append(";".join(cs))
    out["n_pegged"] = [len(s.split(";")) if s else 0 for s in peg]
    out["pegged"] = peg
    out["pegged_class"] = cls
    out["any_impossible"] = out[["imp_domain", "imp_wlt_ge_sat", "imp_fc_ge_sat"]].any(axis=1)
    out["any_implausible"] = out[["impl_texture", "impl_fc_le_wilt", "impl_gw_fast"]].any(axis=1)
    return out


def peg_class(p, side, space, apriori):
    """Why a parameter sits at a bound: `physical` (the bound is a physical limit, e.g. slope 0
    or Kn 1), `range` (the a priori value lies beyond that bound, so the range cuts off physics),
    or `pulled` (the a priori value is inside the range; calibration pushed the value away)."""
    lo, hi, _ = space[p]
    bound = lo if side == "lo" else hi
    phys = PHYSICAL_BOUND.get(p)
    if phys and phys[0 if side == "lo" else 1] is not None and bound == phys[0 if side == "lo" else 1]:
        return "physical"
    if (side == "lo" and apriori <= lo) or (side == "hi" and apriori >= hi):
        return "range"
    return "pulled"


def read_best_params(path):
    bp = pd.read_csv(path).set_index("cat_id")
    cols = {c: c.split(".", 1)[1] for c in bp.columns if c.startswith("CFE.")}
    return bp[list(cols)].rename(columns=cols)


# ------------------------------------------------------------------------------------- X1.7 batch
GAGES = {"02450250": "Sipsey AL", "03180500": "Greenbrier WV", "04296000": "Vermont",
         "05592050": "Illinois", "10154200": "Provo UT", "12020000": "Chehalis WA",
         "10321590": "Susie Ck NV"}
ARMS = ["c", "m", "ml", "mt", "ac", "w", "a"]
RULES = {"imp_domain": "impossible: outside kernel domain",
         "imp_wlt_ge_sat": "impossible: wltsmc >= maxsmc",
         "imp_fc_ge_sat": "impossible: field capacity >= saturation",
         "impl_texture": "implausible: fits no CH78 texture class",
         "impl_fc_le_wilt": "implausible: field capacity <= wilting point",
         "impl_gw_fast": "implausible: GW store can empty in one step",
         "any_impossible": "any impossible",
         "any_implausible": "any implausible"}


def run_x17(root, out, peg_tol, space_path=None):
    root, out = Path(root), Path(out)
    space = load_space(space_path or root / "config/x17/x17.toml")
    frames = []
    for g, name in GAGES.items():
        apri, meta = load_apriori(root / f"runs/bundles/stage2_{g}/meta.json")
        info = pd.read_csv(root / f"runs/x17/in_{g}/groups.csv").set_index("cat_id")
        for arm in ARMS:
            for s in (1, 2, 3):
                d = root / f"runs/x17/{arm}_s{s}_{g}"
                if not (d / "best_params.csv").exists():
                    print(f"missing {d}", file=sys.stderr)
                    continue
                r = check(read_best_params(d / "best_params.csv"), apri, space, peg_tol)
                r = r.join(info[["sfc_rel", "flagged", "area_km2"]])
                r.insert(0, "seed", s)
                r.insert(0, "arm", arm)
                r.insert(0, "basin", name)
                r.insert(0, "gage", g)
                frames.append(r.reset_index())
    df = pd.concat(frames, ignore_index=True)
    df["surface"] = np.where(df.sfc_rel < 0.1, "starved", np.where(df.sfc_rel > 5, "piled", "normal"))
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "per_catchment.csv", index=False, float_format="%.6g")
    (out / "tables.md").write_text(summarize(df, space, peg_tol))
    return df


def pct(x):
    return f"{100 * x:.1f}%"


def mdtable(df, fmt=pct):
    cols = list(df.columns)
    lines = ["| " + " | ".join([df.index.name or ""] + [str(c) for c in cols]) + " |",
             "|" + "---|" * (len(cols) + 1)]
    for i, r in df.iterrows():
        lines.append("| " + " | ".join([str(i)] + [fmt(x) if isinstance(x, (float, np.floating)) else str(x)
                                                    for x in r.values]) + " |")
    return "\n".join(lines)


def summarize(df, space, peg_tol):
    cm = df[df.arm.isin(["c", "m"])]
    n_runs = cm.groupby(["arm", "seed", "gage"]).ngroups
    n_cat = cm[["gage", "cat_id"]].drop_duplicates().shape[0]
    L = ["# Q3.13: physical checks on calibrated CFE parameters (X1.7 runs)", "",
         f"Generated by `scripts/param_checks.py x17`. Inputs: `runs/x17/<arm>_s<seed>_<gage>/best_params.csv` "
         f"(main checkout), a priori values from each catchment's CFE .ini (`runs/bundles/stage2_<gage>/meta.json`, "
         f"identical to the basin folders' `config/cat_config/CFE/*.ini`), ranges from `config/x17/x17.toml`, "
         f"surface flags from `runs/x17/in_<gage>/groups.csv`. Arms c and m: {n_runs} run folders, {n_cat} catchments, "
         f"{len(cm)} parameter sets. Shares are over parameter sets (catchment x seed). Pegged = within "
         f"{peg_tol:.0%} of a bound in search space (F1.14 used 2%). [T1 · M4 · X1.7 basins × 3 seeds]", ""]

    # 1. a priori baseline
    ap = df[(df.arm == "c") & (df.seed == 1)]
    L += ["## 1. A priori sets (hydrofabric .ini values), for reference", "",
          f"{len(ap)} catchments. Texture: {pct(ap.impl_texture_apriori.mean())} fit no CH78 class; "
          f"field capacity <= wilting point: {pct(ap.impl_fc_le_wilt_apriori.mean())}; "
          f"GW store can empty in one step: {pct(ap.impl_gw_fast_apriori.mean())}.", ""]
    outside = {p: ((ap[f"{p}_apriori"] < space[p][0]) | (ap[f"{p}_apriori"] > space[p][1])).mean() for p in space}
    L += ["A priori values outside the X1.7 search range (share of catchments): "
          + ", ".join(f"{p} {pct(x)}" for p, x in outside.items() if x > 0) + ".", ""]

    # 2. share flagged per rule, by arm and by surface flag
    L += ["## 2. Share of parameter sets flagged, per rule", "",
          "By arm and surface flag (flagged = surface target < 0.1x or > 5x the basin median, `groups.csv`).", ""]
    rows = {}
    for arm in ["c", "m"]:
        for fl in [False, True]:
            sub = cm[(cm.arm == arm) & (cm.flagged == fl)]
            rows[f"{arm}, {'flagged' if fl else 'unflagged'} (n={len(sub)})"] = {RULES[k]: sub[k].mean() for k in RULES}
        sub = cm[cm.arm == arm]
        rows[f"{arm}, all (n={len(sub)})"] = {RULES[k]: sub[k].mean() for k in RULES}
    t = pd.DataFrame(rows)
    t.index.name = "rule"
    L += [mdtable(t), ""]
    # pegged
    prow = {}
    for arm in ["c", "m"]:
        for lab, sel in [("unflagged", cm.flagged == False), ("flagged", cm.flagged == True)]:  # noqa: E712
            sub = cm[(cm.arm == arm) & sel]
            prow[f"{arm}, {lab}"] = {"params pegged (share of values)": sub.n_pegged.sum() / (len(sub) * len(space)),
                                     "sets with >= 1 pegged": (sub.n_pegged > 0).mean()}
    t = pd.DataFrame(prow)
    t.index.name = "pegging"
    L += [mdtable(t), ""]

    # by surface class (starved / piled / normal), arm c and m
    srows = {}
    for arm in ["c", "m"]:
        for sc in ["normal", "starved", "piled"]:
            sub = cm[(cm.arm == arm) & (cm.surface == sc)]
            if len(sub):
                srows[f"{arm}, {sc} (n={len(sub)})"] = {RULES[k]: sub[k].mean() for k in
                                                        ["impl_texture", "impl_fc_le_wilt", "impl_gw_fast", "any_implausible", "any_impossible"]}
                srows[f"{arm}, {sc} (n={len(sub)})"]["params pegged"] = sub.n_pegged.sum() / (len(sub) * len(space))
    t = pd.DataFrame(srows)
    t.index.name = "rule"
    L += ["By surface class (starved < 0.1x, piled > 5x basin median surface depth):", "", mdtable(t), ""]

    # by basin, any implausible
    b = cm.groupby(["basin", "arm"]).any_implausible.mean().unstack("arm")
    b2 = cm.groupby(["basin", "arm"]).impl_texture.mean().unstack("arm")
    b3 = cm.groupby(["basin", "arm"]).impl_gw_fast.mean().unstack("arm")
    bt = pd.DataFrame({"any implausible c": b.c, "any implausible m": b.m, "texture c": b2.c, "texture m": b2.m,
                       "gw_fast c": b3.c, "gw_fast m": b3.m})
    bt["texture a priori"] = ap.groupby("basin").impl_texture_apriori.mean()
    L += ["By basin:", "", mdtable(bt), ""]

    # texture breakdown
    tx = cm[cm.impl_texture]
    env = tx.texture_out_of_envelope.fillna("")
    trow = {p: env.str.contains(p).mean()
            for p in (["maxsmc"] if MAXSMC_IN_TEXTURE else []) + ["satdk", "b", "satpsi"]}
    trow["no single parameter (combination only)"] = (env == "").mean()
    L += [f"Texture flags broken down ({len(tx)} flagged sets, arms c+m): share where each parameter lies outside "
          "every CH78 class's limits on its own (a set can have several), and share where every parameter fits "
          "some class but no one class fits all of them together:", "",
          "| cause | share of texture-flagged sets |", "|---|---|"]
    L += [f"| {k} | {pct(x)} |" for k, x in trow.items()]
    L += ["", f"Calibrated maxsmc below 0.274 (loamy sand mean − 2 SD, the lowest CH78 limit): "
          f"{pct((cm.maxsmc < 0.274).mean())} of arm c+m sets (a priori: {pct((ap.maxsmc_apriori < 0.274).mean())}).", ""]

    # seed spread for the card's key comparison
    sp = cm.groupby(["arm", "seed", "flagged"]).any_implausible.mean().unstack(["arm", "flagged"])
    L += ["Seed spread of 'any implausible' (share per seed, seeds 1/2/3):", "",
          "| group | c | m |", "|---|---|---|"]
    for fl, lab in [(False, "unflagged"), (True, "flagged")]:
        L.append(f"| {lab} | " + " | ".join("/".join(pct(x) for x in sp[(arm, fl)].values) for arm in ["c", "m"]) + " |")
    L.append("")

    # all arms, compact
    arow = {}
    for arm in ARMS:
        sub = df[df.arm == arm]
        if len(sub):
            arow[arm] = {"any impossible": sub.any_impossible.mean(), "any implausible": sub.any_implausible.mean(),
                         "texture": sub.impl_texture.mean(), "fc <= wilt": sub.impl_fc_le_wilt.mean(),
                         "gw fast": sub.impl_gw_fast.mean(),
                         "pegged values": sub.n_pegged.sum() / (len(sub) * len(space)),
                         "implausible, flagged": sub[sub.flagged].any_implausible.mean()}
    t = pd.DataFrame(arow).T
    t.index.name = "arm"
    L += ["All X1.7 arms (for context; arms defined in L1 X1.7):", "", mdtable(t), ""]

    # 3. movement from a priori
    L += ["## 3. How far calibration moved each parameter from its a priori value", "",
          "`|dunit|` = |calibrated − a priori| as a fraction of the search range (log10 space for satdk and Cgw), "
          "median over parameter sets; `shift` = median calibrated − a priori (log10 ratio for satdk, satpsi, Cgw). "
          "Parameters whose a priori is a constant NGIAB default rather than a hydrofabric value: "
          + ", ".join(p for p in PARAMS if df[f"{p}_apriori"].nunique() == 1) + ".", ""]
    mrows = {}
    for p in space:
        r = {}
        for arm in ["c", "m"]:
            sub = cm[cm.arm == arm]
            r[f"median |dunit| {arm}"] = sub[f"{p}_dunit"].abs().median()
            r[f"median shift {arm}"] = sub[f"{p}_shift"].median()
        r["median a priori"] = cm[f"{p}_apriori"].median()
        r["median calibrated (c)"] = cm[cm.arm == "c"][p].median()
        mrows[p] = r
    t = pd.DataFrame(mrows).T.sort_values("median |dunit| c", ascending=False)
    t.index.name = "param"
    L += [mdtable(t, fmt=lambda x: f"{x:.3g}"), ""]

    # 4. pegged: range-limited vs pulled vs physical
    L += ["## 4. Pegged parameters: limited by the range, by physics, or pulled from the a priori value", "",
          "Per parameter and side, share of arm-c and arm-m sets pegged there, and why: `physical` = the bound is a "
          "physical limit (slope, Klf, Kn at 0 or 1; b at 1), `range` = the a priori value is itself beyond that "
          "bound, `pulled` = the a priori value is inside the range and calibration pushed to the bound.", ""]
    recs = []
    for _, r in cm.iterrows():
        if r.pegged_class:
            for item in r.pegged_class.split(";"):
                p, side, why = item.split(":")
                recs.append((r.arm, r.flagged, p, side, why))
    pg = pd.DataFrame(recs, columns=["arm", "flagged", "param", "side", "why"])
    n_arm = cm.groupby("arm").size()
    rows = []
    for (p, side), sub in pg.groupby(["param", "side"]):
        row = {"param": f"{p} {side} ({space[p][0] if side == 'lo' else space[p][1]:g})"}
        for arm in ["c", "m"]:
            row[f"share {arm}"] = (sub.arm == arm).sum() / n_arm[arm]
        row["share flagged (c)"] = (sub[(sub.arm == 'c')].flagged.mean()) if (sub.arm == 'c').any() else np.nan
        for why in ["physical", "range", "pulled"]:
            row[why] = (sub.why == why).mean()
        rows.append(row)
    t = pd.DataFrame(rows).set_index("param").sort_values("share c", ascending=False)
    L += [mdtable(t), "", "(`share flagged (c)`: of the arm-c sets pegged there, the share from flagged catchments; "
          f"{pct(cm[cm.arm == 'c'].flagged.mean())} of all arm-c sets are flagged.)", ""]
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------------------------- self-test
def selftest():
    """Hand-made rows: a clean loam, then one row per rule that breaks only that rule."""
    space = {"b": (1.0, 15.0, False), "satpsi": (0.01, 0.955, False), "satdk": (1e-7, 7.26e-4, True),
             "maxsmc": (0.16, 0.70, False), "refkdt": (0.1, 4.0, False), "slope": (0.0, 1.0, False),
             "max_gw_storage": (0.01, 0.25, False), "expon": (1.0, 8.0, False),
             "Cgw": (1.8e-6, 1.0e-2, True), "Klf": (0.0, 1.0, False), "Kn": (0.0, 1.0, False),
             "wltsmc": (0.010, 0.138, False), "alpha_fc": (0.1, 0.5, False)}
    base = dict(b=5.4, satpsi=0.478, satdk=6.95e-6, maxsmc=0.451, refkdt=2.0, slope=0.3,
                max_gw_storage=0.05, expon=3.0, Cgw=1e-4, Klf=0.1, Kn=0.1, wltsmc=0.05, alpha_fc=0.33)
    cases = {
        "clean": {},
        "domain": {"Kn": 1.5},
        "wlt_ge_sat": {"wltsmc": 0.30, "maxsmc": 0.30},
        # unreachable inside the X1.7 ranges at depth 2 m (needs alpha_fc < 0.1): silt-loam-like
        "fc_ge_sat": {"satpsi": 0.9, "alpha_fc": 0.06, "b": 1.5, "satdk": 7.2e-6, "maxsmc": 0.48},
        "texture": {"b": 14.0, "satdk": 5e-4},
        "fc_le_wilt": {"b": 2.5, "satpsi": 0.02, "satdk": 1.76e-4, "maxsmc": 0.395, "wltsmc": 0.10},
        "gw_fast": {"Cgw": 5e-3, "expon": 6.0, "max_gw_storage": 0.05},
        "pegged": {"refkdt": 4.0},
        # below every CH78 porosity: a storage choice under D3.8, so no texture flag
        "maxsmc_low": {"maxsmc": 0.20},
    }
    rows = {k: {**base, **v} for k, v in cases.items()}
    vals = pd.DataFrame.from_dict(rows, orient="index").rename_axis("cat_id")
    apri = pd.DataFrame.from_dict({k: {**base, "depth": 2.0} for k in cases}, orient="index").rename_axis("cat_id")
    r = check(vals, apri, space)
    expect = {"domain": "imp_domain", "wlt_ge_sat": "imp_wlt_ge_sat", "fc_ge_sat": "imp_fc_ge_sat",
              "texture": "impl_texture", "fc_le_wilt": "impl_fc_le_wilt", "gw_fast": "impl_gw_fast"}
    rule_cols = list(expect.values())
    ok = True
    for case in cases:
        fired = [c for c in rule_cols if bool(r.loc[case, c])]
        want = [expect[case]] if case in expect else []
        if case == "wlt_ge_sat":   # fc < saturation <= wilting point: implies fc_le_wilt
            want = ["imp_wlt_ge_sat", "impl_fc_le_wilt"]
        good = fired == want
        if case == "pegged":
            good = good and r.loc[case, "pegged"] == "refkdt:hi" and r.loc[case, "pegged_class"] == "refkdt:hi:pulled"
        if case == "maxsmc_low":
            good = good and bool(r.loc[case, "maxsmc_below_porosity"]) and r.loc[case, "texture_nearest"] == "loam"
        if case == "clean":
            good = good and r.loc[case, "n_pegged"] == 0 and r.loc[case, "texture_nearest"] == "loam"
        print(f"{'ok  ' if good else 'FAIL'} {case:11s} fired={fired} pegged={r.loc[case, 'pegged']!r} "
              f"fc_vol={r.loc[case, 'fc_vol']:.3f} gw_ratio={r.loc[case, 'gw_full_flux_ratio']:.2f} "
              f"nearest={r.loc[case, 'texture_nearest']}")
        ok &= good
    # .ini parsing with unit brackets
    ini = parse_ini("soil_params.satdk=3.38e-06[m s-1]\n# c\nCgw=0.005[m h-1]\nalpha_fc=0.33\n")
    good = ini == {"soil_params.satdk": 3.38e-06, "Cgw": 0.005, "alpha_fc": 0.33}
    print(f"{'ok  ' if good else 'FAIL'} parse_ini {ini}")
    ok &= good
    # half-drain time vs a brute-force integration
    cgw, a, smax = 1e-4, 3.0, 0.05
    s, t = smax, 0.0
    while s > smax / 2:
        s -= cgw * math.expm1(a * s / smax) * 0.01
        t += 0.01
    th = float(gw_half_time_h(cgw, a, smax))
    good = abs(th - t) / t < 1e-3
    print(f"{'ok  ' if good else 'FAIL'} gw_half_h analytic {th:.2f} h vs Euler {t:.2f} h")
    ok &= good
    print("selftest", "passed" if ok else "FAILED")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--params", required=True)
    c.add_argument("--meta", required=True)
    c.add_argument("--space", required=True)
    c.add_argument("--peg-tol", type=float, default=0.01)
    c.add_argument("--out")
    x = sub.add_parser("x17")
    x.add_argument("--root", required=True, help="checkout holding runs/x17, runs/bundles, config/x17")
    x.add_argument("--out", default="results/q313_param_checks")
    x.add_argument("--peg-tol", type=float, default=0.01)
    x.add_argument("--space", help="ranges TOML (default <root>/config/x17/x17.toml)")
    sub.add_parser("selftest")
    for sp in (c, x):
        sp.add_argument("--texture-maxsmc", action="store_true",
                        help="first-pass texture rule: judge maxsmc as porosity (off by D3.8)")
    a = ap.parse_args()
    global MAXSMC_IN_TEXTURE
    MAXSMC_IN_TEXTURE = getattr(a, "texture_maxsmc", False)
    if a.cmd == "selftest":
        return selftest()
    if a.cmd == "check":
        apri, _ = load_apriori(a.meta)
        r = check(read_best_params(a.params), apri, load_space(a.space), a.peg_tol)
        if a.out:
            r.to_csv(a.out, float_format="%.6g")
        else:
            cols = ["any_impossible", "any_implausible", "impl_texture", "impl_fc_le_wilt", "impl_gw_fast", "pegged"]
            print(r[cols].to_string())
        return 0
    df = run_x17(a.root, a.out, a.peg_tol, a.space)
    print(f"{df.groupby(['arm', 'seed', 'gage']).ngroups} run folders, {len(df)} parameter sets -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
