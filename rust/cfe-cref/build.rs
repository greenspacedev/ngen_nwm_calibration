//! Compiles NOAA-OWP CFE from `external/cfe` (the commit in the NGIAB image, a349a95) plus a
//! small BMI shim. Override the location with CFE_SRC=/path/to/cfe.
//! Flags: -O2, no -ffast-math, no -march: on x86-64 that means scalar SSE2 and no FMA, like the
//! image's libcfebmi.so (checked with objdump, see rust/validation/REFERENCE.md).
use std::path::PathBuf;

fn main() {
    let manifest = PathBuf::from(std::env::var("CARGO_MANIFEST_DIR").unwrap());
    let src = std::env::var("CFE_SRC")
        .map(PathBuf::from)
        .unwrap_or_else(|_| manifest.join("../../external/cfe"));
    let files = ["src/bmi_cfe.c", "src/cfe.c", "src/giuh.c", "src/conceptual_reservoir.c", "src/nash_cascade.c"];
    for f in files {
        let p = src.join(f);
        assert!(p.exists(), "{} not found; set CFE_SRC to a checkout of NOAA-OWP/cfe a349a95", p.display());
        println!("cargo:rerun-if-changed={}", p.display());
    }
    println!("cargo:rerun-if-changed=shim.c");
    println!("cargo:rerun-if-env-changed=CFE_SRC");
    cc::Build::new()
        .files(files.iter().map(|f| src.join(f)))
        .file("shim.c")
        .include(src.join("include"))
        .define("BMI_ACTIVE", None)
        // route the C printf calls (e.g. the per-step groundwater WARNING) to a counter in shim.c
        .define("printf", "cref_printf")
        .flag("-U_FORTIFY_SOURCE")
        .opt_level(2)
        .flag_if_supported("-ffp-contract=off")
        .warnings(false)
        .compile("cfe_c");
    println!("cargo:rustc-link-lib=m");
}
