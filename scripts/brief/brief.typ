// Brief: NextGen (Noah-OWP-Modular + CFE) calibrated to NWM Retrospective v3.0 across basin types.
// Text: author's wording (2026-11-30), restructured 2026-12-01 per reviewer feedback (NWM as primary target), all 13 CFE parameters, best of 3 DDS searches.
// Tables come from the generated CSVs (make_tables.py on overlay_variant.py's results); numbers in the
// prose were checked against facts.json and the test summaries. Built by build.sh.
#let classes = csv("tables_classes.csv").map(r => r.slice(0, 5))  // NWM columns only; USGS columns dropped
#let basins = csv("tables_basins.csv").map(r => r.slice(0, 6) + (r.at(11),))  // NWM columns + note
// typographic minus for numbers in generated cells ("-0.28" -> "−0.28"), leaving hyphenated words alone
#let num(s) = s.replace(regex("(^|[\s(])-(\d)"), m => m.captures.at(0) + "−" + m.captures.at(1))

#let ink2 = luma(85)
#set page(paper: "us-letter", margin: (x: 0.85in, top: 0.7in, bottom: 0.7in),
  numbering: "1", number-align: center + bottom)
#set text(font: ("Libertinus Serif", "New Computer Modern"), size: 10pt)
#set par(justify: true, leading: 0.6em, spacing: 0.95em)
#show heading.where(level: 1): it => block(above: 1.35em, below: 0.65em,
  text(size: 11.5pt, weight: "bold", it.body))
#set table(stroke: none)
#show table: set par(justify: false)
#show figure.caption: it => align(left, text(size: 8.5pt, fill: ink2)[*#it.supplement #it.counter.display()* #h(0.2em) #it.body])
#show figure: set block(above: 1.1em, below: 1.1em)
#set list(indent: 0.6em, body-indent: 0.5em, spacing: 0.7em)

// a compact three-rule table: header rule, rows, bottom rule
#let rtable(cols, widths, header, rows, size: 8.5pt, align-cols: none, iy: 3.6pt) = table(
  columns: widths,
  align: if align-cols == none { (left,) + (center,) * (cols - 1) } else { align-cols },
  inset: (x: 5pt, y: iy),
  stroke: (x, y) => (top: if y == 0 { 0.8pt } else if y == 1 { 0.5pt } else { none },
                     bottom: if y == rows.len() { 0.8pt } else { none }),
  ..header.map(h => text(size: size, weight: "bold", h)),
  ..rows.flatten().map(c => text(size: size, num(c))),
)

#block(below: 1.2em)[
  #text(size: 17pt, weight: "bold")[Emulating the NWM with NextGen: Basin-by-Basin Calibration of NOM-CFE]
  #v(-0.5em)
  #text(size: 9.5pt, fill: ink2)[William Burns · December 1, 2026]
]

We are performing a basin-by-basin calibration of NextGen Noah-OWP-Modular + CFE (NOM-CFE) to match
the output of the National Water Model (NWM). The work has two objectives:

+ Learn how closely the NextGen-based models can emulate the function and behavior of the official NWM.
+ Develop a set of community-available baseline parameters to bundle with the NGIAB tools.

For the first, the result is a somewhat academic but useful verification (or refutation) of the
original premise behind the NOM-CFE models. For the second, the parameters give researchers a starting
point for further improvements to the NRDS outputs.

The target is the NWM, not observed streamflow. Calibrating directly to gages where observations exist,
and then regionalizing those parameters, is costly and complex enough that it has kept us from building
an initial set of domain-wide baseline parameters. So we set the performance target as "as good as the
existing NWM," and calibrate each basin to match NWM output as exactly as possible, whatever the NWM's
own skill against observations. Comparison to USGS gages is a secondary check. With a domain-wide
"good-enough" baseline in hand, simple targeted changes (including in arid basins) can then be tested
against observed benchmarks by the wider research community.

Across 44 basins tested, how closely the calibrated model matches NWM tracks basin wetness (r = 0.88).
For humid basins (rain, snow and mixed; 30 basins), the median held-out KGE between NextGen and NWM is
0.65, and 23 of 30 reach 0.5. For arid basins (14), the median is −0.29 and none reach 0.5: there,
CFE does not yet reproduce the NWM's runoff behavior. Across a full region, VPU 06 (Tennessee River,
14,167 catchments), the median held-out KGE against NWM is 0.78.

#block(inset: (x: 8pt, y: 6pt), stroke: (left: 1.5pt + luma(170)), width: 100%)[
  #set par(justify: false)
  #set text(size: 9pt)
  #grid(columns: (auto, 1fr), column-gutter: 10pt, row-gutter: 5pt,
    [*Basins*], [44 scored (35 CAMELS basins chosen across climate classes + 9 earlier test basins);
      1,668 NextGen catchments],
    [*Years*], [WY2017 warm-up; WY2018–19 calibration; WY2020–21 held out for evaluation],
    [*Iterations*], [best of 3 independent DDS searches × 500 iterations per catchment
      (1,500 model runs)],
    [*Target*], [NWM Retrospective v3.0 catchment inflow (surface runoff + bucket outflow)],
    [*Hydrofabric*], [NextGen hydrofabric v2.2 (CONUS),
      #link("https://communityhydrofabric.s3.us-east-1.amazonaws.com/hydrofabrics/community/conus_nextgen.tar.gz")[communityhydrofabric.s3.us-east-1.amazonaws.com/hydrofabrics/community/conus_nextgen.tar.gz]],
    [*Code*], [#link("https://github.com/greenspacedev/ngen_nwm_calibration")[github.com/greenspacedev/ngen_nwm_calibration]],
  )
]

= Method

We use NWM Retrospective v3.0 catchment inflows (surface runoff + bucket outflow), summed over each
catchment's NWM reaches. We calibrate to this target per NextGen hydrofabric catchment. The models are
Noah-OWP-Modular (NOM) and CFE. The calibration search runs a Rust rewrite of CFE for speed; it matches
standard CFE to within about 10#super[−7] KGE, and all reported scores come from the standard modules
run in ngen.

\[Idea, how the target is built: NWM reaches are assigned to NextGen catchments by ID (the hydrofabric
records the NHDPlus reach ID each flowpath came from, which NWM also uses), not by overlapping areas;
a reach split between flowpaths is shared by length. ET and snow are assigned by area, from the 1 km
land grid.\]

\[Idea, QC of that mapping (in progress): checked for all of CONUS against NWM's own river network
(RouteLink) and the NHDPlus areas. The ID mapping holds: catchment areas match NHDPlus within 0.5% in
90% of catchments, the assigned reaches drain where NextGen says in 95%, and each catchment's bucket
inflow matches the groundwater runoff NWM's land model makes on that catchment (median 0.93). Two
real problems: (1) 4.7% of NWM reaches belong to no NextGen catchment, mostly across the Canadian
and Mexican borders, where 108 very large divides (6.4% of the hydrofabric's area) get the inflow of
only 1-4 reaches; in VPU 09 these reaches carry 22% of the region's inflow. (2) NWM routes surface
runoff over its 250 m grid onto larger channels, so per-catchment surface targets are noisy
(headwater reaches get little, mid-size rivers a lot). Map (private until shared): https://claude.ai/artifact/6zCKb48hGbQkbmpP5Vb5k7\]

\[Idea, a property of NWM itself: WRF-Hydro counts each cell of its Lambert conformal grid as exactly
1 km2 (250 m cells as 62,500 m2), but the cells cover 1/k2 of that on the ground, k the map scale factor.
So NWM's buckets and channels receive k2 of the runoff its own land model makes: about 95% over CONUS,
93% in the northern tier, ~100% near 30N. Across 45 test basins the bucket inflow matches the land
grid's runoff once divided by k2 (33 of 45 within 2%), and the loss explains most of NWM's per-basin
water-budget gap. Correcting our targets for it brings calibrated outlet volume from 0.92 to 0.96 of
USGS (closer in 30 of 44 basins) without changing the fit.\]

Each catchment is classified from the NWM's own water balance and snow. Where snow matters, NOM snow is
calibrated against NWM SWE. The original approach was to use a Morris screening to determine which of
the 13 CFE parameters to tune, but calibrating all 13, keeping the best of three independent searches,
raised held-out KGE vs NWM in most basins: the non-arid median went from 0.61 to 0.65, and arid
snowmelt basins, where screening had kept only about half the parameters, went from −0.66 to −0.20.
Screening had already kept all 13 in most humid basins, so their gain likely comes mainly from the extra
searches; a run with screening and three searches is needed to confirm this.

Calibrating every parameter raises a fair concern that the calibrated values become meaningless, and
two tests bear on it (Figure 3). First, across the three searches most parameters reach equally good
fits at quite different values, so they are not individually identifiable: even the best-constrained
(satdk, refkdt, b, maxsmc, Cgw) are pinned down by the data in only 21–38% of catchments. Second,
screening again at the calibrated optimum and resetting the dropped parameters to their defaults loses
the gain (non-arid median back to 0.61) and badly degrades several arid basins (arid snowmelt median
−8.5). So the less sensitive parameters do need to move off their defaults for the fit to work, but
their individual values should not be read physically; the calibrated set is meaningful as a whole,
not parameter by parameter.

Each catchment's calibration is scored on flow KGE against NWM with ET held within 10% of NWM ET. All
44 basins are run with the same settings. The record is short (two calibration years).

= Results: Matching the NWM

#figure(
  rtable(classes.at(0).len(), (auto,) * 5,
    classes.at(0).map(h => h.replace(", median (range)", "\nmedian (range)").replace(" vs USGS hourly", " vs\nUSGS hourly")),
    classes.slice(1)),
  caption: [Results by basin group. KGE vs NWM (the primary target): held-out WY2020–21, median over each
  basin's catchments that pass target QA, then median (and range) over basins. Beat benchmark: basins
  above the mean-flow benchmark, KGE −0.41 (predicting the mean every hour; Knoben et al. 2019).],
  kind: table, supplement: [Table],
)

Non-arid basins (rain, snow and mixed) can be made to emulate the NWM closely: median held-out KGE
against NWM rises from −0.07 before calibration to 0.65 after, and 23 of 30 reach 0.5 (Figure 1). With
further method refinement, the match may improve further.

Seven non-arid basins stay below 0.5. The weakest are Trent R NC, which fits its calibration years
(0.94) but drops to 0.10 in held-out years, and Spearfish Ck SD and Trinity R CA (0.27).

How closely the model matches NWM tracks basin wetness, measured as NWM's runoff ratio (r = 0.88
against its log; Figure 2).

= Full-Region Test: VPU 06

To test the method at scale rather than on a hand-picked sample, we calibrated all 14,167 catchments
of VPU 06 (the Tennessee River region) with the same settings. In the 12,719 catchments that pass
target QA, median held-out KGE against NWM rises from 0.19 to 0.78 (interquartile range 0.66–0.85),
and 89% reach 0.5. The 1,448 catchments that fail QA are mostly large mainstem and reservoir reaches
where NWM routes almost no local inflow. These scores come from the Rust CFE kernel, which reproduced
the standard-module scores exactly in a test basin, and the median is over catchments rather than
basins. VPU 06 is humid and rain-dominated, so it does not test arid basins.

= Arid Basins

Arid and arid-like basins do not yet emulate the NWM: median held-out KGE −0.29, and none reach 0.5.
There appear to be two failure modes, both on the model side.

The first is for snowmelt-arid basins. Calibrating all 13 parameters helps (median −0.66 to −0.20),
but held-out skill stays below 0.5. NWM's inflow is mostly slow bucket flow, while CFE makes storm
spikes that NWM doesn't have. CFE also can't carry water from wet years into dry ones the way NWM's
bucket does.

The second is for rain-fed arid basins. CFE fits the calibration years, but its year-to-year runoff
ratio barely moves. NWM responds to storm timing and intensity, while CFE's runoff mostly tracks annual
precipitation totals. Calibrating all 13 parameters doesn't help (median −0.16 to −0.28). The result is
a loss of skill in held-out years.

= Addressing Arid Basins

Rain-fed arid basins have resisted nearly every attempt to restore held-out match to NWM (a per-year
volume term helped only White Rock Ck KS). Arid snowmelt basins improved most from calibrating all 13
parameters, but each still falls below 0.5 KGE. The limit appears to be CFE's runoff response and not
the calibration method.

#figure(
  rtable(3, (2.3fr, 1.45fr, 2.25fr), ("Attempt", "Basins", "Held-out result"), (
    ("Log-flow, monthly, flow-duration and USGS-volume objectives", "Susie Ck NV", "all below 0"),
    ("5- and 10-year calibration records", "Susie Ck, Martin Ck NV", "no better, sometimes worse"),
    ("Groundwater-component objective; deeper or shallower soils", "Susie Ck NV", "below 0"),
    ("Xinanjiang runoff partitioning (NWM v3.0's scheme)", "Susie Ck NV, White Rock Ck KS, E Fk Little Wichita R TX", "worse (White Rock 0.41 to 0.03–0.07)"),
    ("All 13 CFE parameters, best of 3 searches (now the method)", "all 44", "arid snowmelt −0.66 to −0.20; rain-fed arid −0.16 to −0.28"),
    ("Per-water-year volume term in the objective", "4 rain-fed arid", "White Rock Ck only (0.41 to 0.55)"),
    ("Wider ranges, PET multiplier, all 13 parameters, looser ET band", "development split, all classes", "no gain; the ET band rarely binds"),
  ), align-cols: (left, left, left)),
  caption: [What we tried for arid basins. Results are held-out KGE vs NWM. All rows except the all-13
  row come from runs with Morris screening.],
  kind: table, supplement: [Table],
)

From these tests, the key evidence that the model, not the calibration method, is the limit: with a
strong volume term in the objective, calibration years match NWM's yearly volumes, yet held-out years
still miss. With a different runoff scheme (Xinanjiang, NWM v3.0's), calibration years match NWM's large
year-to-year swings, but held-out volumes come out at about half of NWM's.

= Ongoing Testing

- We are comparing alternative calibration methods and pipelines with the one used here, including
  which stages of the process to calibrate and when.
- Following VPU 06, full-region runs are being extended to other VPUs, including snow and arid regions,
  toward a domain-wide baseline parameter set.
- For arid basins, model-structure changes need to be considered. A variety of calibration adjustments
  were generally unsuccessful. As alternative pipelines are tested, helpful calibration adjustments may
  be discovered.

#v(0.6em)
#text(size: 8.5pt, fill: ink2)[*Acknowledgment.* This research was supported by the Cooperative Institute
for Research to Operations in Hydrology (CIROH) with funding under award NA22NWS4320003 from the NOAA
Cooperative Institute Program. The statements, findings, conclusions, and recommendations are those of
the author(s) and do not necessarily reflect the opinions of NOAA.]

// ---- figure pages ----
#page(flipped: true, margin: (x: 0.6in, y: 0.6in))[
  #set align(horizon)
  #figure(image("fig_kge_by_class.pdf", width: 100%),
    caption: [Held-out (WY2020–21) KGE by basin against NWM inflow, grouped by class: median over each
    basin's QA-passing catchments, before (gray) and after (blue) calibration; the black bar and header
    give the group median. Values below −1 sit on the floor (triangles); the per-basin table gives them.])
]

#page[
  #v(1fr)
  #figure(image("fig_kge_vs_runoff.pdf", width: 88%),
    caption: [Held-out KGE against NWM (median over catchments) against basin wetness, measured as NWM's
    runoff ratio over WY2017–21. Every arid basin has a runoff ratio under 20%.])
  #v(1fr)
  #figure(image("fig_param_tests.pdf", width: 100%),
    caption: [The two tests of calibrating all 13 CFE parameters. A: share of catchments where the data
    pin down each parameter: across the searches with equally good fits (objective within 0.02 of the
    best), its value varies by less than 10% of its range, and the searches moved it away from the shared
    starting point. B: held-out KGE against NWM, median over basins, with Morris screening before
    calibration (one search), all 13 parameters (best of three), and parameters re-screened at the
    all-13 optimum with the rest reset to defaults (best of three).])
  #v(1fr)
]

#page[
  #set align(horizon)
  #figure(image("fig_params_by_class.pdf", width: 100%),
    caption: [Calibrated CFE parameter values by basin group, as the position within each parameter's
    calibration range (log-scaled for satdk and Cgw). Dots are catchments; bars show the median and
    interquartile range. Wide spreads within a group are expected: most parameters are not individually
    identifiable (Figure 3A).])
]

#page(flipped: true, margin: (x: 0.5in, y: 0.55in))[
  #set par(justify: false)
  #text(size: 11.5pt, weight: "bold")[Per-basin results]
  #v(0.2em)
  #rtable(basins.at(0).len(), (auto,) * basins.at(0).len(),
    basins.at(0).map(h => h.replace("KGE vs NWM held-out, before -> after", "KGE vs NWM held-out,\nbefore → after")
      .replace("USGS daily: ", "USGS daily:\n").replace("USGS hourly: ", "USGS hourly:\n")
      .replace("Subset / USGS area", "Subset /\nUSGS area").replace("Calib. years after", "Calib. years\nafter")
      .replace("NWM runoff / P", "NWM\nrunoff / P").replace("Catch. (scored)", "Catchments\n(scored)")),
    basins.slice(1).map(r => r.map(c => c.replace(" -> ", " → ")
      .replace("subset area mismatch: no USGS comparison", "")
      .replace("ephemeral gage: KGE undefined", "ephemeral gage").replace("classifier: mixed snow/rain", "classifier: mixed")
      .replace("Middle Fk Snoqualmie R WA", "M Fk Snoqualmie R WA").replace("Little Withlacoochee R FL", "L Withlacoochee R FL")
      .replace("Little Tennessee R NC", "L Tennessee R NC").replace("E Fk Little Wichita R TX", "E Fk L Wichita R TX"))),
    size: 6.8pt, iy: 2.4pt)
  #v(0.3em)
  #text(size: 7.5pt, fill: ink2)[KGE: held-out WY2020–21 unless noted; vs NWM is the median over the
  basin's QA-passing catchments. Calib. years:
  KGE vs NWM in WY2018–19 after calibration. Seco Ck TX (ephemeral gage, dry on 99% of days) is listed
  but left out of all medians.]
]
