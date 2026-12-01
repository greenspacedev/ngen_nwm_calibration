"""The model engine (bmi-driver + Noah-OWP + CFE libraries), the Rust kernel and external tools.

Engine, in order of preference unless --engine says otherwise:
    native  $NGENCAL_ENGINE or ~/.ngencal/engine: bin/bmi-driver, lib/lib{cfebmi,surfacebmi}.*,
            datasets/static/ (macOS, or Linux without Docker). bmi-driver needs the f64-output
            branch of greenspacedev/bmi-driver (86d6b46 or later). engine/build_native.sh builds it.
    docker  the bmi-driver fork image (method [engine].bmi_driver_image), Linux with Docker.
"""

import importlib
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .paths import REPO, RUST, SCRIPTS

DEFAULT_NATIVE = Path("~/.ngencal/engine").expanduser()


@dataclass
class Engine:
    kind: str                 # "native" or "docker"
    root: Path | None = None  # native
    image: str | None = None  # docker

    def describe(self) -> str:
        return f"native ({self.root})" if self.kind == "native" else f"docker ({self.image})"

    def script_env(self) -> dict:
        """Environment for the repo's scripts (calibrate.py reads CAL_NATIVE_ENGINE at import)."""
        env = dict(os.environ)
        env.pop("CAL_NATIVE_ENGINE", None)
        if self.kind == "native":
            env["CAL_NATIVE_ENGINE"] = str(self.root)
        return env


def native_ok(root: Path) -> list:
    """Missing pieces of a native engine folder (empty list = complete)."""
    ext = ".dylib" if sys.platform == "darwin" else ".so"
    need = [root / "bin" / "bmi-driver", root / "lib" / f"libcfebmi{ext}", root / "lib" / f"libsurfacebmi{ext}",
            root / "datasets" / "static" / "MPTABLE.TBL"]
    return [str(p) for p in need if not p.exists()]


def docker_image_ok(image: str) -> bool:
    if not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode == 0


def find_engine(choice: str, docker_image: str) -> Engine:
    native_root = Path(os.environ.get("NGENCAL_ENGINE", DEFAULT_NATIVE)).expanduser()
    if choice in ("auto", "native") and native_root.exists() and not native_ok(native_root):
        return Engine("native", root=native_root.resolve())
    if choice == "native":
        missing = native_ok(native_root) if native_root.exists() else [str(native_root)]
        raise SystemExit(f"native engine incomplete: missing {', '.join(missing)} (see `ngencal doctor`)")
    if choice in ("auto", "docker") and docker_image_ok(docker_image):
        return Engine("docker", image=docker_image)
    raise SystemExit(f"no engine found: no complete native engine at {native_root} and no Docker image "
                     f"{docker_image} (see `ngencal doctor`)")


_C = None


def calib_lib(engine: Engine):
    """scripts/calibrate.py as a module, imported with the engine's environment."""
    global _C
    if _C is None:
        if engine.kind == "native":
            os.environ["CAL_NATIVE_ENGINE"] = str(engine.root)
        else:
            os.environ.pop("CAL_NATIVE_ENGINE", None)
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        _C = importlib.import_module("calibrate")
    return _C


def cfe_calib() -> Path | None:
    """The Rust kernel binary: $NGENCAL_CFE_CALIB, the repo's release build, or PATH."""
    for p in (os.environ.get("NGENCAL_CFE_CALIB"), RUST / "target" / "release" / "cfe-calib", shutil.which("cfe-calib")):
        if p and Path(p).exists():
            return Path(p)
    return None


ENGINE_TOOLCHAIN = Path("~/.ngencal/engine-build/env/bin").expanduser()  # engine/build_native.sh's toolchain


def build_cfe_calib(log: Path) -> Path:
    """Build the Rust kernel with cargo from PATH, else with the toolchain engine/build_native.sh installed."""
    env = dict(os.environ)
    cargo = shutil.which("cargo")
    if not cargo and (ENGINE_TOOLCHAIN / "cargo").exists():
        cargo = str(ENGINE_TOOLCHAIN / "cargo")
        env["PATH"] = f"{ENGINE_TOOLCHAIN}{os.pathsep}{env.get('PATH', '')}"
    if not cargo:
        raise SystemExit("cfe-calib isn't built and there's no cargo: run engine/build_native.sh (installs one), "
                         "install Rust (https://rustup.rs), or set NGENCAL_CFE_CALIB to a built binary")
    with open(log, "w") as lf:
        rc = subprocess.run([cargo, "build", "--release", "-p", "cfe-calib"], cwd=RUST, stdout=lf,
                            stderr=subprocess.STDOUT, env=env).returncode
    if rc != 0:
        raise SystemExit(f"building cfe-calib failed; see {log}")
    return RUST / "target" / "release" / "cfe-calib"


def prep_command(version: str) -> list:
    """ngiab-prep (ngiab_data_preprocess's `cli`): $NGENCAL_PREP_CMD, else run through uvx so
    nothing needs installing (the package needs Python <= 3.12)."""
    if os.environ.get("NGENCAL_PREP_CMD"):
        return os.environ["NGENCAL_PREP_CMD"].split()
    local = Path("~/.local/bin/uvx").expanduser()  # uv's own user install, preferred over a system copy
    uvx = str(local) if local.exists() else shutil.which("uvx")
    if not uvx:
        raise SystemExit("ngiab-prep needs uv (https://docs.astral.sh/uv/) or NGENCAL_PREP_CMD")
    return [uvx, "--python", "3.11", "--from", f"ngiab_data_preprocess=={version}", "cli"]


def python() -> list:
    """Interpreter for the repo's scripts: the one running ngencal (same dependencies)."""
    return [sys.executable, "-I"]


def repo_rev() -> str:
    try:
        return subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"], capture_output=True,
                              text=True).stdout.strip() or "unknown"
    except OSError:
        return "unknown"
