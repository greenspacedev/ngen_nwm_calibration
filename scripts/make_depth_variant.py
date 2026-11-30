"""Run 7: soil-depth variants. Copies a bundle (or an NGIAB basin's CFE .ini files) with
soil_params.depth set to a fixed value.

    python scripts/make_depth_variant.py bundle <src bundle> <out bundle> <depth_m>
    python scripts/make_depth_variant.py work <basin dir> <out work dir> <depth_m>
"""
import json, re, shutil, sys
from pathlib import Path

kind, src, out, depth = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), float(sys.argv[4])
sub = lambda t: re.sub(r"soil_params\.depth=[^\[\n]*", f"soil_params.depth={depth!r}", t)  # noqa: E731
if out.exists():
    shutil.rmtree(out)
if kind == "bundle":
    out.mkdir(parents=True)
    m = json.loads((src / "meta.json").read_text())
    for c in m["catchments"]:
        c["ini"] = sub(c["ini"])
    m["variant"] = f"depth{depth}"
    (out / "meta.json").write_text(json.dumps(m, indent=1))
    for f in ("noah.f64", "series.f64"):
        (out / f).symlink_to((src / f).resolve())
else:
    shutil.copytree(src, out, ignore=shutil.ignore_patterns("raw_gridded_data.nc", "outputs"))
    for f in (out / "config" / "cat_config" / "CFE").glob("*.ini"):
        f.write_text(sub(f.read_text()))
print(out, "depth", depth)
