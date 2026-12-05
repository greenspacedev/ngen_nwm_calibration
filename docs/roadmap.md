# Roadmap

Gates from [`methodology.md`](methodology.md) §8. Update the status column and "This week" as work moves.

## Gates

| ID | Gate | Status | What it takes | Blocked by |
|---|---|---|---|---|
| G0 | Consolidate | done (2026-12-02) | layer docs and hub; PRs #6–#9, #11–#14 merged; stale branches removed (local and GitHub); run manifests, method and benchmark-set files; scorecard v0; Mac runs from a git clone | |
| G1 | Freeze T2 + re-baseline | running | T2 frozen 2026-12-04: T1 + orphans (D1.4) + giant class (D1.5) + lake inflow (D1.7) + surface form m (D1.6), plain NWM flow (D1.3, confirmed 12-05); trust flag = D1.8–D1.10; `ngencal basin/vpu --t2`. X0.4 done 12-05 on B-dev + B-confirm (F0.13: T2·M4 held-out nMAE 0.54, KGE 0.49). Left: VPU 06 / 09 and the CONUS trust flag, which need the VM | VM for the VPUs and CONUS means |
| G2 | Skill-loss breakdown | done (2026-12-05) | X2.8 (F2.12): structure 68% of the held-out nMAE gap, transfer 25% (arid ≈31%), search 7%. Signed off (D3.7): G3 aims at structure and arid transfer; optimizer bake-off X3.18 kept at lower priority | |
| G3 | Method | open | structure (X3.17 ping-pong, X0.7 base-flow scorecard) and arid transfer first, then optimizers (X3.18); M4 adopted as working method (D3.6); confirm on B-confirm | X3.14, X3.15 |
| G4 | Coverage | open | classify_v2 in ngencal, regionalization at VPU scale, B-gap basins | D4.1–D4.3 |
| G5 | Regional | open | 3–4 diverse VPUs, including the locked VPU, on the VM | Q5.3 (VM), D0.3 |
| G6 | CONUS | open | one tagged commit, manifests, parameters + provenance per catchment | G5 |

Layer 5 tooling (Rust phase 4, VM, data prep) and reporting run alongside every gate.

## This week (from 2026-12-05)

Order = priority.

| Day | Work | IDs |
|---|---|---|
| Sat (done) | X0.4 scored; M4 adopted (D3.6); k² shadow closed, D1.3 confirmed (X1.9); G2 signed off (D3.7) | X0.4, Q3.10, X1.9, G2 |
| Sat (done) | X2.8 ceiling card (2.4 h) | G2, Q2.1 |
| Mon (Will) | Take the open scope questions to James: routing scope, deliverable, SAC-SMA scope, acceptance | D0.5, D0.6, D2.2, D4.3 |
| Mon (Will) | Ask Gus's group for base-flow-dominant flags for the 44 sweep basins; ask James for Ayman Nassar's DDS screenshots | Q0.10, Q3.11 |
| when the VM is up | VPU 06 / 09 on T2 (first end-to-end VPU run with `--t2`); CONUS 5-year target means for the trust flag; Jemez diagnosis | X0.4, Q1.6, Q2.10 |
| now (G3) | Base-flow scorecard (filter fallback until Gus's flags), then ping-pong calibration on B-dev humid basins; arid transfer; optimizer bake-off under M4 after those | X0.7, X3.17, X3.18 |
| any | Physical-check flags into provenance (Q3.13 decided D3.8); median-normalized column; share metric definitions with Jared (TEEHR) and Aubrey; Iman's snow track is his, after January | Q3.13, Q0.9, Q0.12, D0.8, Q2.11 |

## Past week (2026-12-02 → 12-04)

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
| Fri 12-04 | review held (Gus Williams): metric, optimizer, base flow, snow. Target questions not reached; T2 not frozen | Q0.8, G1 |
| Fri 12-04 (Will + Claude) | target layer settled: D1.3 (A, confirm Mon), D1.6 (form m, X1.7), D1.7 (lake inflow), D1.8, D1.9, D1.10; T2 frozen as `--t2`; X0.4 launched on benchmac | G1 |

## Merge order (2026-12-02)

Merged: #6–#9, #11–#16. Open: #17 (2026-12-04), one PR for the layer docs plus the T2 code (branches `mae-objective`, `x17-clusters`, `lake-surplus`, `t2-freeze`, `structure-runner`). New work: short branches, one PR each.
