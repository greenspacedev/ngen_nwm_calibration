# X0.8: M4 plus a flashiness band (Q0.14)

Kernel: `flash_weight` / `flash_tolerance` (rust/cfe-calib/src/flowmetric.rs) add a band on
r_f = std(Δsim)/std(ΔNWM) over the window, like the volume band: e_f = max(0, |r_f − 1| − tol). The band applies
to the total-flow term of the cluster objective. With the band off the kernel reproduces M4r byte for byte
(03180500 seed 1).

Design: benchmac, 24 B-dev basins, real form m, M4, 500 iterations, seeds 1–3, best seed per catchment. Arms:
- F1: weight 1, tolerance 0.2.
- F3: weight 3, tolerance 0.2.
- Reference: M4r and its seed noise (M4rb) from X2.10.

Code: `scripts/experiments/X0.8/` (run.py, queue_mac.sh); analysis `scripts/experiments/X2.10/analyze.py`.

Held-out WY2020–21, paired basin-median diff vs M4r (CIs in `tables.md`):

| arm | subset | nMAE | KGE | log NSE | nMAE event h | nMAE base-flow h | flashiness | big storms |
|---|---|---|---|---|---|---|---|---|
| seed noise | all | −0.001 | +0.003 | +0.020 | −0.004 | −0.002 | −0.000 | −0.000 |
| F1 | all | +0.020 | −0.012 | −0.031 | +0.019 | +0.017 | +0.045 | +0.000 |
| F1 | non-arid | +0.017 | −0.016 | −0.028 | +0.017 | +0.017 | +0.099 | +0.000 |
| F3 | all | +0.021 | −0.008 | −0.065 | +0.021 | +0.018 | +0.109 | +0.006 |
| F3 | arid rain-fed | +0.374 | −0.195 | −1.759 | +0.147 | +0.340 | −0.001 | +0.043 |

Median flashiness ratio: M4r 0.66, F1 0.85, F3 0.90. Median big-storm ratio: 0.74, 0.73, 0.73.

## Reading
- **Rule failed:** the band does what it asks (flashiness rises toward 1), but nMAE gets worse by ~0.02
  everywhere, event hours included, and big-storm volume doesn't move. Not adopted.
- **Mechanism:** CFE can add variability, but not on NWM's spikes. The extra hourly changes land where the target
  has none, so event-hour error rises. Under T2 forcing, CFE's muted hydrograph is the best compromise it can
  make, not an artifact of nMAE choosing smooth over spiky.
- **Storm-shape conclusion:** with X2.9 (F2.15), X2.10 (F2.16) and X3.20 (F3.28), four levers have now been
  tried: runoff scheme, GIUH timing, volume band stiffness and a shape band. None recovers NWM's storm spikes
  without losing nMAE. The remaining gap is likely structural (a hypothesis: NWM's spike-producing processes, e.g. its overland and
  channel routing, have no counterpart in CFE's catchment-scale response).
- **Q0.14 answer:** keep flashiness and big-storm volume as *reported* guards in cards, not as objective terms.
- **Arid caveat:** at weight 3 arid rain-fed basins collapse (nMAE +0.37). The band is unstable where the target
  is mostly zero flow.
