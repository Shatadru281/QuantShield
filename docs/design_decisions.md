# Design decisions and limitations

| Decision | Reason | Cost / boundary |
|---|---|---|
| Single writer per exchange | Deterministic races and simple state ownership | One core limits one simulation; independent benchmarks use worker processes |
| Integer ticks/cash + rational cost | Exact conservation and auditable PnL decomposition | Fraction operations cost more than floats |
| Sorted price list + FIFO dictionaries | Few live levels; easy FIFO and cancellation inspection | New/removed levels are O(L), unsuitable for millions of sparse price levels |
| Reserve at submission, release on ordered terminal ack | Handles cancel/new races and report reordering | Conservative capacity while acknowledgements are delayed |
| Replace via cancel/ack/new | Avoids simultaneous old/new risk and undefined venue amendment rules | Lost queue priority and temporary one-sided gaps |
| Full-notional collateral | Transparent generic capital policy | Not a real venue margin model |
| Kill blocks all new orders | Simpler independent emergency boundary | No autonomous post-kill liquidation |
| Configured, capped AS parameters | Stable, inspectable mathematical baseline | Not calibrated to real order arrivals; model mismatch is substantial |
| Statistical V3 only | Interpretable and bounded; no model-loading dependency | No calibrated probability estimates |
| Mark residual inventory | Avoid fictitious guaranteed liquidation | Terminal wealth depends on last valid midpoint; execution estimate is separate |
| Synthetic opponents | Reproducible private-information advantage and stress | No evidence of real exchange realism or tournament dominance |
| Separate core/full locks | Fast sample bootstrap; terminal optional | Dashboard/test installation is a larger first-time download |

## Profiling-led changes

Initial cProfile showed repeated Snapshot.mid validation (43,714 calls per 1,200-step run) and repeated scanning of the retained 4,096-trade history. Immutable snapshots now cache validated midpoints. The simulator requests only trades after its last observed sequence. The latter was an observation delivery optimization: all 260 original logical hashes matched at solution commit 05bf9c7. The subsequent backend audit changes correctness semantics and intentionally reruns the suite; see backend-audit.json for changed hashes. No strategy tuning is permitted during these checks. Final performance results are measured separately after benchmark workers stop.

The initial profile and first benchmark ran concurrently, so their wall-clock latency is not a valid before/after speedup estimate. No speedup claim is based on those overlapping runs. The final isolated performance report is the hardware reference.

## Empirical trade-offs

The frozen V3 has lower average drawdown, absolute inventory and negative markout loss than V1, but substantially lower mean net PnL and fill rate. V1 wins the paired net-PnL comparison across the aggregate seed averages. V3 is a conservative research option, not the empirically best profit-only tournament choice. Removing volatility adaptation improves profit on the four-regime ablation subset, indicating over-conservatism/model mismatch. This is documented rather than tuned away using the held-out suite. V2 also underperforms; an established formula alone does not guarantee profitability in a discrete competing queue.

## Optional intelligence decision

ML and RL are excluded, not represented by placeholder trainers. The retained statistical engine is tested mechanically; its synthetic benchmark does not establish an incremental learning opportunity. No classifier was trained, so no precision/recall/AUC/calibration results or learning improvements are claimed. A future experiment must use development/calibration seeds distinct from held-out seeds and chronological train/validation/test blocks with a purge gap covering both the feature and label horizon. It must beat the full V3 on net PnL/risk/uptime without changing gateway enforcement. A contextual bandit would be considered before deep RL. Current commands deliberately contain no fake training mode.

## Scaling boundaries

Event queues, report buffers and feature windows are bounded by local rates and configured horizons during a finite run. Audit records, order-ID history, deduplication records and cancellation tombstones grow with the session. Rational cost-basis denominators can also grow under repeated partial closes. Profiling at 10× default steps measures these costs. Improvement options: disk-backed event journal, acknowledged replay-watermark pruning, level totals cached on updates, a balanced ordered map for many levels, and integer rational-pair arithmetic if Fraction dominates. Compiled matching or Numba is not justified for the measured default workload. Process parallelism is used only across independent runs, preserving within-exchange determinism.

## Known operational gaps

This is an engineered simulation research system, not a certified production trading service. It has no live broker connection, persistent crash recovery, packet-loss recovery, cross-asset margin, market-data protocol decoder, exchange auctions, hidden liquidity, or official Yubi adapter. Missing report sequences retain reservations, use bounded buffering and trigger a heartbeat-enforced timeout; recovery requires adapter-level replay and reconciliation. Feed gaps suppress quotes rather than silently discarding flow. Finite-run integer-tick caps and max order quantities are enforced. Price gaps can breach mark-to-market limits despite correct pretrade checks. Reported zero invariant violations means explicit checks held on tested paths, not a proof against every possible input.
