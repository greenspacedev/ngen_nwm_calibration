//! CFE state, initialization (`init_soil_reservoir`) and the time step (`cfe()` in cfe.c),
//! including the input arithmetic of bmi-driver and CFE's BMI `Update`.
//!
//! Every expression keeps the C's operand order; comments give the C source line. Where C does
//! something that looks wrong, the port does the same and says so.

use crate::config::{CfeConfig, Partitioning};
use crate::params::Params;

/// bmi-driver's QINSUR [m/s] -> CFE precipitation [mm h-1] factor: `(1/1) / (0.001/3600)`,
/// computed at run time in bmi-driver's `units.rs`, which is 3600000.0000000005, not 3.6e6.
pub const QINSUR_TO_MM_PER_H: f64 = 1.0 / (0.001 / 3600.0);

/// CFE's `time_step_size` (an `int` in C, 3600) as the double it is promoted to.
const TIME_STEP_S: f64 = 3600.0;
/// `#define STANDARD_ATMOSPHERIC_PRESSURE_PASCALS 101325` (int, promoted)
const ATM_PA: f64 = 101325.0;
/// `#define WATER_SPECIFIC_WEIGHT 9810` (int, promoted)
const WATER_SPECIFIC_WEIGHT: f64 = 9810.0;

/// Options that deliberately differ from C CFE. Defaults reproduce C exactly.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Options {
    /// C CFE sets the initial groundwater storage to `gw_storage * max_gw_storage` with the
    /// `.ini` value of `max_gw_storage`; `set_value("max_gw_storage")` doesn't rescale it
    /// (bmi_cfe.c:2233 tests the name "storage_max_m"). `true` uses the calibrated maximum.
    pub fix_gw_init: bool,
}

/// Xinanjiang parameters as the time step uses them.
#[derive(Clone, Copy, Debug, PartialEq)]
struct Xaj {
    a: f64,
    b: f64,
    x: f64,
    urban_decimal_fraction: f64,
}

/// `Xinanjiang_partitioning_scheme` (cfe.c:427), line by line. Returns
/// (`infiltration_excess_m`, `infiltration_depth_m`). As in C:
/// - water input below 1e-8 m returns (0, 0), so that water leaves the mass balance;
/// - impervious runoff is counted in the excess *and* subtracted from the pervious water before
///   the infiltration is computed, so with `urban_decimal_fraction > 0` the impervious runoff is
///   missing from `excess + infil` (water lost);
/// - tension and free water are clipped to their maxima (cfe.c:510, "could cause massbal err.").
#[inline]
fn xinanjiang(
    water_input_depth_m: f64,
    field_capacity_m: f64,
    max_soil_moisture_storage_m: f64,
    column_total_soil_water_m: f64,
    parms: &Xaj,
    ice_fraction_xinanjiang: f64,
) -> (f64, f64) {
    if water_input_depth_m < 1.0e-08 {
        return (0.0, 0.0);
    }
    let mut tension_water_m;
    let mut free_water_m = 0.0;
    if column_total_soil_water_m - field_capacity_m > 0.0 {
        free_water_m = column_total_soil_water_m - field_capacity_m;
        tension_water_m = field_capacity_m;
    } else {
        tension_water_m = column_total_soil_water_m;
    }
    let max_tension_water_m = field_capacity_m;
    let max_free_water_m = max_soil_moisture_storage_m - field_capacity_m;
    if tension_water_m > max_tension_water_m {
        tension_water_m = max_tension_water_m;
    }
    if free_water_m > max_free_water_m {
        free_water_m = max_free_water_m;
    }
    let impervious_fraction =
        (parms.urban_decimal_fraction * 0.95) + ((1.0 - parms.urban_decimal_fraction) * ice_fraction_xinanjiang);
    let impervious_runoff_m = impervious_fraction * water_input_depth_m;
    let water_input_pervious_fraction_m = water_input_depth_m - impervious_runoff_m;
    if max_free_water_m <= 0.0 || max_tension_water_m <= 0.0 {
        let mut excess = water_input_pervious_fraction_m;
        excess += impervious_runoff_m;
        return (excess, 0.0);
    }
    let (a, b, ex) = (parms.a, parms.b, parms.x);
    let w = tension_water_m;
    let wmax = max_tension_water_m;
    let f_over_f = if (w / wmax) <= (0.5 - a) {
        (0.5 - a).powf(1.0 - b) * (w / wmax).powf(b) // Eqn. 2a in Jayawardena & Zhou
    } else {
        1.0 - (0.5 + a).powf(1.0 - b) * (1.0 - w / wmax).powf(b) // Eqn. 2b
    };
    let r = water_input_pervious_fraction_m * f_over_f;
    let s = free_water_m;
    let smax = max_free_water_m;
    let excess = r * (1.0 - (1.0 - (s / smax)).powf(ex)) + impervious_runoff_m;
    let infil = water_input_pervious_fraction_m - excess;
    (excess, infil)
}

/// C's `min` macro (cfe.c:4): `a < b ? a : b` (differs from `f64::min` for NaN and ±0).
#[inline(always)]
fn cmin(a: f64, b: f64) -> f64 {
    if a < b {
        a
    } else {
        b
    }
}

/// Outputs of one step, by CFE BMI output name.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct StepOut {
    /// `Q_OUT` [m per step]: direct + Nash lateral + groundwater
    pub q_out: f64,
    /// `ACTUAL_ET` [m per step]
    pub actual_et: f64,
    /// `POTENTIAL_ET` [m per step]
    pub potential_et: f64,
    /// `SOIL_STORAGE` [m]
    pub soil_storage: f64,
    /// `GW_STORAGE` [m]
    pub gw_storage: f64,
    /// `SOIL_STORAGE_CHANGE` [m]: from the start of the step to after the lateral flux
    pub soil_storage_change: f64,
    /// `RAIN_RATE` [m per step]: the water input before ET from rainfall
    pub rain_rate: f64,
    /// `INFILTRATION_EXCESS` [m]
    pub infiltration_excess: f64,
    /// `DIRECT_RUNOFF` = `GIUH_RUNOFF` [m]
    pub direct_runoff: f64,
    /// `NASH_LATERAL_RUNOFF` [m]
    pub nash_lateral_runoff: f64,
    /// `DEEP_GW_TO_CHANNEL_FLUX` [m]
    pub deep_gw_to_channel_flux: f64,
    /// `SOIL_TO_GW_FLUX` [m]
    pub soil_to_gw_flux: f64,
    /// `NWM_PONDED_DEPTH` [m]: water left in the GIUH queue
    pub nwm_ponded_depth: f64,
}

/// CFE BMI output names, in the order [`StepOut::get`] knows them.
pub const OUTPUT_NAMES: [&str; 14] = [
    "Q_OUT",
    "ACTUAL_ET",
    "POTENTIAL_ET",
    "SOIL_STORAGE",
    "GW_STORAGE",
    "SOIL_STORAGE_CHANGE",
    "RAIN_RATE",
    "INFILTRATION_EXCESS",
    "DIRECT_RUNOFF",
    "GIUH_RUNOFF",
    "NASH_LATERAL_RUNOFF",
    "DEEP_GW_TO_CHANNEL_FLUX",
    "SOIL_TO_GW_FLUX",
    "NWM_PONDED_DEPTH",
];

impl StepOut {
    /// Value by CFE BMI output name.
    pub fn get(&self, name: &str) -> Option<f64> {
        Some(match name {
            "Q_OUT" => self.q_out,
            "ACTUAL_ET" => self.actual_et,
            "POTENTIAL_ET" => self.potential_et,
            "SOIL_STORAGE" => self.soil_storage,
            "GW_STORAGE" => self.gw_storage,
            "SOIL_STORAGE_CHANGE" => self.soil_storage_change,
            "RAIN_RATE" => self.rain_rate,
            "INFILTRATION_EXCESS" => self.infiltration_excess,
            "DIRECT_RUNOFF" | "GIUH_RUNOFF" => self.direct_runoff,
            "NASH_LATERAL_RUNOFF" => self.nash_lateral_runoff,
            "DEEP_GW_TO_CHANNEL_FLUX" => self.deep_gw_to_channel_flux,
            "SOIL_TO_GW_FLUX" => self.soil_to_gw_flux,
            "NWM_PONDED_DEPTH" => self.nwm_ponded_depth,
            _ => return None,
        })
    }
}

/// CFE's mass-balance accumulators (`struct massbal`), all in metres, updated as in cfe.c.
/// Unlike C (which records `volstart` before `set_value` resets the soil storage), the start
/// volumes here are the storages the run actually starts from.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct MassBalance {
    pub volstart: f64,
    pub volin: f64,
    pub volout: f64,
    pub vol_runoff: f64,
    pub vol_infilt: f64,
    pub vol_to_soil: f64,
    pub vol_to_gw: f64,
    pub vol_soil_to_gw: f64,
    pub vol_soil_to_lat_flow: f64,
    pub vol_from_gw: f64,
    pub vol_out_surface: f64,
    pub vol_in_nash: f64,
    pub vol_out_nash: f64,
    pub vol_et_from_soil: f64,
    pub vol_et_from_rain: f64,
    pub vol_et_to_atm: f64,
    pub vol_soil_start: f64,
    pub vol_in_gw_start: f64,
}

/// How often the capping branches of `cfe()` fired (C prints a warning for the first).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Counters {
    /// Groundwater outflow larger than storage, capped (cfe.c:243, C prints a WARNING).
    pub gw_flux_capped: u64,
    /// Infiltration larger than the soil deficit (cfe.c:161).
    pub soil_infil_capped: u64,
    /// Previous step's percolation larger than the soil deficit (cfe.c:189). It sets infiltration
    /// to the deficit and adds the difference to runoff, which creates water, but it needs the
    /// soil to have ended the previous step above its maximum, which Schaake can't produce from a
    /// valid start (soil_storage <= 1); at most a rounding-level event.
    pub soil_perc_deficit: u64,
    /// Percolation larger than the groundwater deficit, capped (cfe.c:219).
    pub gw_perc_capped: u64,
}

/// One catchment's CFE.
#[derive(Clone, Debug)]
pub struct Cfe {
    // --- derived parameters (init_soil_reservoir etc.)
    depth: f64,
    smcmax: f64,
    wilting_point_m: f64,
    soil_max: f64,
    soil_coeff_primary: f64,
    soil_coeff_secondary: f64,
    soil_threshold: f64, // primary and secondary thresholds are equal (bmi_cfe.c:3206)
    soil_exp_primary: f64,
    soil_exp_secondary: f64,
    schaake_const: f64,
    /// Some(..) for Xinanjiang partitioning, None for Schaake
    xaj: Option<Xaj>,
    gw_max: f64,
    gw_coeff: f64,
    gw_expon: f64,
    k_nash: f64,
    pet_multiplier: f64,
    giuh: Vec<f64>,
    // --- state
    soil: f64,
    gw: f64,
    /// `flux_perc_m` from the previous step (read at cfe.c:189)
    flux_perc: f64,
    nash: Vec<f64>,
    queue: Vec<f64>,
    pub massbal: MassBalance,
    pub counters: Counters,
}

impl Cfe {
    pub fn new(cfg: &CfeConfig, p: &Params, opt: Options) -> Cfe {
        let mut m = Cfe {
            depth: 0.0,
            smcmax: 0.0,
            wilting_point_m: 0.0,
            soil_max: 0.0,
            soil_coeff_primary: 0.0,
            soil_coeff_secondary: 0.0,
            soil_threshold: 0.0,
            soil_exp_primary: 0.0,
            soil_exp_secondary: 0.0,
            schaake_const: 0.0,
            xaj: None,
            gw_max: 0.0,
            gw_coeff: 0.0,
            gw_expon: 0.0,
            k_nash: 0.0,
            pet_multiplier: 1.0,
            giuh: Vec::with_capacity(cfg.giuh_ordinates.len()),
            soil: 0.0,
            gw: 0.0,
            flux_perc: 0.0,
            nash: Vec::with_capacity(cfg.nash_storage_init.len()),
            queue: Vec::with_capacity(cfg.giuh_ordinates.len() + 1),
            massbal: MassBalance::default(),
            counters: Counters::default(),
        };
        m.reset(cfg, p, opt);
        m
    }

    /// Re-initialize for a new parameter set without reallocating (same `cfg` shape).
    pub fn reset(&mut self, cfg: &CfeConfig, p: &Params, opt: Options) {
        let d = cfg.depth;
        // init_soil_reservoir (bmi_cfe.c:3163), run by Initialize and again by set_value of any
        // soil parameter; it recomputes everything from the current values, so applying all
        // overrides first and computing once gives the same numbers.
        let omega = p.alpha_fc * ATM_PA / WATER_SPECIFIC_WEIGHT - 0.5;
        let lower_lim = omega.powf(1.0 - 1.0 / p.b) / (1.0 - 1.0 / p.b);
        let upper_lim = (omega + d).powf(1.0 - 1.0 / p.b) / (1.0 - 1.0 / p.b);
        self.wilting_point_m = p.wltsmc * d;
        self.soil_max = p.maxsmc * d;
        self.soil_coeff_primary = p.satdk * p.slope * TIME_STEP_S;
        self.soil_threshold = p.maxsmc * (1.0 / p.satpsi).powf(-1.0 / p.b) * (upper_lim - lower_lim);
        self.soil_coeff_secondary = p.klf;
        let soil_frac = if cfg.soil_storage_frac < 0.0 { 0.0 } else { cfg.soil_storage_frac };
        self.soil = soil_frac * p.maxsmc * d;
        self.soil_exp_primary = cfg.soil_expon_primary;
        self.soil_exp_secondary = cfg.soil_expon_secondary;
        self.depth = d;
        self.smcmax = p.maxsmc;

        // bmi_cfe.c:1198 / 2229
        self.schaake_const = p.refkdt * p.satdk / 0.000002;
        // Xinanjiang: a/b/x are BMI-settable (bmi_cfe.c:1971), urban_decimal_fraction is .ini only
        self.xaj = match cfg.partitioning {
            Partitioning::Schaake => None,
            Partitioning::Xinanjiang { urban_decimal_fraction, .. } => {
                Some(Xaj { a: p.xaj_a, b: p.xaj_b, x: p.xaj_x, urban_decimal_fraction })
            }
        };

        // groundwater: Cgw, expon, max_gw_storage are plain copies; the initial storage was
        // computed when the .ini was read (the max_gw_storage quirk)
        self.gw_max = p.max_gw_storage;
        self.gw_coeff = p.cgw;
        self.gw_expon = p.expon;
        self.gw = if opt.fix_gw_init {
            cfg.gw_storage_frac * p.max_gw_storage
        } else {
            cfg.gw_storage_init_m
        };

        self.k_nash = p.kn;
        self.pet_multiplier = p.pet_multiplier;
        // the .ini ordinates, stretched by giuh_scale (X2.10; copied unchanged at 1.0)
        crate::giuh::scale_ordinates(&cfg.giuh_ordinates, p.giuh_scale, &mut self.giuh);
        self.nash.clear();
        self.nash.extend_from_slice(&cfg.nash_storage_init);
        self.queue.clear();
        self.queue.resize(self.giuh.len() + 1, 0.0);
        self.flux_perc = 0.0; // bmi_cfe.c:1398

        self.massbal = MassBalance {
            volstart: 0.0 + self.gw + self.soil,
            vol_in_gw_start: self.gw,
            vol_soil_start: self.soil,
            ..MassBalance::default()
        };
        self.counters = Counters::default();
    }

    pub fn soil_storage(&self) -> f64 {
        self.soil
    }
    pub fn gw_storage(&self) -> f64 {
        self.gw
    }
    pub fn nash_storage(&self) -> &[f64] {
        &self.nash
    }
    /// GIUH queue contents (surface water still to arrive).
    pub fn giuh_queue(&self) -> &[f64] {
        &self.queue[..self.giuh.len()]
    }
    pub fn soil_threshold(&self) -> f64 {
        self.soil_threshold
    }
    pub fn soil_max(&self) -> f64 {
        self.soil_max
    }
    pub fn wilting_point(&self) -> f64 {
        self.wilting_point_m
    }
    pub fn gw_max(&self) -> f64 {
        self.gw_max
    }

    /// One hourly step from Noah's outputs: `qinsur` [m/s] (water reaching the soil surface) and
    /// `evapotrans` [m/s] (PET in NGIAB's Noah "PET mode"). Applies bmi-driver's unit conversion and
    /// CFE's `Update` arithmetic, then `cfe()`.
    #[inline]
    pub fn step(&mut self, qinsur: f64, evapotrans: f64) -> StepOut {
        // bmi-driver: value * scale + offset (offset 0.0; kept: it turns -0.0 into +0.0)
        let precip_mm_per_h = qinsur * QINSUR_TO_MM_PER_H + 0.0;
        // bmi_cfe.c:1551 Update: mm/h -> m per 1-h step (time_step_fraction 1.0 multiply omitted:
        // x * 1.0 == x for every x)
        let rain_input = precip_mm_per_h / 1000.0;
        self.massbal.volin += rain_input;
        // PET multiplier, as bmi-driver >= 7dd77ad applies `input_scale:` (folded into the
        // conversion: in * factor + 0.0, and skipped when the factor is exactly 1.0)
        let pet_m_per_s = if self.pet_multiplier == 1.0 {
            evapotrans
        } else {
            evapotrans * self.pet_multiplier + 0.0
        };
        self.cfe(rain_input, pet_m_per_s)
    }

    /// cfe.c:9 `cfe()`, for Schaake or Xinanjiang + GIUH, no SFT, no root-zone AET.
    // Some stores are dead, as in the C (Schaake sets excess, then recomputes it).
    #[allow(unused_assignments)]
    #[inline]
    fn cfe(&mut self, rain_input: f64, pet_m_per_s: f64) -> StepOut {
        let mb = &mut self.massbal;
        let storage_temp_m = self.soil; // cfe.c:66

        // cfe.c:72-73
        let potential_et = pet_m_per_s * TIME_STEP_S;
        let mut reduced_pet = pet_m_per_s * TIME_STEP_S;

        // ET from rainfall (cfe.c:75, et_from_rainfall cfe.c:579). `rain` is cfe()'s local copy
        // of the input; RAIN_RATE reports the input before this.
        let mut rain = rain_input;
        let mut aet_rain = 0.0;
        if rain > 0.0 {
            if rain > 0.0 {
                if rain > potential_et {
                    aet_rain = potential_et;
                    rain -= aet_rain;
                } else {
                    aet_rain = rain;
                    rain = 0.0;
                }
                reduced_pet = potential_et - aet_rain;
            }
        }
        mb.vol_et_from_rain += aet_rain;
        mb.vol_et_to_atm += aet_rain;
        mb.volout += aet_rain;

        // ET from the surface retention depth: only with Nash surface runoff (cfe.c:88)
        let aet_retention = 0.0;

        // ET from soil (cfe.c:101, et_from_soil cfe.c:629, non-root-zone branch)
        let mut aet_soil = 0.0;
        if self.soil > self.wilting_point_m {
            aet_soil = 0.0;
            if reduced_pet > 0.0 {
                if self.soil >= self.soil_threshold {
                    aet_soil = cmin(reduced_pet, self.soil);
                } else if self.soil > self.wilting_point_m && self.soil < self.soil_threshold {
                    let budyko_numerator = self.soil - self.wilting_point_m;
                    let budyko_denominator = self.soil_threshold - self.wilting_point_m;
                    let budyko = budyko_numerator / budyko_denominator;
                    aet_soil = cmin(budyko * reduced_pet, self.soil);
                }
                self.soil -= aet_soil;
                // reduced_pet is not read again in this configuration (cfe.c:690)
            }
        }
        mb.vol_et_from_soil += aet_soil;
        mb.vol_et_to_atm += aet_soil;
        mb.volout += aet_soil;

        // cfe.c:110
        let actual_et = aet_rain + aet_retention + aet_soil;

        // cfe.c:115
        let mut deficit = self.smcmax * self.depth - self.soil;

        // Schaake partitioning (cfe.c:119, Schaake_partitioning_scheme cfe.c:313)
        let mut excess;
        let mut infil;
        if 0.0 < rain && self.xaj.is_some() {
            // Xinanjiang (cfe.c:131): C first zeroes ice_fraction_xinanjiang when SFT is uncoupled
            let x = self.xaj.as_ref().unwrap();
            (excess, infil) = xinanjiang(rain, self.soil_threshold, self.soil_max, self.soil, x, 0.0);
        } else if 0.0 < rain {
            let water = rain;
            if 0.0 < water {
                if 0.0 > deficit {
                    excess = water;
                    infil = 0.0;
                } else {
                    let timestep_d = (TIME_STEP_S / 3600.0) / 24.0; // timestep_h / 24.0
                    let parenthetical = 1.0 - (-self.schaake_const * timestep_d).exp();
                    let ic = deficit * parenthetical;
                    let px = water;
                    infil = px * (ic / (px + ic));
                    if 0.0 < (water - infil) {
                        excess = water - infil;
                    } else {
                        excess = 0.0;
                    }
                    infil = water - excess;
                }
            } else {
                excess = 0.0;
                infil = 0.0;
            }
            // frozen-soil factor is 1.0 (ice fraction 0): factor * infil == infil
            excess = water - infil;
        } else {
            excess = 0.0;
            infil = 0.0;
        }

        // cfe.c:161: infiltration that doesn't fit goes back to runoff
        if deficit < infil {
            excess += infil - deficit;
            infil = deficit;
            self.soil = self.soil_max;
            deficit = 0.0;
            self.counters.soil_infil_capped += 1;
        }

        mb.vol_runoff += excess;
        mb.vol_infilt += infil;

        // cfe.c:189: the *previous* step's percolation compared with the deficit (as in C)
        if self.flux_perc > deficit {
            let diff = self.flux_perc - deficit;
            infil = deficit;
            mb.vol_runoff += diff;
            mb.vol_infilt -= diff;
            excess += diff;
            // C also sets the deficit to 0 here; it is not read again in this configuration
            self.counters.soil_perc_deficit += 1;
        }

        mb.vol_to_soil += infil;
        self.soil += infil;

        // soil reservoir fluxes (conceptual_reservoir_flux_calc, two outlets, cfe.c:208)
        let mut primary = 0.0;
        let above = self.soil - self.soil_threshold;
        if above > 0.0 {
            primary = self.soil_coeff_primary
                * (above / (self.soil_max - self.soil_threshold)).powf(self.soil_exp_primary);
            if primary > above {
                primary = above;
            }
        }
        let mut secondary = 0.0;
        let above = self.soil - self.soil_threshold;
        if above > 0.0 {
            secondary = self.soil_coeff_secondary
                * (above / (self.soil_max - self.soil_threshold)).powf(self.soil_exp_secondary);
            if secondary > (above - primary) {
                secondary = above - primary;
            }
        }
        let mut flux_perc = primary;
        let flux_lat = secondary;

        // cfe.c:217
        let gw_deficit = self.gw_max - self.gw;
        if flux_perc > gw_deficit {
            let diff = flux_perc - gw_deficit;
            flux_perc = gw_deficit;
            mb.vol_runoff += diff;
            mb.vol_infilt -= diff;
            self.counters.gw_perc_capped += 1;
        }

        mb.vol_to_gw += flux_perc;
        mb.vol_soil_to_gw += flux_perc;

        self.gw += flux_perc;
        self.soil -= flux_perc;
        self.soil -= flux_lat;
        mb.vol_soil_to_lat_flow += flux_lat;
        mb.volout = mb.volout + flux_lat;

        let soil_storage_change = self.soil - storage_temp_m;

        // groundwater: exponential reservoir (conceptual_reservoir.c:43)
        let exp_term = (self.gw_expon * self.gw / self.gw_max).exp();
        let mut gw_flux = self.gw_coeff * (exp_term - 1.0);
        if gw_flux > self.gw {
            gw_flux = self.gw;
            self.counters.gw_flux_capped += 1; // C: printf("WARNING: Groundwater flux larger than storage")
        }
        mb.vol_from_gw += gw_flux;
        self.gw -= gw_flux;

        // GIUH convolution (giuh.c)
        let n = self.giuh.len();
        self.queue[n] = 0.0;
        for i in 0..n {
            self.queue[i] += self.giuh[i] * excess;
        }
        let direct = self.queue[0];
        for i in 1..=n {
            self.queue[i - 1] = self.queue[i];
        }

        mb.vol_out_surface += direct;
        mb.volout += direct;
        mb.volout += gw_flux;

        // subsurface Nash cascade (nash_cascade.c:9)
        let mut q_prev = 0.0;
        for i in 0..self.nash.len() {
            let q = self.k_nash * self.nash[i];
            self.nash[i] -= q;
            if i == 0 {
                self.nash[i] += flux_lat;
            } else {
                self.nash[i] += q_prev;
            }
            q_prev = q;
        }
        let nash_out = q_prev;
        mb.vol_in_nash += flux_lat;
        mb.vol_out_nash += nash_out;

        let q_out = direct + nash_out + gw_flux;
        self.flux_perc = flux_perc;

        // bmi_cfe.c:1568 Update: ponded depth = what is left in the GIUH queue
        let mut ponded = 0.0;
        for i in 0..n {
            ponded += self.queue[i];
        }

        StepOut {
            q_out,
            actual_et,
            potential_et,
            soil_storage: self.soil,
            gw_storage: self.gw,
            soil_storage_change,
            rain_rate: rain_input,
            infiltration_excess: excess,
            direct_runoff: direct,
            nash_lateral_runoff: nash_out,
            deep_gw_to_channel_flux: gw_flux,
            soil_to_gw_flux: flux_perc,
            nwm_ponded_depth: ponded,
        }
    }

    /// Mass-balance residuals as in `mass_balance_check` (bmi_cfe.c:3284), metres:
    /// (global, precipitation partitioning, GIUH surface, soil, Nash, groundwater).
    pub fn residuals(&self) -> [f64; 6] {
        let mb = &self.massbal;
        let volend = self.soil + self.gw;
        let mut surface_end = 0.0;
        for v in self.giuh_queue() {
            surface_end += *v;
        }
        let mut nash_end = 0.0;
        for v in &self.nash {
            nash_end += *v;
        }
        let global = mb.volstart + mb.volin - mb.volout - volend - surface_end;
        let precip = mb.volin - mb.vol_runoff - mb.vol_infilt - mb.vol_et_from_rain;
        let surface = mb.vol_runoff - mb.vol_out_surface - surface_end;
        let soil = mb.vol_soil_start + mb.vol_infilt
            - mb.vol_soil_to_lat_flow
            - self.soil
            - mb.vol_to_gw
            - mb.vol_et_from_soil;
        let nash = mb.vol_in_nash - mb.vol_out_nash - nash_end;
        let gw = mb.vol_in_gw_start + mb.vol_to_gw - mb.vol_from_gw - self.gw;
        [global, precip, surface, soil, nash, gw]
    }
}
