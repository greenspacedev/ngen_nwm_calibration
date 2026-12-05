//! CFE `.ini` configuration, read the way `read_init_config_cfe` (bmi_cfe.c:428) reads it.
//!
//! Supported: `surface_water_partitioning_scheme=Schaake` (what NGIAB uses) or `=Xinanjiang`
//! (X2.9), `surface_runoff_scheme=GIUH`, no root-zone AET, no soil-freeze-thaw coupling. Anything
//! else is rejected rather than silently run with the wrong physics.

use std::fmt;
use std::path::Path;

/// Everything CFE reads from a catchment's `.ini`, plus the one quantity it computes while
/// reading (`gw_storage_init_m`).
#[derive(Clone, Debug, PartialEq)]
pub struct CfeConfig {
    /// `soil_params.depth` / `soil_params.D` [m]
    pub depth: f64,
    /// `soil_params.b` / `soil_params.bb`
    pub b: f64,
    /// `soil_params.satdk` [m s-1]
    pub satdk: f64,
    /// `soil_params.satpsi` [m]
    pub satpsi: f64,
    /// `soil_params.slop` / `soil_params.slope`
    pub slop: f64,
    /// `soil_params.smcmax` / `soil_params.maxsmc`
    pub smcmax: f64,
    /// `soil_params.wltsmc`
    pub wltsmc: f64,
    /// `soil_params.expon` (soil reservoir primary-outlet exponent; default 1.0)
    pub soil_expon_primary: f64,
    /// `soil_params.expon_secondary` (default 1.0)
    pub soil_expon_secondary: f64,
    /// `max_gw_storage` [m]
    pub max_gw_storage: f64,
    /// `Cgw` [m h-1]
    pub cgw: f64,
    /// `expon` (groundwater reservoir exponent)
    pub gw_expon: f64,
    /// `gw_storage` (initial groundwater storage as a fraction of `max_gw_storage`)
    pub gw_storage_frac: f64,
    /// `gw_storage * max_gw_storage` as computed when CFE reads the `gw_storage` line, with the
    /// `max_gw_storage` read so far. `set_value("max_gw_storage")` does not change it (the
    /// "max_gw_storage quirk", see [`crate::Options::fix_gw_init`]).
    pub gw_storage_init_m: f64,
    /// `alpha_fc` / `soil_params.alpha_fc`
    pub alpha_fc: f64,
    /// `soil_storage` (initial soil storage as a fraction of `smcmax * depth`)
    pub soil_storage_frac: f64,
    /// `K_nash_subsurface` / `K_nash`
    pub k_nash: f64,
    /// `K_lf`
    pub k_lf: f64,
    /// `refkdt` / `soil_params.refkdt` (default 3.0)
    pub refkdt: f64,
    /// Initial storage of each subsurface Nash reservoir (length = number of reservoirs).
    pub nash_storage_init: Vec<f64>,
    /// GIUH ordinates.
    pub giuh_ordinates: Vec<f64>,
    /// `surface_water_partitioning_scheme`, with the Xinanjiang keys when it is Xinanjiang.
    pub partitioning: Partitioning,
}

/// The surface water partitioning scheme (C `surface_water_partition_type`, cfe.h:132).
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Partitioning {
    Schaake,
    /// `Xinanjiang_partitioning_scheme` (cfe.c:427). The four keys are required by C when the
    /// scheme is Xinanjiang (bmi_cfe.c:1053) and are only read on lines *after* the scheme line
    /// (bmi_cfe.c:877).
    Xinanjiang {
        /// `a_Xinanjiang_inflection_point_parameter`
        a: f64,
        /// `b_Xinanjiang_shape_parameter`
        b: f64,
        /// `x_Xinanjiang_shape_parameter`
        x: f64,
        /// `urban_decimal_fraction` (not settable through BMI in C; the .ini value is used)
        urban_decimal_fraction: f64,
    },
}

/// Template values for the three Xinanjiang shape parameters when a `.ini` has none (a Schaake
/// `.ini`). C CFE has no defaults (it refuses a Xinanjiang `.ini` without them); these are the values
/// of the X2.4 run 7 pilot `.ini` files (`basins/gage-*_xaj`, e.g. cat-2869189.ini), also used to
/// turn a Schaake `.ini` into a Xinanjiang one (`scripts/experiments/X2.9/xaj.py`).
pub const XAJ_DEFAULT_A: f64 = -0.2;
pub const XAJ_DEFAULT_B: f64 = 0.2;
pub const XAJ_DEFAULT_X: f64 = 0.2;
/// `urban_decimal_fraction` default (the CFE example configs and the pilot use 0.0; the
/// hydrofabric `.ini` has no urban fraction).
pub const XAJ_DEFAULT_URBAN: f64 = 0.0;

#[derive(Debug, Clone, PartialEq)]
pub enum ConfigError {
    Missing(&'static str),
    Unsupported(String),
    Io(String),
}

impl fmt::Display for ConfigError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ConfigError::Missing(k) => write!(f, "CFE config: required key '{k}' not found"),
            ConfigError::Unsupported(s) => write!(f, "CFE config: unsupported option: {s}"),
            ConfigError::Io(s) => write!(f, "CFE config: {s}"),
        }
    }
}

impl std::error::Error for ConfigError {}

/// Maximum number of subsurface Nash reservoirs: C's `nash_cascade_subsurface` uses a static
/// `Q[MAX_NUM_NASH_CASCADE]` (3), so more would be undefined behaviour in the reference.
pub const MAX_NASH: usize = 3;

/// C `strtod(s, NULL)`: skip leading whitespace, parse the longest numeric prefix, 0.0 if none.
/// (Decimal forms only; `inf`/`nan`/hex never appear in NGIAB configs.) Rust's float parsing is
/// correctly rounded, as glibc's `strtod` is, so the values are identical.
pub fn strtod(s: &str) -> f64 {
    let t = s.trim_start_matches([' ', '\t', '\n', '\r', '\x0b', '\x0c']);
    let b = t.as_bytes();
    let mut i = 0;
    if i < b.len() && (b[i] == b'+' || b[i] == b'-') {
        i += 1;
    }
    let mut digits = 0;
    while i < b.len() && b[i].is_ascii_digit() {
        i += 1;
        digits += 1;
    }
    if i < b.len() && b[i] == b'.' {
        i += 1;
        while i < b.len() && b[i].is_ascii_digit() {
            i += 1;
            digits += 1;
        }
    }
    if digits == 0 {
        return 0.0;
    }
    let mantissa_end = i;
    if i < b.len() && (b[i] == b'e' || b[i] == b'E') {
        let mut j = i + 1;
        if j < b.len() && (b[j] == b'+' || b[j] == b'-') {
            j += 1;
        }
        let exp_start = j;
        while j < b.len() && b[j].is_ascii_digit() {
            j += 1;
        }
        if j > exp_start {
            i = j;
        }
    }
    let num = &t[..i];
    num.parse::<f64>()
        .or_else(|_| t[..mantissa_end].parse::<f64>())
        .unwrap_or(0.0)
}

/// C `strtol(s, NULL, 10)` for small non-negative counts.
fn strtol(s: &str) -> i64 {
    let t = s.trim_start();
    let end = t
        .char_indices()
        .find(|&(i, c)| !(c.is_ascii_digit() || (i == 0 && (c == '-' || c == '+'))))
        .map(|(i, _)| i)
        .unwrap_or(t.len());
    t[..end].parse().unwrap_or(0)
}

/// `strsep` over "," then `strtod` on each token, as CFE parses array values.
fn parse_list(s: &str) -> Vec<f64> {
    s.split(',').map(strtod).collect()
}

fn is_true(v: &str) -> bool {
    v == "true" || v == "True" || v == "1"
}

impl CfeConfig {
    pub fn from_file(path: impl AsRef<Path>) -> Result<Self, ConfigError> {
        let p = path.as_ref();
        let text = std::fs::read_to_string(p)
            .map_err(|e| ConfigError::Io(format!("{}: {e}", p.display())))?;
        Self::parse(&text)
    }

    /// Parse `.ini` text. Each line is `key=value[units]`: the key is everything before the first
    /// `=`, the value everything after it up to the first `[` (CFE's `strsep` calls).
    pub fn parse(text: &str) -> Result<Self, ConfigError> {
        let mut depth = None;
        let mut b = None;
        let mut satdk = None;
        let mut satpsi = None;
        let mut slop = None;
        let mut smcmax = None;
        let mut wltsmc = None;
        let mut soil_expon_primary = None;
        let mut soil_expon_secondary = None;
        let mut max_gw_storage: Option<f64> = None;
        let mut cgw = None;
        let mut gw_expon = None;
        let mut gw_storage: Option<(f64, f64)> = None; // (fraction, fraction * max read so far)
        let mut alpha_fc = None;
        let mut soil_storage = None;
        let mut k_nash = None;
        let mut k_lf = None;
        let mut refkdt = 3.0;
        let mut n_nash: i64 = 2;
        let mut nash_storage: Option<String> = None;
        let mut giuh: Option<String> = None;
        let mut scheme_set = false;
        // C keeps the scheme in the model struct while reading, so the Xinanjiang keys count only on
        // lines after a Xinanjiang scheme line (bmi_cfe.c:877)
        let mut xinanjiang = false;
        let (mut xa, mut xb, mut xx, mut xurban) = (None, None, None, None);

        for raw in text.split('\n') {
            let line = raw; // fgets + strsep(&p, "\n") keeps everything but the newline
            let Some((key, rest)) = line.split_once('=') else { continue };
            let value = match rest.split_once('[') {
                Some((v, _)) => v,
                None => rest,
            };
            match key {
                "soil_params.refkdt" | "refkdt" => refkdt = strtod(value),
                "soil_params.D" | "soil_params.depth" => depth = Some(strtod(value)),
                "soil_params.bb" | "soil_params.b" => b = Some(strtod(value)),
                "soil_params.satdk" => satdk = Some(strtod(value)),
                "soil_params.satpsi" => satpsi = Some(strtod(value)),
                "soil_params.slope" | "soil_params.slop" => slop = Some(strtod(value)),
                "soil_params.smcmax" | "soil_params.maxsmc" => smcmax = Some(strtod(value)),
                "soil_params.wltsmc" => wltsmc = Some(strtod(value)),
                "soil_params.expon" => soil_expon_primary = Some(strtod(value)),
                "soil_params.expon_secondary" => soil_expon_secondary = Some(strtod(value)),
                "max_gw_storage" => max_gw_storage = Some(strtod(value)),
                "Cgw" => cgw = Some(strtod(value)),
                "expon" => gw_expon = Some(strtod(value)),
                "gw_storage" => {
                    let f = strtod(value);
                    // C: storage_m = gw_storage * storage_max_m, with the max read so far. The
                    // struct comes from malloc (not zeroed), so a gw_storage line before
                    // max_gw_storage would read garbage in C; refuse it.
                    let Some(m) = max_gw_storage else {
                        return Err(ConfigError::Unsupported(
                            "gw_storage before max_gw_storage (undefined in C CFE)".into(),
                        ));
                    };
                    gw_storage = Some((f, f * m));
                }
                "soil_params.alpha_fc" | "alpha_fc" => alpha_fc = Some(strtod(value)),
                "soil_storage" => soil_storage = Some(strtod(value)),
                "N_nash_subsurface" => n_nash = strtol(value),
                "K_nash_subsurface" | "K_nash" => k_nash = Some(strtod(value)),
                "K_lf" => k_lf = Some(strtod(value)),
                "nash_storage_subsurface" => nash_storage = Some(value.to_string()),
                "giuh_ordinates" => giuh = Some(value.to_string()),
                "is_aet_rootzone" if is_true(value) => {
                    return Err(ConfigError::Unsupported("is_aet_rootzone".into()))
                }
                "is_sft_coupled" if is_true(value) => {
                    return Err(ConfigError::Unsupported("is_sft_coupled".into()))
                }
                "surface_runoff_scheme" => {
                    if !(value == "GIUH" || value == "giuh" || value == "1") {
                        return Err(ConfigError::Unsupported(format!("surface_runoff_scheme={value}")));
                    }
                }
                "surface_water_partitioning_scheme" | "surface_partitioning_scheme" => {
                    if value == "Schaake" || value == "schaake" || value == "1" {
                        xinanjiang = false;
                    } else if value == "Xinanjiang" || value == "xinanjiang" || value == "2" {
                        xinanjiang = true;
                    } else {
                        // C leaves the scheme unset and exits at the first rainy step
                        return Err(ConfigError::Unsupported(format!(
                            "surface_water_partitioning_scheme={value}"
                        )));
                    }
                    scheme_set = true;
                }
                "a_Xinanjiang_inflection_point_parameter" if xinanjiang => xa = Some(strtod(value)),
                "b_Xinanjiang_shape_parameter" if xinanjiang => xb = Some(strtod(value)),
                "x_Xinanjiang_shape_parameter" if xinanjiang => xx = Some(strtod(value)),
                "urban_decimal_fraction" if xinanjiang => xurban = Some(strtod(value)),
                _ => {}
            }
        }

        if !scheme_set {
            return Err(ConfigError::Missing("surface_water_partitioning_scheme"));
        }
        let req = |v: Option<f64>, k: &'static str| v.ok_or(ConfigError::Missing(k));
        // bmi_cfe.c:1053: all four are required with Xinanjiang
        let partitioning = if xinanjiang {
            Partitioning::Xinanjiang {
                a: req(xa, "a_Xinanjiang_inflection_point_parameter")?,
                b: req(xb, "b_Xinanjiang_shape_parameter")?,
                x: req(xx, "x_Xinanjiang_shape_parameter")?,
                urban_decimal_fraction: req(xurban, "urban_decimal_fraction")?,
            }
        } else {
            Partitioning::Schaake
        };
        let giuh = giuh.ok_or(ConfigError::Missing("giuh_ordinates"))?;
        let giuh_ordinates = parse_list(&giuh);
        if giuh_ordinates.is_empty() {
            return Err(ConfigError::Missing("giuh_ordinates"));
        }
        // bmi_cfe.c:1302: two or more values set the count; fewer fall back to N zeros.
        let nash_storage_init = match nash_storage.as_deref().map(parse_list) {
            Some(v) if v.len() >= 2 => v,
            _ => vec![0.0; n_nash.max(0) as usize],
        };
        if nash_storage_init.is_empty() || nash_storage_init.len() > MAX_NASH {
            return Err(ConfigError::Unsupported(format!(
                "{} subsurface Nash reservoirs (C supports 1..={MAX_NASH})",
                nash_storage_init.len()
            )));
        }
        let (gw_storage_frac, gw_storage_init_m) =
            gw_storage.ok_or(ConfigError::Missing("gw_storage"))?;
        Ok(CfeConfig {
            depth: req(depth, "soil_params.depth")?,
            b: req(b, "soil_params.b")?,
            satdk: req(satdk, "soil_params.satdk")?,
            satpsi: req(satpsi, "soil_params.satpsi")?,
            slop: req(slop, "soil_params.slop")?,
            smcmax: req(smcmax, "soil_params.smcmax")?,
            wltsmc: req(wltsmc, "soil_params.wltsmc")?,
            soil_expon_primary: soil_expon_primary.unwrap_or(1.0),
            soil_expon_secondary: soil_expon_secondary.unwrap_or(1.0),
            max_gw_storage: req(max_gw_storage, "max_gw_storage")?,
            cgw: req(cgw, "Cgw")?,
            gw_expon: req(gw_expon, "expon")?,
            gw_storage_frac,
            gw_storage_init_m,
            alpha_fc: req(alpha_fc, "alpha_fc")?,
            soil_storage_frac: req(soil_storage, "soil_storage")?,
            k_nash: req(k_nash, "K_nash_subsurface")?,
            k_lf: req(k_lf, "K_lf")?,
            refkdt,
            nash_storage_init,
            giuh_ordinates,
            partitioning,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn strtod_like_c() {
        assert_eq!(strtod("2.0"), 2.0);
        assert_eq!(strtod(" 9.977458068692622e-07"), 9.977458068692622e-07);
        assert_eq!(strtod("0.33\r"), 0.33);
        assert_eq!(strtod("1e"), 1.0);
        assert_eq!(strtod("-.5x"), -0.5);
        assert_eq!(strtod("abc"), 0.0);
        assert_eq!(strtod(""), 0.0);
    }

    const MIN: &str = "surface_runoff_scheme=GIUH
soil_params.depth=2.0
soil_params.b=4.0
soil_params.satdk=1e-6
soil_params.satpsi=0.03
soil_params.slop=0.2
soil_params.smcmax=0.4
soil_params.wltsmc=0.05
max_gw_storage=0.1
Cgw=0.005
expon=2.0
gw_storage=0.05
alpha_fc=0.33
soil_storage=0.05
K_nash_subsurface=0.03
K_lf=0.01
giuh_ordinates=0.5,0.5
";

    #[test]
    fn xinanjiang_keys_after_scheme_line() {
        let ok = format!(
            "surface_water_partitioning_scheme=Xinanjiang\na_Xinanjiang_inflection_point_parameter=-0.1\n\
             b_Xinanjiang_shape_parameter=0.3[]\nx_Xinanjiang_shape_parameter=0.4\nurban_decimal_fraction=0.05\n{MIN}"
        );
        let c = CfeConfig::parse(&ok).unwrap();
        assert_eq!(c.partitioning, Partitioning::Xinanjiang { a: -0.1, b: 0.3, x: 0.4, urban_decimal_fraction: 0.05 });
        // keys before the scheme line are ignored by C, which then refuses the config
        let before = format!(
            "a_Xinanjiang_inflection_point_parameter=-0.1\nb_Xinanjiang_shape_parameter=0.3\n\
             x_Xinanjiang_shape_parameter=0.4\nurban_decimal_fraction=0.0\nsurface_water_partitioning_scheme=Xinanjiang\n{MIN}"
        );
        assert_eq!(CfeConfig::parse(&before), Err(ConfigError::Missing("a_Xinanjiang_inflection_point_parameter")));
        // urban_decimal_fraction is required
        let no_urban = format!(
            "surface_water_partitioning_scheme=2\na_Xinanjiang_inflection_point_parameter=-0.1\n\
             b_Xinanjiang_shape_parameter=0.3\nx_Xinanjiang_shape_parameter=0.4\n{MIN}"
        );
        assert_eq!(CfeConfig::parse(&no_urban), Err(ConfigError::Missing("urban_decimal_fraction")));
        // Schaake ignores the keys
        let sch = format!("surface_water_partitioning_scheme=Schaake\nb_Xinanjiang_shape_parameter=0.3\n{MIN}");
        assert_eq!(CfeConfig::parse(&sch).unwrap().partitioning, Partitioning::Schaake);
        let bad = format!("surface_water_partitioning_scheme=VIC\n{MIN}");
        assert!(matches!(CfeConfig::parse(&bad), Err(ConfigError::Unsupported(_))));
    }
}
