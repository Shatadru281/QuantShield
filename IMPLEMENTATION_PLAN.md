# Implementation plan

Progress is evidence-based; a checkbox means executed and verified, not merely written.

- [x] Inspect workspace, read all four assignment pages, record official requirements and ambiguities.
- [x] Phase 1 — domain types, deterministic event queue, FIFO order book, exact accounting, fixed-spread end-to-end baseline. Acceptance: 24 independent matching/accounting/risk tests passed, including reproducible end-to-end baseline.
- [ ] Phase 2 — features, dimensionally explicit AS model, compulsory risk gateway. Acceptance: numerical reference, pending exposure, cancellation/report ordering and kill tests pass. Depends on phase 1.
- [ ] Phase 3 — all regimes, opposing participants, directional toxicity and adaptive V3. Acceptance: causal data boundary and deterministic stress runs pass. Depends on phase 2.
- [ ] Phase 4 — property tests, full benchmarks, ablations and profiling at 1x/10x. Acceptance: actual CSV/JSON/plots and passing correctness suite. Depends on phase 3.
- [ ] Phase 5 — optional intelligence decision. Acceptance: document exclusion or demonstrate benefit without leakage. Depends on phase 4.
- [ ] Phase 6 — optional terminal and real replay/export. Acceptance: Streamlit app tests and engine-backed displays. Depends on phase 4.
- [ ] Phase 7 — final docs, locks, Docker/CI, clean environment, audit and local freeze commit. Acceptance: all available checks pass, blocked external requirements explicitly listed. Depends on prior phases.

## External dependencies / submission gates

- Candidate name, institution/roll and repository URL are not supplied; leave marked UNSET.
- Official tournament API is not supplied: implement protocol and simulator adapter only.
- Exact deadline date is not in PDF; Sunday 17:00 IST is verified. December 6, 2026 is provisional.
- Docker CLI exists but Linux daemon was unavailable during initial inspection; retry at final verification.
- Publication and coordinator contact are not authorized; provide instructions only.

## Execution log

2026-12-03: workspace empty; no existing project overwritten. Official PDF subsequently supplied and inspected. Primary research verified for Avellaneda–Stoikov, Cont–Kukanov–Stoikov, Glosten–Milgrom and ABIDES. Beginning core implementation with invariant safety prioritized.
