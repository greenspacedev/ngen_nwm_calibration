# Roadmap

Gates from [`methodology.md`](methodology.md) §8. Update the status column and "This week" as work moves.

## Gates

| ID | Gate | Status | What it takes | Blocked by |
|---|---|---|---|---|
| G0 | Consolidate | running | merge or close branches; layer docs and hub; manifests in ngencal | PRs #6–#9, #11, methodology PR |
| G1 | Freeze T2 + re-baseline | open | decide D1.3–D1.6; rerun M2 on B-dev, B-confirm, VPU 06, VPU 09 (X0.4) | D1.3, D1.4, D1.5, D1.6 |
| G2 | Skill-loss breakdown | open | ceiling study on B-dev (X2.8), gaps by class | G1 |
| G3 | Method | open | optimizer, structure variants, ranges, aimed by G2; freeze M3; confirm on B-confirm | G2, X3.14, X3.15 |
| G4 | Coverage | open | classify_v2 in ngencal, regionalization at VPU scale, B-gap basins | D4.1–D4.3 |
| G5 | Regional | open | 3–4 diverse VPUs, including the locked VPU, on the VM | Q5.3 (VM), D0.3 |
| G6 | CONUS | open | one tagged commit, manifests, parameters + provenance per catchment | G5 |

Layer 5 tooling (Rust phase 4, VM, data prep) and reporting run alongside every gate.

## This week (2026-12-02 → lab review Fri 2026-12-05)

| Day | Work | IDs |
|---|---|---|
| Wed | layer docs + hub; PRs for every live branch; merge order set | G0 |
| Wed 15:30 | optimizer 10k results; structure variants start on the Mac | X3.14, X3.15 |
| Thu | Will merges PRs in order; branch cleanup (approved list); manifest in ngencal; scorecard script started | G0, Q5.5, Q0.1 |
| Thu | decide what Friday asks: target definition (D1.3), model limits (D2.2), acceptance (D4.3), stats, routing (D0.5), deliverable (D0.6) | Q0.8 |
| Fri | lab review; record answers as decisions | Q0.8 |

## Merge order (2026-12-02)

1. #6 `vpu-cli` · 2. #7 `advisor-followups` · 3. #8 `improve-research-v2` · 4. #9 `target-qc` (revert the
`--targets k2` default first unless D1.3 is decided) · 5. #11 `optimizers-rebased` (after its 10k results) ·
6. `methodology` (this branch; rebase on main first).
