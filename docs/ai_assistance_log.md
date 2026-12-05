# AI assistance audit

Tool: OpenAI Codex desktop agent (GPT-6 family); exact deployment model identifier is not exposed in this session. No other LLM, ML training service, broker, or cloud execution service was used. AI generated the implementation, test suite, research notes, scripts and documentation. The user supplied requirements and the official PDF. Human code review and technical mastery have not been asserted.

## Decisions assisted

- Integer ticks and cash, rational average-cost accounting; no floating equality in financial conservation checks.
- Stable single-writer event queue; capability-gated exchange and risk reservations before dispatch.
- Sequenced report buffer; cancellations retain reservations until acknowledgement; cancel-before-new tombstones.
- Pure V1/V2/V3 strategies consume public snapshots and portfolio views; privileged generator stays outside their interface.
- Statistical toxicity is a severity score, not a calibrated probability. Optional learning is conditional on measured benefit.

## Genuine discovered defect: invalid public market data (2026-12-03)

The first generated `Snapshot.mid` checked only book emptiness and crossing. It implicitly trusted numeric inputs and timestamps. The added adversarial test `test_invalid_public_data_fail_safe` produced four real failures: NaN prices, infinity, a data timestamp later than the decision timestamp, and negative displayed quantity were accepted. 59 other tests passed in that run.

Root cause: validation existed for outgoing orders but was missing at the inbound market-data boundary. A NaN midpoint could propagate into feature calculations or quote rounding; future timestamps violate the causal contract.

Correction: validate integer positive ticks/quantities, timestamp order, sorted distinct levels, and crossed/empty markets before returning a midpoint. Invalid observations now produce no quotes; the risk gateway cancels outstanding orders. Regression coverage includes all four failures plus crossed books. This issue was discovered during actual implementation; it was not planted to satisfy the assignment.

## Genuine optimization defect: observation cursor (2026-12-03)

Profiling motivated delivery of only new trades. The initial optimization advanced the delivery cursor on every snapshot, but FeatureEngine intentionally defers consuming trades while the book is invalid. That skipped trades during an empty-book interval and changed 120 of 260 held-out logical hashes. The explicit before/after parity assertion failed, revealing a semantics change rather than a performance-only change. The cursor was corrected to advance only to FeatureEngine.last_trade, the consumer watermark. `test_consumer_watermark_preserves_trades_across_empty_book` covers the recovery case. The completed rerun matched **all 260 original logical hashes**, without parameter tuning; see results/reports/optimization-parity.json.

## Environment diagnosis

The initial test command assumed the host Python installation was clean. An unrelated `numpy.py` in the base Python directory shadowed the installed package and broke imports. No user file was changed. A temporary sanitized test invocation confirmed the cause; final verification uses a separately downloaded Python 3.11.14 distribution and isolated virtual environment under the task's work directory.

## Verification boundary

Test and benchmark results are measured locally and recorded in results. Docker is only marked verified if an actual build/run succeeds. Candidate identity, official tournament compatibility and exact calendar deadline require external confirmation; no missing fact is invented.

## Backend audit and correctness changes (2026-12-04)

The user requested a deeper backend review after the earlier freeze. New targeted regressions produced **25 actual failures** against that version; the captured output is `results/reports/backend-regressions-before.txt`. Defects included advancing report sequence before validating a fill, ignoring conflicting older reports, rejecting a repeated execution after terminal acknowledgement, accepting a terminal report carrying a fill, delayed risk checks after losses, incomplete fee reservation, pending exposure not revalued after a price gap, duplicate new commands emitting a misleading terminal report, accepting older snapshots, silently consuming incomplete trade flow, and total-spread bounds violated by passive clipping/rounding. Configuration also accepted invalid types and unknown regimes too late.

Corrections validate messages before committing each report, latch integrity faults, bound report reordering with heartbeat timeouts, preserve reservations on uncertain transport delivery, and recheck limits on reports/orders/observations. Collateral now covers every pending order, adverse entry at the collar, and per-lot upward-rounded positive fees. A further review found that short positions with a low sell collar need marked collateral plus entry-loss coverage; a dedicated regression and 120 generated collateral cases cover this. Exact midpoint arithmetic, explicit runtime invariant exceptions, contiguous trade ingestion, rounded pair projection and centralized race-scenario resolution address the remaining gaps.

The expanded suite has 121 tests, including 360 generated Hypothesis examples across three property tests. Windows and Linux container results, source fingerprints and measured artifacts are consolidated by `scripts/generate_verification.py`. All 260 held-out/ablation sessions are rerun with the frozen parameters. These are correctness changes, so logical paths are allowed to differ from the prior version; the backend audit records the number and before/after summaries. The earlier 260-run optimization parity report is historical evidence only. No tuning decision is based on the new held-out results.
