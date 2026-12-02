"""One-page PDF of the NSE-by-flow-regime tables (nse_regimes.py output).

usage: nse_pdf.py <nse folder>   ->  <nse folder>/nse_by_flow_regime.pdf
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from collect import CLASS_SHORT  # noqa: E402

COLS = [("nse", "NSE"), ("nse_high", "NSE high"), ("nse_low", "NSE low"), ("log_nse", "log NSE"),
        ("inv_nse", "inv. NSE"), ("bias_high", "bias high %"), ("bias_low", "bias low %")]


def cell(c, x):
    if pd.isna(x):
        return "–"
    if c.startswith("bias"):
        return f"{x:+.0f}".replace("-", "−")
    if x < -99:
        return "< −99"
    return f"{x:.2f}".replace("-", "−")


def table(r, w, step):
    s = r[(r.window == w) & (r.step == step)]
    order = [c for c in CLASS_SHORT if c in set(s.group)]
    t = s.groupby("group")[[c for c, _ in COLS]].median().reindex(order)
    n = s.groupby("group").size().reindex(order)
    rows = [(CLASS_SHORT[g], n[g], t.loc[g]) for g in order] + [("all", len(s), s[[c for c, _ in COLS]].median())]
    head = ", ".join(f"[*{h}*]" for h in ["class", "n"] + [h for _, h in COLS])
    body = []
    for i, (name, k, v) in enumerate(rows):
        cells = [f"[{'*' if name == 'all' else ''}{name}{'*' if name == 'all' else ''}]", f"[{k}]"] + \
                [f"[{cell(c, v[c])}]" for c, _ in COLS]
        body.append(", ".join(cells))
    title = f"{'Held-out WY2020–21' if w == 'valid' else 'Calibration WY2018–19'}, {step}"
    return f"""#block(breakable: false)[
#text(weight: "bold", size: 9.5pt)[{title}]
#v(-4pt)
#table(columns: (auto,) + (auto,) * 8, align: (left,) + (right,) * 8, stroke: none, inset: (x: 4pt, y: 2.6pt),
  table.hline(stroke: 0.6pt), {head}, table.hline(stroke: 0.4pt),
  {", ".join(body[:-1])}, table.hline(stroke: 0.3pt), {body[-1]}, table.hline(stroke: 0.6pt))
]"""


def main():
    d = Path(sys.argv[1])
    r = pd.read_csv(d / "nse_regimes_per_basin.csv", dtype={"gage": str})
    tabs = [table(r, w, s) for w in ("valid", "calib") for s in ("daily", "hourly")]
    typ = f"""#set page(paper: "us-letter", margin: (x: 0.6in, y: 0.55in))
#set text(font: ("Libertinus Serif", "New Computer Modern"), size: 9pt)
#set par(justify: true, leading: 0.5em)
#align(center, text(size: 13pt, weight: "bold")[NSE by flow regime: calibrated CFE vs. NWM])
#v(2pt)
Calibrated model (all 13 CFE parameters, best of 3 DDS searches × 500 iterations) against its target, NWM
Retrospective v3.0 catchment inflow, for {r.gage.nunique()} basins. Flows are basin totals: catchment
outflows summed without routing, for both the model and NWM. Values are medians over the basins in each
class. Regimes are defined on NWM's flow in each window: *high* = top 10% of time steps, *low* = bottom 30%.
#v(4pt)
{tabs[0]}
{tabs[1]}
{tabs[2]}
{tabs[3]}
#v(2pt)
#set text(size: 8pt)
*NSE*: Nash–Sutcliffe efficiency over all time steps (1 = perfect, 0 = no better than the mean).
*NSE high / low*: NSE within the regime, against that regime's own mean: does the model follow the ups and
downs within the high (or low) flows. Low-flow variance is very small, so *NSE low* is extremely negative even
for small volume errors (shown as "< −99" below −99); it is not a usable low-flow score.
*log NSE*: NSE of log(Q + ε), weights relative errors, so low flows count.
*inv. NSE*: NSE of 1/(Q + ε), dominated by the lowest flows (Pushpalatha et al. 2012, J. Hydrol. 420–421); ε = 1% of
mean NWM flow. *bias high / low*: volume error in the regime, Σ(model − NWM)/ΣNWM.
Calibration objective was KGE vs. NWM on WY2018–19 only; WY2020–21 is held out.
"""
    (d / "nse_by_flow_regime.typ").write_text(typ)
    import typst
    typst.compile(str(d / "nse_by_flow_regime.typ"), output=str(d / "nse_by_flow_regime.pdf"))
    print(d / "nse_by_flow_regime.pdf")


if __name__ == "__main__":
    main()
