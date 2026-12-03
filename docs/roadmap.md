# Roadmap

Gates from [`methodology.md`](methodology.md) §8. Update the status column and "This week" as work moves.

## Gates

| ID | Gate | Status | What it takes | Blocked by |
|---|---|---|---|---|
| G0 | Consolidate | done (2026-12-02) | layer docs and hub; PRs #6–#9, #11–#14 merged; local stale branches removed (merged GitHub branches: Will deletes); run manifests, method and benchmark-set files; scorecard v0; Mac runs from a git clone | |
| G1 | Freeze T2 + re-baseline | open | D1.4, D1.5 made (2026-12-02); decide D1.3, D1.6; rerun M2 on B-dev, B-confirm, VPU 06, VPU 09 (X0.4) | D1.3, D1.6 |
| G2 | Skill-loss breakdown | open | ceiling study on B-dev (X2.8), gaps by class | G1 |
| G3 | Method | open | optimizer, structure variants, ranges, aimed by G2; freeze M3; confirm on B-confirm | G2, X3.14, X3.15 |
| G4 | Coverage | open | classify_v2 in ngencal, regionalization at VPU scale, B-gap basins | D4.1–D4.3 |
| G5 | Regional | open | 3–4 diverse VPUs, including the locked VPU, on the VM | Q5.3 (VM), D0.3 |
| G6 | CONUS | open | one tagged commit, manifests, parameters + provenance per catchment | G5 |

Layer 5 tooling (Rust phase 4, VM, data prep) and reporting run alongside every gate.

## This week (2026-12-02 → lab review Fri 2026-12-05)

| Day | Work | IDs |
|---|---|---|
| Wed (done) | layer docs + hub; PRs #6–#9, #11, #12; merge order set | G0 |
| Wed (Will) | merged #6, #7, #8, #9 (done; #9's default is back to `nwm`; stale branches deleted, kept as local `archive/*` tags) | G0 |
| Wed (Claude) | done: PR #13 (run manifest, `ngencal/methods/M1.toml` / `M2.toml`, `ngencal/benchmarks/sets.toml`) | G0, Q5.5, D0.3 |
| Wed 15:30 | done: optimizer 10k results (F3.14–F3.16) → #11 merged, DDS kept (D3.4); structure v0–v2 done: keep stage 1 and its gate (F3.18, F3.19) | X3.14, X3.15 |
| Wed (Claude) | done: scorecard v0 (PR #14, merged), first table F0.7; #12 merged; Mac clone `~/cal/ngencal-main` for runs; G0 done | G0, Q0.1, Q5.5 |
| Wed (Will + Claude) | done: orphan coverage check (F1.13); D1.4 adopted (inside homes only), D1.5 giant class built | G1 |
| Thu (Will) | decide D1.8 and the locked VPU (D0.3); D1.3 / D1.6 go to Friday | G1 |
| Thu | meeting prep: Will presents from the paper; Claude makes a reading copy with more detail (scorecard F0.7, F3.14–F3.19), plus the six Friday questions | Q0.8 |
| Thu night | re-baseline on B-dev + B-confirm with T1 and T1 + k² as paired arms, from `~/cal/ngencal-main`, scored with `scripts/scorecard.py` (VPUs wait for the VM) | X0.4 |
| Fri | lab review; record answers as decisions; freeze T2 | Q0.8, G1 |

## Merge order (2026-12-02)

All merged: #6–#9, #11–#14. New work: short branches, one PR each.
