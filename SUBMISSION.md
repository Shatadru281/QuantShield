Submission Header: **Problem 3 — Adversarial Market-Making Agent**

Candidate Name: **UNSET — candidate to supply**

Institution & Roll Identifier: **UNSET — college | roll number**

GitHub Repository Link: **UNSET — publication not performed**

Target Commit Hash: **9a0c47babb6ec3fda3a557de34f32f981fd6026a** (verified solution-version ancestor; final frozen SHA supplied separately)

## 1. Problem Definition

A market maker must earn spread revenue while managing inventory, transaction costs and informed counterparties. QuantShield studies this problem in an isolated, deterministic exchange. Profitability is measured, not guaranteed.

## 2. Solution Approach with usecase

1. Run `python scripts/run.py` to build the pinned environment and execute three strategies.
2. Select a seeded regime and inspect fills, public features, risk decisions and exact portfolio reconciliation.
3. Compare fixed-spread V1, Avellaneda–Stoikov V2 and directional-toxicity V3 on held-out seeds.

Transparent statistical protection was preferred to unevaluated learning complexity. V3 trades less and controls risk better, but V1 earns higher average net PnL in the current generator.

## 3. User Interface Design wherever applicable

The optional QuantShield Trading Terminal uses Streamlit/Plotly. It displays actual recorded price/quote/depth, PnL, inventory, toxicity, risk utilization, execution history and latency, with configurable scenarios and JSON/CSV export. Automated evaluation does not require the UI.

## 4. System Architecture & Technical Approach

Seeded opponents → discrete-event exchange/FIFO book → public snapshots → causal features/toxicity → pure strategy → independent risk gateway → fills/accounting → evaluation.

V2 uses r=S−qγσ²τ and δ=γσ²τ+2log(1+γ/k)/γ. Volatility is ticks/√second and horizon seconds. V3 modifies directional prices, quantities, refresh timing and bounded aversion. These are established-model adaptations, not a new optimality theorem.

Python 3.11.14 uses a stable event heap, sorted price levels, FIFO dictionaries and hash ID lookup. Cash/prices/quantities are fixed-point integers; rational average cost preserves exact PnL decomposition. NumPy/SciPy support generation and paired intervals. Core/full dependency locks include transitive versions and hashes; Docker pins its base digest.

## 5. Invariants, Concurrency & Edge Conditions

One writer owns each exchange; independent benchmarks parallelize by process. Tests cover FIFO, no overfills, quantity/cash conservation, duplicate execution idempotence, self-trades, pending exposure, stale/invalid data and causal markouts. Cancels retain risk until sequenced acknowledgement. Tombstones prevent cancel-before-new resurrection. Report buffering handles reordering; kill switches cancel while accepting in-flight fills. Price gaps can exceed reactive loss limits.

Windows and Linux Docker each pass 121 tests with zero failures/skips, including 360 generated property examples and Streamlit controls. Atomic reports, bounded sequence gaps, uncertain delivery, collateral and optimized-Python invariants have regressions. Correctness fixes change 180/260 prior logical paths; parameters remain frozen.

## 6. Empirical Benchmarks & Performance Metrics

Five held-out seeds × twelve regimes × three strategies produce 180 runs; four feature removals add 80 ablations. Sessions have 600×100ms observations, initial price 100 currency, capital 100,000, 0.01 tick, maker/taker fees 20/80ppm, and default order/cancel latency 15/25ms.

Mean net PnL: V1 20.1478, V2 6.0112, V3 4.1697 currency. Mean maximum drawdown: 7.0890, 7.0597, 0.4528 respectively. V3−V1 paired PnL is −15.9781, descriptive 95% interval [−21.6953,−10.2609]. Terminal inventory is midpoint-marked, not liquidated. Session Sharpe is not annualized.

On Windows with 16 logical CPUs/~16GB RAM, V3's 1,200-step run takes 2.331s; decision mean/P50/P95/P99 are 104.0/66.5/265.3/318.3µs. Matching-only throughput is 281,258 order operations/s. Final clean-environment bootstrap/sample takes 91.689s with cached downloads; cached Docker build/sample takes 20.334s. Cold network downloads are not time-bounded.

## 7. Trade-Off Analysis & Scalability Limits

At 10× steps, simulation takes 21.667s. cProfile identifies ledger/gateway and rational arithmetic costs. New/removing price levels cost O(L); ID, execution and audit retention grow with session events. Future remedies include acknowledged-watermark pruning and balanced price trees. No real-market calibration, persistent recovery, official tournament adapter or ML/RL performance claim is supplied.

## 8. AI Assistance Audit Log (Mandatory)

OpenAI Codex (GPT-6 family; exact deployment ID unavailable) generated code, tests and documentation. Tests exposed missing inbound validation for NaN/infinite prices, negative depth and future timestamps; centralized validation fixed all four failures. A profiling optimization later skipped trades across empty-book intervals; consumer-watermark correction restored all 260 hashes. A deeper backend audit exposed 25 failing cases; report atomicity, fee/collar collateral, data validation and final spread constraints were corrected. Captured failures and rerun results are documented. Human review remains pending.

**Submission gates:** Candidate/repository metadata, official API and dated cutoff remain unverified. PDF states Sunday 17:00 IST; December 6, 2026 is provisional. The header identifies a solution-version ancestor; the exact frozen SHA is emitted separately after the final commit to avoid self-reference. This template discrepancy requires human review. No remote push performed.
