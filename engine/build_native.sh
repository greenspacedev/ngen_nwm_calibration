#!/bin/bash
# Build the native model engine for ngencal (no Docker): bmi-driver, Noah-OWP-Modular and CFE, from the
# same source commits as the Docker engine (awiciroh/ngiab v2.1.0 + bmi-driver f64-output).
#
# usage: engine/build_native.sh [--engine DIR] [--work DIR]
#   --engine  where the engine is installed (default ~/.ngencal/engine, where ngencal looks for it)
#   --work    toolchain environment, sources and build folders (default ~/.ngencal/engine-build)
#
# Needs: git, curl and a C compiler (macOS: the Xcode command line tools, xcode-select --install;
# Linux: gcc, e.g. apt install build-essential). The Fortran compiler, Rust and the libraries come
# from conda-forge into --work/env, with micromamba, mamba or conda if installed, else a standalone
# micromamba downloaded into --work. Nothing is installed system-wide. Takes 1-10 minutes and ~2 GB
# under --work. The engine links to libraries in --work/env, so keep that folder.
#
# Result: <engine>/bin/bmi-driver, <engine>/lib/lib{cfebmi,surfacebmi,iso_c_bmi}.<dylib|so>,
# <engine>/datasets/static/{MPTABLE,GENPARM,SOILPARM}.TBL. Then: uv run ngencal doctor.
set -euo pipefail

# Source pins. ngen: the commit the awiciroh/ngiab v2.1.0 image was built from (/ngen/ngen_url); its
# extern/ folders hold the CMake files for CFE, Noah-OWP-Modular and iso_c_fortran_bmi, and its
# submodules pin the model commits below.
NGEN_REPO=https://github.com/CIROH-UA/ngen
NGEN_COMMIT=aebd1ee3a310794d7ab19ac085298d10e00bc5bd
CFE_REPO=https://github.com/NOAA-OWP/cfe
CFE_COMMIT=a349a953ef239ae7470a8365cf614283d7e6ca80
NOAH_REPO=https://github.com/NOAA-OWP/noah-owp-modular
NOAH_COMMIT=f80bd283ae1f982491e86761af9c06e21655bf43
BMI_DRIVER_REPO=https://github.com/greenspacedev/bmi-driver
BMI_DRIVER_COMMIT=86d6b46ccc7c53d7d3bcdd0ad500debd7079ef76  # branch f64-output
# hdf5 2.x is rejected by the hdf5-metno-sys crate that bmi-driver uses
CONDA_PKGS=(cmake make pkg-config gfortran "hdf5=1.14" libnetcdf sqlite libclang rust)

ENGINE=$HOME/.ngencal/engine
WORK=$HOME/.ngencal/engine-build
while [ $# -gt 0 ]; do
  case $1 in
    --engine) ENGINE=$2; shift 2 ;;
    --work) WORK=$2; shift 2 ;;
    -h|--help) awk 'NR > 1 && !/^#/ {exit} NR > 1' "$0"; exit 0 ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done
ENGINE=$(mkdir -p "$(dirname "$ENGINE")" && cd "$(dirname "$ENGINE")" && pwd)/$(basename "$ENGINE")
mkdir -p "$WORK"; WORK=$(cd "$WORK" && pwd)
if [ -e "$ENGINE" ] && [ -n "$(ls -A "$ENGINE" 2>/dev/null)" ]; then
  echo "$ENGINE already exists; move it away or pass --engine <new folder>" >&2; exit 1
fi
ENV=$WORK/env; SRC=$WORK/src; BUILD=$WORK/build
LOG=$WORK/build.log; : > "$LOG"
step() { echo "== $*" | tee -a "$LOG"; }
run() { "$@" >> "$LOG" 2>&1 || { echo "failed: $* (see $LOG)" >&2; tail -20 "$LOG" >&2; exit 1; }; }

CC_ARGS=()
case $(uname -s) in
  Darwin) EXT=dylib; ORIGIN='@loader_path'; CC_ARGS=(-DCMAKE_C_COMPILER=/usr/bin/clang)
          xcode-select -p > /dev/null 2>&1 || { echo "install the Xcode command line tools first: xcode-select --install" >&2; exit 1; } ;;
  Linux)  EXT=so; ORIGIN='$ORIGIN'
          command -v cc > /dev/null || { echo "needs a C compiler: e.g. apt install build-essential" >&2; exit 1; } ;;
  *) echo "unsupported OS $(uname -s)" >&2; exit 1 ;;
esac

# 1. toolchain
if [ ! -x "$ENV/bin/gfortran" ] || [ ! -x "$ENV/bin/cargo" ]; then
  step "toolchain: conda-forge environment in $ENV"
  if command -v micromamba > /dev/null; then CONDA=(micromamba create -y -p "$ENV" -c conda-forge)
  elif command -v mamba > /dev/null; then CONDA=(mamba create -y -p "$ENV" -c conda-forge)
  elif command -v conda > /dev/null; then CONDA=(conda create -y -p "$ENV" -c conda-forge --override-channels)
  else  # none installed: a standalone micromamba binary in --work, used only by this script
    MM=$WORK/micromamba/bin/micromamba
    if [ ! -x "$MM" ]; then
      case "$(uname -s)-$(uname -m)" in
        Linux-x86_64) PLAT=linux-64 ;; Linux-aarch64) PLAT=linux-aarch64 ;;
        Darwin-arm64) PLAT=osx-arm64 ;; Darwin-x86_64) PLAT=osx-64 ;;
        *) echo "no micromamba build for $(uname -s)-$(uname -m); install conda or mamba" >&2; exit 1 ;;
      esac
      step "toolchain: downloading micromamba ($PLAT) into $WORK/micromamba"
      mkdir -p "$WORK/micromamba"
      curl -fsSL "https://micro.mamba.pm/api/micromamba/$PLAT/latest" | tar -xj -C "$WORK/micromamba" bin/micromamba
    fi
    export MAMBA_ROOT_PREFIX=$WORK/micromamba
    CONDA=("$MM" create -y -p "$ENV" -c conda-forge)
  fi
  run "${CONDA[@]}" "${CONDA_PKGS[@]}"
fi
export PATH="$ENV/bin:$PATH"

# 2. sources at the pinned commits
fetch() {  # fetch <repo> <commit> <dir>: one commit, no history
  if [ "$(git -C "$3" rev-parse HEAD 2>/dev/null)" = "$2" ]; then return; fi
  rm -rf "$3"; mkdir -p "$3"
  run git -C "$3" init -q
  run git -C "$3" fetch -q --depth 1 "$1" "$2"
  run git -C "$3" -c advice.detachedHead=false checkout -q FETCH_HEAD
}
step "sources: ngen extern CMake files, CFE, Noah-OWP-Modular, bmi-driver"
if [ "$(git -C "$SRC/ngen" rev-parse HEAD 2>/dev/null)" != "$NGEN_COMMIT" ]; then
  rm -rf "$SRC/ngen"; mkdir -p "$SRC/ngen"
  run git -C "$SRC/ngen" init -q
  run git -C "$SRC/ngen" sparse-checkout set --no-cone /extern/cfe/ /extern/noah-owp-modular/ /extern/iso_c_fortran_bmi/
  run git -C "$SRC/ngen" fetch -q --depth 1 --filter=blob:none "$NGEN_REPO" "$NGEN_COMMIT"
  run git -C "$SRC/ngen" -c advice.detachedHead=false checkout -q FETCH_HEAD
fi
X=$SRC/ngen/extern
fetch "$CFE_REPO" "$CFE_COMMIT" "$X/cfe/cfe"
fetch "$NOAH_REPO" "$NOAH_COMMIT" "$X/noah-owp-modular/noah-owp-modular"
fetch "$BMI_DRIVER_REPO" "$BMI_DRIVER_COMMIT" "$SRC/bmi-driver"

# Noah's register_bmi is bind(C) but private to its module; gfortran >= 12 then doesn't export it, and
# bmi-driver can't load the model. Make it public (same guard as the procedure itself).
F=$X/noah-owp-modular/noah-owp-modular/bmi/bmi_noahowp.f90
if ! grep -q "public :: register_bmi" "$F"; then
  perl -0pi -e 's/(\n  public :: bmi_noahowp\n)/$1#ifdef NGEN_ACTIVE\n  public :: register_bmi\n#endif\n/' "$F"
  grep -q "public :: register_bmi" "$F" || { echo "Noah patch did not apply to $F" >&2; exit 1; }
fi

# 3. model libraries. -ffp-contract=off: no fused multiply-add, which compilers on Apple silicon use by
# default; with it, Noah's results drift far from the Docker (x86) engine's (up to ~50% of peak flow in
# a 5-year run). Without it they match to ~1e-5 KGE. The libraries find each other next to themselves
# (rpath $ORIGIN) and the compiler runtime in the environment.
RPATH="$ORIGIN;$ENV/lib"
COMMON=(-DCMAKE_INSTALL_PREFIX="$ENGINE" -DCMAKE_INSTALL_RPATH="$RPATH" -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON)
rm -rf "$BUILD/noah" "$BUILD/cfe"
step "build: Noah-OWP-Modular + iso_c_fortran_bmi"
run cmake -S "$X/noah-owp-modular" -B "$BUILD/noah" "${COMMON[@]}" -DNGEN_IS_MAIN_PROJECT=ON \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_Fortran_COMPILER="$ENV/bin/gfortran" -DCMAKE_Fortran_FLAGS=-ffp-contract=off
run cmake --build "$BUILD/noah" -j 8
run cmake --install "$BUILD/noah"
step "build: CFE"
run cmake -S "$X/cfe" -B "$BUILD/cfe" "${COMMON[@]}" ${CC_ARGS[@]+"${CC_ARGS[@]}"} -DCMAKE_C_FLAGS=-ffp-contract=off
run cmake --build "$BUILD/cfe" -j 8
run cmake --install "$BUILD/cfe"

# 4. bmi-driver (links NetCDF, HDF5 and SQLite from the environment)
step "build: bmi-driver"
(
  cd "$SRC/bmi-driver"
  export PKG_CONFIG_PATH="$ENV/lib/pkgconfig" HDF5_DIR="$ENV" NETCDF_DIR="$ENV" LIBCLANG_PATH="$ENV/lib"
  export RUSTFLAGS="-C link-arg=-Wl,-rpath,$ENV/lib" CARGO_TARGET_DIR="$BUILD/bmi-driver"
  run cargo build --release --locked
)
mkdir -p "$ENGINE/bin"
cp "$BUILD/bmi-driver/release/bmi-driver" "$ENGINE/bin/"

# 5. Noah's parameter tables (the image's /dmod/datasets/static holds the same files)
mkdir -p "$ENGINE/datasets/static"
cp "$X/noah-owp-modular/noah-owp-modular/parameters/"{MPTABLE,GENPARM,SOILPARM}.TBL "$ENGINE/datasets/static/"

for f in bin/bmi-driver lib/libcfebmi.$EXT lib/libsurfacebmi.$EXT lib/libiso_c_bmi.$EXT datasets/static/MPTABLE.TBL; do
  [ -e "$ENGINE/$f" ] || { echo "missing $ENGINE/$f after the build (see $LOG)" >&2; exit 1; }
done
step "done: $("$ENGINE/bin/bmi-driver" -V 2>&1 | head -1) in $ENGINE"
if [ "$ENGINE" != "$HOME/.ngencal/engine" ]; then
  echo "use it with: uv run ngencal setup --engine-from $ENGINE   (or set NGENCAL_ENGINE=$ENGINE)"
fi
echo "check with: uv run ngencal doctor"
