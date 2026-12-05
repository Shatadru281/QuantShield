# Architecture and data flow

```mermaid
flowchart LR
  P[Seeded privileged scenario] --> X[Single-writer exchange]
  O[Opposing participants] --> G[Independent risk gateways]
  G --> Q[Latency event queue]
  Q --> X
  X --> B[FIFO integer order book]
  B --> S[Immutable public snapshot]
  S --> F[Causal feature windows]
  F --> T[Directional toxicity scores]
  T --> A[Pure V1 / V2 / V3 strategy]
  A --> D[Simulator adapter]
  D --> G
  X --> R[Sequenced execution reports]
  R --> L[Exact account ledger]
  L --> G
  L --> E[Recorded metrics and terminal]
  S --> E
```

`simulation.runner.run_simulation` is the composition root. It creates the scenario, exchange, strategies, gateways and output recorder. Strategy instances receive only `Snapshot`, `PortfolioView` and `Features`, and return immutable quote intents. They never receive the scenario, latent fundamental price, opposing identities, future event queue or exchange command capability. Background traders and liquidity providers are privileged simulator components, not fields on the public feed.

`EventLoop` sorts by integer millisecond time and monotonically increasing insertion sequence. One thread owns all mutable exchange state. New orders and cancels arrive after configurable delays. Reports may have deterministic jitter and duplicates. `RiskGateway` buffers reports until contiguous owner-local sequence numbers arrive; the ledger independently deduplicates execution IDs.

Report handling validates the envelope, state transition, order identity, side, lot, protected price, maker flag, timestamp, fee schedule and remaining quantity before changing the ledger or committing the sequence. Exact replay is idempotent, including an execution repeated after its terminal report. Conflicting old/buffered sequences and executions latch an integrity fault. Corrected replay can reconcile accounting, but ordinary `recover()` cannot clear an integrity fault: a real adapter needs an explicit reconciliation procedure. Invalid messages never release reservations.

The reorder buffer admits at most `risk.report_buffer_limit` sequence positions (default 512). A missing sequence older than `risk.report_timeout_ms` (default 5,000ms) stops new trading and cancels outstanding orders on the next heartbeat/report/action. The simulator polls every gateway every step. Missing fills are never synthesized. Session audit/deduplication history remains O(total events), separately from the bounded reorder buffer.

Every simulation participant uses a gateway. Registration creates an owner-scoped capability used by the internal transport. QuantShield's strategy receives only the adapter interface. Python privacy is not an operating-system security sandbox: arbitrary hostile code with process memory access could introspect internal objects. Real tournament submissions require process isolation according to the official runtime.

## Order lifecycle

Validation -> reserve worst-case inventory/capital -> enqueue new -> acknowledge -> zero or more fills -> terminal report. A cancel request changes the local state to cancelling but retains exposure. Confirmed cancellation releases it. If cancellation reaches the exchange before the original submission, a tombstone rejects the later arrival. Replace is cancel/ack/new, so a replacement loses queue priority and is independently checked against current limits. Market orders are IOC with a mandatory finite price collar.

Incoming self-crosses are cancelled at the exchange; the gateway also rejects crosses against own outstanding opposite orders. A kill switch rejects every new order, including potential reductions, and cancels existing orders. This is deliberately more conservative than permitting discretionary liquidation. Already matched or in-flight fills are accounted normally.

Identical new-command retries are idempotent at the exchange; a conflicting reuse of an order ID is rejected without generating a terminal report for the live order. A transport exception is treated as uncertain delivery. Reservations remain, new trading stops, and failed cancels are retried by later heartbeats. This is a typed simulator contract, not a claim of durable network recovery.

Risk is rechecked after every committed report, before every new order, and on fresh market observations. All pending orders contribute to worst-case exposure, including during cancellation. Capital reserves full collateral at the largest marked/order price, potential entry loss at the order collar, and positive fees rounded upward per lot for every pending order. Rebates never increase pretrade capacity. Integer/Fraction arithmetic preserves half-tick equity and large-value comparisons. Losses are marked using the last valid observed midpoint when newer data is unavailable; sudden gaps can still breach reactive limits.

Older or malformed snapshots cancel quotes and cannot move the accepted market clock backwards. Feature ingestion requires contiguous trade sequences; a gap in the 4,096-trade exchange history produces an explicit `trade_sequence_gap` diagnostic and no quotes. Recovery requires replay of the missing trades or an external resynchronization policy, rather than quietly using incomplete flow. Runtime conservation and book checks use explicit exceptions and remain active under `python -O`.

## Data structures and cost

| Operation | Structure | Complexity |
|---|---|---|
| Find order | Hash map | Expected O(1) |
| Add existing level | FIFO OrderedDict | Expected O(1) |
| New/remove price level | Sorted Python list + bisect | O(L) movement |
| Cancel order | ID lookup + FIFO removal | O(1), plus O(L) if level becomes empty |
| Match | Best-price FIFO traversal | O(F + removed-level costs) |
| Schedule/pop event | Binary heap | O(log E) |
| Snapshot | Depth traversal + new trades | O(displayed orders + new trades) |
| Features | Bounded moment windows + one-second trade window | O(new fills/trades + bounded recent window) |
| Accounting | Integer arithmetic + Fraction cost basis | Usually small, but rational bit complexity grows with fills |

L is live price levels, F fills, E queued events. Ledger deduplication, tombstones, order IDs and audit records persist for the whole finite session: O(total events). This is not an indefinite live service. A long-running deployment would checkpoint and prune only beyond acknowledged replay watermarks.

## Adapter boundary

`adapters.protocol.ExchangeAdapter` is the strategy-facing typed contract. `SimulatedAdapter` implements observe/portfolio/quotes/stop and replacement hysteresis. `ExecutionTransport` supplies the gateway with `now_ms`, registration, send and cancel; the gateway no longer depends on the simulator's event-loop implementation. There is no fake Yubi connector. Integrating another venue means implementing transport plus heartbeat, fee, sequence and recovery semantics while retaining the gateway and pure strategy interfaces. See tournament_integration.md.

`Config.resolved()` applies the named latency-race scenario consistently to direct API, CLI and benchmark calls; effective settings are saved with results. Samples, benchmark manifests, test XML and profiles carry the same portable source SHA-256. Verification rejects artifacts built from a different source version.
