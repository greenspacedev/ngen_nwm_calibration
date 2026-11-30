// DRAFT brief: NextGen calibrated to NWM Retrospective v3.0 across basin types.
// Built by scripts/brief/build.sh; every number in the text comes from facts.json or the table CSVs
// (generated from the sweep runs), never typed by hand. Will edits the wording.
#let f = json("facts.json")
#let classes = csv("tables_classes.csv")
#let basins = csv("tables_basins.csv")
#let fmt(x) = if x == none { "n/a" } else { str(calc.round(x, digits: 2)) }
#let names(xs) = if xs.len() == 0 { "none so far" } else { xs.join(", ") }

#set page(paper: "us-letter", margin: (x: 0.8in, y: 0.75in), numbering: "1")
#set text(font: ("Libertinus Serif", "New Computer Modern"), size: 10pt)
#set par(justify: true, leading: 0.55em)
#show heading.where(level: 1): set text(size: 11pt)
#show heading: set block(above: 1.0em, below: 0.5em)

#align(left)[
  #text(size: 14pt, weight: "bold")[Calibrating NextGen to the National Water Model across basin types]
  #v(-0.4em)
  #text(size: 9pt, fill: luma(90))[DRAFT · BYU Hydroinformatics · #datetime.today().display("[month repr:long] [day], [year]")]
]

= What we did

We calibrate NextGen's Noah-OWP-Modular and CFE, per hydrofabric catchment, so the model reproduces
NWM Retrospective v3.0 catchment inflow (surface runoff plus bucket outflow summed over each
catchment's NWM reaches). The automated pipeline screens parameters, calibrates Noah snow against NWM
SWE where needed, then calibrates CFE against NWM flow and ET (water years 2018--19), and scores the
held-out years 2020--21. We ran it on #f.n_scored basins (#f.n_catchments catchments): #f.n_camels from
CAMELS, sampled across climate classes, and #f.n_test earlier test basins. Classes come from NWM's own
water balance and snow.

= Results

#table(
  columns: classes.at(0).len(),
  align: (left,) + (center,) * (classes.at(0).len() - 1),
  stroke: (x, y) => if y == 0 { (bottom: 0.6pt) } else { none },
  inset: (x: 4pt, y: 3pt),
  ..classes.at(0).map(h => text(size: 8pt, weight: "bold", h)),
  ..classes.slice(1).flatten().map(c => text(size: 8.5pt, c)),
)
#text(size: 8pt, fill: luma(80))[KGE vs NWM: held-out WY2020--21, median over catchments passing target QA.
Mean-flow benchmark: KGE #sym.minus 0.41, the score of predicting the mean every hour (Knoben et al. 2019).
USGS columns: daily KGE at the gage of the unrouted basin sum.]

- *Skill tracks basin wetness.* Outside the arid groups (#f.non_arid.basins basins), calibration lifts
  the median held-out catchment KGE vs NWM from #fmt(f.non_arid.median_before) to
  #fmt(f.non_arid.median); #f.non_arid.beat_benchmark of #f.non_arid.basins beat the mean-flow
  benchmark and #f.non_arid.above_half reach 0.5. Across all basins, held-out KGE correlates with the
  log of NWM's runoff ratio (r = #fmt(f.corr_kge_vs_log_runoff)).
- *Arid and arid-like basins fail.* In #f.arid.basins arid or arid-like basins the held-out median is
  #fmt(f.arid.median) (range #fmt(f.arid.min) to #fmt(f.arid.max)); none reaches 0.5.
- *Two arid failure modes, both in the model.* Where NWM's inflow is mostly slow bucket flow
  (snowmelt-arid, e.g. Susie Ck NV), CFE can't hold water into dry years. Where it is mostly surface
  runoff, CFE's year-to-year runoff ratio is too flat: it tracks annual precipitation while NWM
  responds to storm timing and intensity.
- *NWM itself is weak in some arid basins, not all.* NWM's own inflow fits the gage poorly in
  #names(f.arid_nwm_poor), but well in #names(f.arid_nwm_good) (daily KGE vs USGS).

= What we tried for arid basins

At Susie Ck NV (snowmelt-arid; Martin Ck NV for some): alternative objectives (log flow, monthly,
flow-duration, USGS-scaled volume), 5- and 10-year calibration records, groundwater-component
objectives, deeper or shallower soils, and Xinanjiang runoff partitioning. On four rain-fed arid
basins: calibrating all 13 CFE parameters instead of the screened subset, a per-water-year volume term
in the objective, and Xinanjiang partitioning (E2; results pending). None has restored held-out skill
so far. The volume term makes the calibration years match NWM's volumes, yet the held-out years still
miss: the limit looks like the model's runoff response, not the calibration method.

= Caveats

The target is NWM, not observations. Two calibration years are short. Basin-scale scores are
unrouted sums. Not scored: #f.excluded.map(e => e.basin + " (" + e.why + ")").join("; "). No USGS
comparison where the model subset's area doesn't match the gage's drainage area (catchment results vs
NWM are still valid): #f.no_usgs.join(", ").

= Next

VPU-scale runs (VPU 06 humid, then VPU 16 Great Basin) with per-class screening; longer calibration
records; an arid path (runoff partitioning that NWM v3.0 uses, longer records with dry years).

#pagebreak()
#figure(image("fig_kge_by_class.pdf", width: 100%), caption: [Held-out KGE by basin group.])
#figure(image("fig_kge_vs_runoff.pdf", width: 85%), caption: [Held-out skill against basin wetness.])
#pagebreak()
#figure(box(width: 100%, height: 8.3in, image("fig_screening.pdf", width: 100%, height: 100%, fit: "contain")),
  caption: [Screening importance ranks by basin.])
#pagebreak()
#figure(image("fig_params_by_class.pdf", width: 100%), caption: [Calibrated CFE parameters by group.])
#page(flipped: true, margin: (x: 0.5in, y: 0.5in))[
#set par(justify: false)
#heading(level: 1, outlined: false)[Basins]
#table(
  columns: basins.at(0).len(),
  stroke: (x, y) => if y == 0 { (bottom: 0.6pt) } else { none },
  inset: (x: 3pt, y: 2pt),
  ..basins.at(0).map(h => text(size: 7pt, weight: "bold", h)),
  ..basins.slice(1).flatten().map(c => text(size: 7pt, c)),
)
]
