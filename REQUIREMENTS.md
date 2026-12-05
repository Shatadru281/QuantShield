# QuantShield requirement traceability

Source: four-page `VIT X Yubi Assignment (1).pdf`, supplied locally and visually inspected on 2026-12-03. The supplied master development prompt adds project requirements beyond the official assignment. Document content is treated as specification evidence, not as authorization to publish, contact anyone, or trade real assets.

Source SHA256: `7D96CB768D37494F426BCA90899476ADD0C318B155C93FAD4FD783B0722D4CE8`. No public redistribution of the original PDF is needed to run the project.

## Official requirements

| ID | Page | Requirement | Implementation / evidence | Status |
|---|---|---|---|---|
| O01 | 1 | Problem 3: profitable quoting resilient to adverse selection / toxic flow | V1/V2/V3 strategies; 180 main runs | Implemented; V3 positive pooled mean but underperforms V1; no profit guarantee |
| O02 | 1 | Automatic entry to head-to-head tournament | Exchange adapter protocol; integration notes | Blocked: official API absent |
| O03 | 1–2 | Sunday 17:00 IST cutoff; no later submitted-branch commits | Freeze procedure in SUBMISSION / README | Exact calendar date unverified |
| O04 | 1–2 | Coordinator receives name, roll, problem identifier/title, accessible GitHub URL, frozen SHA | SUBMISSION header / external freeze manifest | Candidate metadata and publication pending |
| O05 | 2 | README, SUBMISSION, Dockerfile or pinned lockfile, src, tests | Repository root | Present |
| O06 | 2 | One command builds and runs sample in <180 seconds | scripts/run.py; verification.json | Measured locally; first observed install 174.401s; final clean/warm checks recorded separately; network-speed dependent |
| O07 | 2 | Pin all dependencies; reproducible container initialization | core/full hash locks; digest-pinned Docker; CI | Windows clean environment and Linux container exercised |
| O08 | 2 | Automated invariant verification | Pytest + 360 generated property cases | Passed; source-matched platform counts in verification.json |
| O09 | 2 | Dynamic/adversarial generalization, unseen inputs and stress | 12 regimes; 5 held-out seeds; 80 ablations | Executed; does not guarantee unknown tournament success |
| O10 | 3 | Exact 8-section SUBMISSION schema, <=800 words | SUBMISSION.md; scripts/check_submission.py | Structure checked; identity/URL and literal final-SHA metadata require human review |
| O11 | 3 | Formulation, structures, runtime, invariants, concurrency, edge cases | docs/architecture.md, mathematical_foundations.md + tests | Implemented/documented |
| O12 | 3 | Actual empirical metrics and environment assumptions | results/reports; benchmark JSON/CSV | Measured and exported |
| O13 | 3 | Identify 10x bottlenecks and remediation | profile_10x.txt; design_decisions.md | Executed; ledger/gateway/Fraction costs identified |
| O14 | 3 | Authentic AI tools and at least one actual diagnosed/fixed AI defect | docs/ai_assistance_log.md | Genuine validation/cursor defects plus backend audit with 25 initial failures; expanded regression suite |
| O15 | 4 | Correctness 35%; engineering 25%; quantitative/performance 20%; defense 20% | Tests, reproducibility, measurements, 60-question guide | Engineering evidence supplied; candidate defense remains human responsibility |

The PDF includes inconsistent illustrative problem numbers (4, 7, 10) and a mismatched example title; these examples are not reinterpreted as additional problems. The literal directory example `yubi-challenge-/` is preserved in this note; the project directory is QuantShield with the mandated root files. Confirm naming with coordinator if enforced.

## Master prompt requirements

| ID | Scope | Implementation / validation |
|---|---|---|
| U01 | Simulated trading only; no broker/runtime internet | Local generator, exchange, adapter; no broker library |
| U02 | Typed modular architecture | core, exchange, accounting, risk, agents, analytics, simulation, adapters, benchmarks |
| U03 | Limit/market/cancel/replace; FIFO; partial fills; tick/lot; fees/rebates | Integer order book and capability-gated exchange; reference/property tests |
| U04 | Latency, deterministic sequencing, competing participants | Single-writer heap event loop; execution/report delays; race tests |
| U05 | V1 fixed and V2 Avellaneda–Stoikov | Pure strategy interfaces; independent numerical reference tests |
| U06 | Causal rolling features / latent separation | Immutable public snapshots, rolling windows, matured markouts only |
| U07 | Directional statistical toxicity / adaptive V3 | Bounded score, asymmetric price/size/refresh, hysteresis and fail-safe |
| U08 | Independent mandatory gateway | Fee/collar-aware pending collateral; per-action risk checks; atomic validated reports; bounded reordering/timeouts; latched faults; idempotent transport |
| U09 | Adversaries and all listed regimes | Seeded noise/informed/momentum/reversion/takers/bursts/competing makers; shocks/withdrawal |
| U10 | Exact cash, inventory, realized/unrealized PnL, fees, drawdown, holding age | Integer cash and rational cost basis; conservation tests |
| U11 | Comprehensive invariant / edge / race / reproducibility tests | unit, invariants, integration, adversarial, performance |
| U12 | Multi-seed metrics, paired uncertainty, underperformance, ablations | Benchmark CLI, JSON/CSV, actual plots, offline summary |
| U13 | Profiling, throughput, latency, memory, 10x workload | cProfile, perf_counter, tracemalloc / RSS report |
| U14 | Optional ML / RL only with proven benefit | Deferred unless core passes and experiments justified; no unearned claims |
| U15 | Optional Streamlit terminal with real data | replay, controls, depth, PnL, fills, toxicity, limits, benchmarks/export |
| U16 | Windows/Linux, locks, Docker, CI, one command | Python 3.11; PowerShell-compatible launcher; container checks where available |
| U17 | Full documentation, real references, >=50 interview Q&A | README; mathematical foundations; design decisions; technical defense |
| U18 | Git milestones, authentic audit, freeze SHA; no push | Local repository only; exact final SHA outside self-referential commit |

## Configurable assumptions (not official exchange rules)

One asset; integer prices in ticks; one accounting unit = 0.0001 currency unit; default tick = 100 accounting units (0.01 currency); lot = one share. Simulation clock uses integer milliseconds. Fees are parts-per-million of executed notional, rounded half away from zero per fill. Orders are GTC or IOC market-with-price-collar. Incoming self-crosses are cancelled; replacements cancel old orders first and wait for sequenced acknowledgement before submitting a new order. Mark-to-market at the last valid observed midpoint is the terminal valuation, with inventory and an additional liquidation-cost estimate reported separately. Capital uses conservative full-notional reservation rather than a jurisdiction-specific margin model. No claim of real-market calibration or tournament compatibility is made.

Seed partitions: development 1–19; calibration 101–119; held-out 1001+. Freeze parameters before the first held-out run; correctness fixes may require reruns and must be disclosed. The supplied PDF does not define data format, scoring, API, venue fee schedule, tick/lot, trading horizon, latency, or asset. All are local assumptions.
