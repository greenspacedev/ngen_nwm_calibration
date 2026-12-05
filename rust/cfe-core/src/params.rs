//! The calibratable parameters, by their CFE BMI names (`set_value` names used in
//! realization `model_params` and in calibrate.py's `[params.CFE]`).

use crate::config::{CfeConfig, Partitioning, XAJ_DEFAULT_A, XAJ_DEFAULT_B, XAJ_DEFAULT_X};
use std::fmt;

/// One calibratable parameter. `PetMultiplier` and `GiuhScale` are not in C CFE: the first scales
/// the PET input (Noah EVAPOTRANS) before CFE uses it, the second stretches the GIUH time axis
/// ([`crate::giuh`], X2.10); at 1.0 each leaves the model exactly C CFE.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Param {
    B,
    Satpsi,
    Satdk,
    Maxsmc,
    Refkdt,
    Slope,
    MaxGwStorage,
    Expon,
    Cgw,
    Klf,
    Kn,
    Wltsmc,
    AlphaFc,
    PetMultiplier,
    GiuhScale,
    /// `a_Xinanjiang_inflection_point_parameter` (Xinanjiang only)
    XajA,
    /// `b_Xinanjiang_shape_parameter` (Xinanjiang only)
    XajB,
    /// `x_Xinanjiang_shape_parameter` (Xinanjiang only)
    XajX,
}

impl Param {
    pub const ALL: [Param; 18] = [
        Param::B,
        Param::Satpsi,
        Param::Satdk,
        Param::Maxsmc,
        Param::Refkdt,
        Param::Slope,
        Param::MaxGwStorage,
        Param::Expon,
        Param::Cgw,
        Param::Klf,
        Param::Kn,
        Param::Wltsmc,
        Param::AlphaFc,
        Param::PetMultiplier,
        Param::GiuhScale,
        Param::XajA,
        Param::XajB,
        Param::XajX,
    ];

    /// The CFE BMI name (`pet_multiplier` and `giuh_scale` for the extra parameters).
    pub fn name(self) -> &'static str {
        match self {
            Param::B => "b",
            Param::Satpsi => "satpsi",
            Param::Satdk => "satdk",
            Param::Maxsmc => "maxsmc",
            Param::Refkdt => "refkdt",
            Param::Slope => "slope",
            Param::MaxGwStorage => "max_gw_storage",
            Param::Expon => "expon",
            Param::Cgw => "Cgw",
            Param::Klf => "Klf",
            Param::Kn => "Kn",
            Param::Wltsmc => "wltsmc",
            Param::AlphaFc => "alpha_fc",
            Param::PetMultiplier => "pet_multiplier",
            Param::GiuhScale => "giuh_scale",
            Param::XajA => "a_Xinanjiang_inflection_point_parameter",
            Param::XajB => "b_Xinanjiang_shape_parameter",
            Param::XajX => "x_Xinanjiang_shape_parameter",
        }
    }

    /// Whether the parameter changes the model under this partitioning scheme: `refkdt` is read
    /// only by Schaake (bmi_cfe.c:1198), the three Xinanjiang shape parameters only by Xinanjiang.
    pub fn used_by(self, scheme: &Partitioning) -> bool {
        match self {
            Param::Refkdt => matches!(scheme, Partitioning::Schaake),
            Param::XajA | Param::XajB | Param::XajX => matches!(scheme, Partitioning::Xinanjiang { .. }),
            _ => true,
        }
    }

    pub fn from_name(name: &str) -> Result<Param, UnknownParam> {
        Param::ALL
            .into_iter()
            .find(|p| p.name() == name)
            .ok_or_else(|| UnknownParam(name.to_string()))
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct UnknownParam(pub String);

impl fmt::Display for UnknownParam {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "unknown CFE parameter '{}'", self.0)
    }
}

impl std::error::Error for UnknownParam {}

/// Parameter values. Start from [`Params::from_config`] (the `.ini` values, i.e. what C CFE has
/// after `Initialize`), then override like `set_value` does.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Params {
    pub b: f64,
    pub satpsi: f64,
    pub satdk: f64,
    pub maxsmc: f64,
    pub refkdt: f64,
    pub slope: f64,
    pub max_gw_storage: f64,
    pub expon: f64,
    pub cgw: f64,
    pub klf: f64,
    pub kn: f64,
    pub wltsmc: f64,
    pub alpha_fc: f64,
    pub pet_multiplier: f64,
    /// GIUH time scale (1.0 = the .ini ordinates)
    pub giuh_scale: f64,
    /// Xinanjiang shape parameters; from the `.ini` when it is Xinanjiang, otherwise the
    /// `XAJ_DEFAULT_*` template values (unused by Schaake)
    pub xaj_a: f64,
    pub xaj_b: f64,
    pub xaj_x: f64,
}

impl Params {
    pub fn from_config(c: &CfeConfig) -> Params {
        let (xaj_a, xaj_b, xaj_x) = match c.partitioning {
            Partitioning::Xinanjiang { a, b, x, .. } => (a, b, x),
            Partitioning::Schaake => (XAJ_DEFAULT_A, XAJ_DEFAULT_B, XAJ_DEFAULT_X),
        };
        Params {
            b: c.b,
            satpsi: c.satpsi,
            satdk: c.satdk,
            maxsmc: c.smcmax,
            refkdt: c.refkdt,
            slope: c.slop,
            max_gw_storage: c.max_gw_storage,
            expon: c.gw_expon,
            cgw: c.cgw,
            klf: c.k_lf,
            kn: c.k_nash,
            wltsmc: c.wltsmc,
            alpha_fc: c.alpha_fc,
            pet_multiplier: 1.0,
            giuh_scale: 1.0,
            xaj_a,
            xaj_b,
            xaj_x,
        }
    }

    pub fn get_param(&self, p: Param) -> f64 {
        match p {
            Param::B => self.b,
            Param::Satpsi => self.satpsi,
            Param::Satdk => self.satdk,
            Param::Maxsmc => self.maxsmc,
            Param::Refkdt => self.refkdt,
            Param::Slope => self.slope,
            Param::MaxGwStorage => self.max_gw_storage,
            Param::Expon => self.expon,
            Param::Cgw => self.cgw,
            Param::Klf => self.klf,
            Param::Kn => self.kn,
            Param::Wltsmc => self.wltsmc,
            Param::AlphaFc => self.alpha_fc,
            Param::PetMultiplier => self.pet_multiplier,
            Param::GiuhScale => self.giuh_scale,
            Param::XajA => self.xaj_a,
            Param::XajB => self.xaj_b,
            Param::XajX => self.xaj_x,
        }
    }

    pub fn set_param(&mut self, p: Param, v: f64) {
        let slot = match p {
            Param::B => &mut self.b,
            Param::Satpsi => &mut self.satpsi,
            Param::Satdk => &mut self.satdk,
            Param::Maxsmc => &mut self.maxsmc,
            Param::Refkdt => &mut self.refkdt,
            Param::Slope => &mut self.slope,
            Param::MaxGwStorage => &mut self.max_gw_storage,
            Param::Expon => &mut self.expon,
            Param::Cgw => &mut self.cgw,
            Param::Klf => &mut self.klf,
            Param::Kn => &mut self.kn,
            Param::Wltsmc => &mut self.wltsmc,
            Param::AlphaFc => &mut self.alpha_fc,
            Param::PetMultiplier => &mut self.pet_multiplier,
            Param::GiuhScale => &mut self.giuh_scale,
            Param::XajA => &mut self.xaj_a,
            Param::XajB => &mut self.xaj_b,
            Param::XajX => &mut self.xaj_x,
        };
        *slot = v;
    }

    /// Set by BMI name.
    pub fn set(&mut self, name: &str, v: f64) -> Result<(), UnknownParam> {
        self.set_param(Param::from_name(name)?, v);
        Ok(())
    }

    pub fn get(&self, name: &str) -> Result<f64, UnknownParam> {
        Ok(self.get_param(Param::from_name(name)?))
    }
}
