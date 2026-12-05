"""report: runs/<name>/summary.md and summary.json from the steps' records."""

import json
import time

from .. import ui
from ..engine import repo_rev
from ..pipeline import Run

ORDER = ["prep", "targets", "qa", "baseline", "snow", "bundle", "screen", "calibrate", "evaluate"]


def report(run: Run):
    st = run.state["steps"]
    ev = st.get("evaluate", {}).get("eval", {})
    cl = json.loads((run.dir / "classify.json").read_text()) if (run.dir / "classify.json").exists() else {}
    summary = {
        "gage": run.gid, "run": run.name, "finished": time.strftime("%Y-%m-%d %H:%M"), "repo": repo_rev(),
        "engine": run.engine.describe(), "targets": run.targets, "class": cl.get("class"),
        "steps": {k: {"status": st[k]["status"], "seconds": st[k]["seconds"], "summary": st[k].get("summary", "")}
                  for k in ORDER if k in st},
        "selected_params": st.get("screen", {}).get("selected"),
        "eval": ev,
    }
    (run.dir / "summary.json").write_text(json.dumps(summary, indent=1))
    md = [f"# {run.gid}: {run.name}", "",
          f"- finished {summary['finished']}, repo {summary['repo']}, engine {summary['engine']}",
          f"- class {cl.get('class', '?')}, targets {run.targets}", "", "## Steps", ""]
    md += [f"- **{k}** ({ui.fmt_s(v['seconds'])}, {v['status']}): {v['summary']}" for k, v in summary["steps"].items()]
    if ev:
        cm = ev["catchment_kge_median"]
        md += ["", "## Scores (median over catchments that pass target QA)", "",
               *([f"- catchment nMAE vs NWM, held-out (lower is better): {ev['catchment_nmae_median']['valid_baseline']} -> "
                  f"{ev['catchment_nmae_median']['valid_calibrated']}"] if "catchment_nmae_median" in ev else []),
               f"- catchment KGE vs NWM, held-out: {cm['valid_baseline']} -> {cm['valid_calibrated']}",
               f"- catchment KGE vs NWM, calibration years: {cm['calib_baseline']} -> {cm['calib_calibrated']}",
               f"- CFE ET / NWM ET, held-out: {ev['et_ratio_valid_median']}",
               f"- basin total vs NWM, daily, held-out: {ev['basin_daily_kge_vs_nwm_valid']}"]
        for k in ("usgs_daily_kge_valid", "usgs_monthly_kge_valid", "usgs_daily_kge_calib"):
            if k in ev:
                md.append(f"- {k.replace('_', ' ')}: {ev[k]}")
        md.append(f"- kernel vs model held-out KGE difference (median): {ev['kernel_vs_model_kge_diff_median']}")
    (run.dir / "summary.md").write_text("\n".join(md) + "\n")
    return "done", f"{run.dir / 'summary.md'}", {}


def final_lines(run: Run, times: dict, total: float) -> list:
    parts = " ".join(f"{k} {ui.fmt_s(times[k])}" for k in ORDER if k in times)
    steps_total = sum(times.values())
    resumed = f" (this session {ui.fmt_s(total)})" if steps_total - total > 5 else ""
    lines = [f"{run.gid} done in {ui.fmt_s(steps_total)}{resumed} | {parts}"]
    ev = run.state["steps"].get("evaluate", {}).get("eval")
    if ev:
        cm = ev["catchment_kge_median"]
        s = f"  held-out KGE vs NWM {cm['valid_calibrated']:.2f} (calibration {cm['calib_calibrated']:.2f})"
        if "catchment_nmae_median" in ev:
            s = f"  held-out nMAE vs NWM {ev['catchment_nmae_median']['valid_calibrated']:.2f}," + s[2:]
        if "usgs_daily_kge_valid" in ev:
            u = ev["usgs_daily_kge_valid"]
            s += f" | outlet vs USGS {u['calibrated']:.2f} daily (NWM {u['nwm']:.2f})"
        lines.append(s)
    return lines
