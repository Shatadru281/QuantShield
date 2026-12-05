# Implementation plan

Progress is evidence-based; a checkbox means executed and verified, not merely written.

- [x] Inspect workspace, read all four assignment pages, record official requirements and ambiguities.
- [x] Phase 1 — domain types, deterministic event queue, FIFO order book, exact accounting, fixed-spread end-to-end baseline. Acceptance: 24 independent matching/accounting/risk tests passed, including reproducible end-to-end baseline.
- [x] Phase 2 — features, dimensionally explicit AS model, compulsory risk gateway. Numerical reference, pending exposure, cancellation/report ordering and kill tests pass.
- [x] Phase 3 — all 12 regimes, opposing participants, directional toxicity and adaptive V3. Causal data boundary and seeded adversarial runs pass.
- [x] Phase 4 — property tests, 180 main + 80 ablation benchmark runs, offline plots, 1x/10x profiling. A profiling optimization initially changed 120 hashes; corrected consumer cursor passes all 260 original hashes. See audit and parity report. No held-out strategy tuning.
- [x] Phase 5 — optional intelligence decision: exclude ML/RL; no unmeasured learning benefit claimed. Rationale in design_decisions.md.
- [x] Phase 6 — optional terminal and real replay/export. Streamlit AppTest executes controls without exceptions.
- [x] Phase 7 — final docs, hash locks, digest-pinned Docker/CI, clean environment and authentic audit. Windows and Linux Docker each pass 121 tests; final fresh-environment bootstrap/sample 91.689s with package cache. Docker timing is recorded in verification.json. Final local freeze manifest is emitted after the documentation commit. External submission gates remain explicitly open.

## External dependencies / submission gates

- Candidate name, institution/roll and repository URL are not supplied; leave marked UNSET.
- Official tournament API is not supplied: implement protocol and simulator adapter only.
- Exact deadline date is not in PDF; Sunday 17:00 IST is verified. December 6, 2026 is provisional.
- Docker daemon started successfully. Core and full-tooling Linux images built; container tests executed. Final image and run checks are recorded in verification.json.
- Publication and coordinator contact are not authorized; provide instructions only.

## Execution log

2026-12-03: workspace empty; no existing project overwritten. Official PDF subsequently supplied and inspected. Primary research verified for Avellaneda–Stoikov, Cont–Kukanov–Stoikov, Glosten–Milgrom and ABIDES. Beginning core implementation with invariant safety prioritized.

2026-12-04: all phases implemented and available checks executed. 180 strategy runs + 80 ablations exported; all 260 logical hashes match after the documented optimization correction. Desktop dashboard visually inspected; automated dashboard controls pass on both platforms. ML/RL excluded without fabricated training metrics. Candidate metadata, official API, exact deadline date, remote publication and coordinator submission remain external gates, not completed requirements.

2026-12-05: backend audit complete. 25 initial regression failures fixed; atomic report handling, bounded gaps, conservative collateral/fees, immediate risk checks, command idempotence, feed validation and total-spread bounds verified. All 260 sessions rerun without parameter tuning; 180 logical paths change, 80 remain identical. Current source fingerprints match Windows/Linux tests and measured artifacts. VS Code setup instructions added to README.
