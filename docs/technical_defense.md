# Technical defense guide

## Begin with the economic problem

A market maker advertises a bid to buy and an ask to sell. If both execute at unchanged fair value, the spread can cover fees and earn a profit. They may not execute together: inventory exposes the dealer to price moves. An informed trader may buy just before the price rises or sell just before it falls, making apparently attractive spread capture unprofitable. QuantShield treats quoting, inventory, adverse-selection inference and hard risk limits as separate concerns.

The baseline quotes a fixed distance from observed midpoint. V2 moves its reservation price against inventory and widens with variance/time. V3 adds public order-flow severity, asymmetric prices/sizes and refresh control. The gateway independently approves each intent. A more sophisticated formula can perform worse than a simple strategy because queue priority, fees and discrete liquidity violate its assumptions; the measured results demonstrate this.

## Walk the code in order

1. `core/config.py`: validated dataclasses and YAML assumptions; `core/models.py`: immutable public structures.
2. `core/events.py`: stable heap ordering; `exchange/book.py`: matching and cancellation; `exchange/engine.py`: latency, reports, fees and owner capabilities.
3. `accounting/ledger.py`: exact cash and rational cost basis; `risk/gateway.py`: reservation lifecycle, exposure limits and report sequence buffer.
4. `analytics/features.py`: bounded rolling moments and causal markouts; `analytics/toxicity.py`: directional severity.
5. `agents/strategies.py`: fixed, AS and adaptive strategy; `adapters/simulated.py`: hysteresis and cancel/ack/new replacement.
6. `simulation/scenarios.py`: privileged latent process and opposing event types; `simulation/runner.py`: dependency composition, observable snapshots, fills and assertions.
7. `analytics/metrics.py` and `benchmarks/evaluate.py`: independent offline measurement, paired comparisons and exports; `benchmarks/profile.py`: microbenchmarks and profiling.
8. `dashboard/app.py`: optional recorded-data terminal. `tests/` exercises boundaries, not dashboard-only correctness.

## Formulas to explain aloud

Cash' = cash - signed quantity × execution price - fee: a buy spends cash, a sell adds it, both pay fees. Equity = cash + qS; realized + unrealized - fees reconciles exactly to equity minus initial capital. Worst-case inventory is [q - all outstanding sells, q + all outstanding buys], including submissions and cancels not acknowledged yet.

AS r = S - qγσ²τ: positive inventory lowers the quote center, making sales more attractive. δ = γσ²τ + 2 log(1+γ/k)/γ: uncertainty/aversion increases the risk term; higher distance sensitivity reduces the liquidity term. γ -> 0 gives 2/k. Volatility is estimated in tick/√second units; horizon is seconds, capped by session time remaining. The center, spread and γ adjustments are bounded; tick rounding is outward.

Microprice weights the ask by bid quantity and the bid by ask quantity, moving toward the thin side. OFI measures changes in top-of-book supply/demand, including price moves. Directional toxicity combines OFI, aggressive volume and momentum; common severity measures withdrawal, volatility and intensity. A negative buy markout means the midpoint fell after purchase; a negative sell markout means it rose after sale. Future markouts cannot appear before they mature.

Session Sharpe divides mean sampled equity return by its sample standard deviation and scales by √N; no annualization is claimed. Paired intervals use same-seed V3 minus V1 PnL, aggregate regimes within seed, then use a Student-t interval over independent seeds. Negative markout loss is diagnostic and must not be subtracted again from already marked PnL.

## Concurrency, complexity and failure modes

One writer owns each exchange. Heap operations cost O(log E). Hash ID lookup and existing FIFO-level operations are expected O(1); sorted-list level insert/removal is O(L). Matching costs the fills visited plus level removal. Small visible depth makes simple structures defensible here; a balanced tree is the first alternative for many levels. Feature windows avoid scanning full session history. Lifetime deduplication and audit records still grow linearly; the session is finite.

A cancel can arrive before new, after partial fill, or after completion. Tombstones handle the first; reservations remain until ordered terminal acknowledgement in the others. Duplicate execution IDs cannot change balances twice. Out-of-order reports buffer until contiguous sequence. Missing sequences deliberately stall instead of guessing inventory. Price gaps can exceed a loss threshold; the gateway reacts but cannot undo external losses. Invalid/empty/stale data withdraws quotes; hard loss kills require explicit recovery conditions. No Python object capability is claimed to stop hostile code in the same process.

## Live modification exercise

Change `configs/default.yaml` quoting gamma or order quantity, explain the expected inventory/queue effect, and run unit strategies plus all risk tests. To add a venue adapter, implement the Protocol and map acknowledgements without changing strategy mathematics. To add a feature, prove its timestamp availability, include a deterministic reference case, and run development seeds first. To increase throughput, show a profiler trace before changing data structures. To alter risk limits, add a boundary and cancellation-race test before relaxing a check. Never tune on the submitted held-out suite during the demonstration.

## Interview questions and concise answers

1. **What does a market maker sell?** Immediacy/liquidity while accepting inventory and information risk.
2. **Why is spread capture not guaranteed profit?** One-sided fills, fees and adverse price moves can exceed the spread.
3. **What is adverse selection?** Counterparties trade when their information makes the quote unfavorable to the maker.
4. **How does it differ from inventory risk?** Inventory risk exists without informed traders; adverse selection conditions moves on who trades.
5. **Why compare three versions?** Isolate fixed quoting, mathematical inventory control, and adaptive public-flow protection.
6. **Why can V1 outperform V3?** More competitive quotes and greater fill participation can outweigh V3's reduced losses in this generator.
7. **What is the reservation price?** Inventory-adjusted value around which the dealer quotes.
8. **What does gamma control?** Risk aversion, affecting skew and risk spread.
9. **What are volatility units?** Ticks per square-root second, estimated from time-normalized increments.
10. **Why not use percentage volatility directly?** The formula prices in ticks; unmatched units produce incorrect spreads.
11. **What is tau here?** Minimum of control horizon and session time remaining, in seconds.
12. **What is k?** Configured inverse-tick order-arrival distance sensitivity, not an estimated probability.
13. **What happens as gamma approaches zero?** The liquidity spread term approaches 2/k; use a stable limit.
14. **Why log1p?** It retains accuracy when gamma/k is tiny.
15. **Why cap the reservation shift?** Extreme variance/inventory otherwise produces unrealistic centers.
16. **How are quotes rounded?** Bids down and asks up to integer ticks, then clipped to passive prices.
17. **Does the maximum target spread always hold after rounding?** Yes. The rounded pair is projected jointly onto passive, integer-price and total-spread constraints. Projection may shift the quote center; infeasible pairs are suppressed.
18. **What is microprice?** Top-of-book size-weighted price leaning toward the thinner side.
19. **What is OFI?** Signed net supply/demand changes at best bid/ask, including price transitions.
20. **Is this exact event OFI?** No, it is a sampled normalized proxy; multiple events can offset between observations.
21. **How is trade intensity estimated?** Count public executions in a trailing one-second window.
22. **Are toxicity scores probabilities?** No, they are bounded severity heuristics without probability calibration.
23. **How is bid-side toxicity different?** Toxic selling threatens bids; toxic buying threatens asks.
24. **Why include old markouts?** Observed fill outcomes supply feedback about recent selection harm.
25. **How is future leakage prevented?** Only matured markouts from public observations enter features; latent state stays in the scenario component.
26. **What is censoring?** Fills without a valid observation after their horizon are omitted with coverage reported.
27. **Why avoid ML initially?** A small biased simulator can yield convincing but non-generalizing classifiers; establish causal baselines first.
28. **What split would ML need?** Chronological training/validation/test blocks and purge gaps covering feature and label overlap.
29. **How would RL remain safe?** It could choose bounded quote modifiers only; every order still crosses the independent gateway.
30. **Why integer ticks?** Exact order-price validity and no floating equality at matching boundaries.
31. **Why use Fraction for average cost?** Weighted entry price can be nonintegral while exact PnL reconciliation must remain possible.
32. **How are fees rounded?** Per fill, nearest accounting unit, halves away from zero; negative maker fees represent rebates.
33. **What invariant links PnL components?** Equity minus initial capital equals realized plus unrealized minus fees.
34. **How does closing a short work?** Realized profit is closing quantity times average sell basis minus buy price.
35. **What happens when a fill crosses through zero?** Close the old position and start the remainder at the new execution price.
36. **How is terminal inventory valued?** Last valid public midpoint, with residual shares and a separate indicative liquidation cost.
37. **Why count pending orders in risk?** They can fill before acknowledgement or cancellation.
38. **What are worst-case inventory bounds?** Current inventory minus pending sells and plus pending buys.
39. **Does a cancel request release capacity?** No; only ordered terminal acknowledgement does.
40. **What if cancel arrives before new?** An exchange tombstone rejects the late new order.
41. **How does replacement work?** Cancel, await acknowledgement, then validate/submit a fresh ID with new queue priority.
42. **How are duplicates handled?** Owner-local sequence deduplication plus independent execution-ID deduplication.
43. **What about reordered executions?** Buffer and process in exchange sequence so cost basis and risk stay consistent.
44. **What if a report is missing forever?** Processing stalls conservatively; production transport must retransmit/reconcile.
45. **How is self-trading prevented?** Gateway checks own opposite quotes; matching cancels an incoming self-cross.
46. **What does the kill switch do?** Blocks new orders and attempts cancellations while accounting for in-flight fills.
47. **Can a price gap violate max loss?** Yes; pretrade controls cannot cap external mark-to-market jumps.
48. **Why a single writer?** Stable causal order, simpler invariants and reproducibility without locks around book state.
49. **Where is parallelism used?** Independent seed/regime simulations in separate processes.
50. **Why sorted lists instead of a tree?** Low active level count favors simple structures; O(L) insertion is an explicit scaling limit.
51. **What persists with total events?** Order IDs, tombstones, execution dedupe and audit records; use safe watermark pruning for long runs.
52. **What is included in decision latency?** Feature update, strategy logic, adapter and gateway work; simulated wire delay is separate.
53. **What does matching throughput exclude?** Transport, feature computation, portfolio accounting and report delivery.
54. **Why are confidence intervals paired?** Same-seed exogenous conditions remove some nuisance variation between strategies.
55. **Why group regimes by seed?** Reusing one seed across regimes induces dependence; do not inflate independent sample size.
56. **Why no annualized Sharpe?** Short synthetic autocorrelated sessions do not justify extrapolating to investment-year performance.
57. **What did the actual AI bug teach?** Outgoing order validation is insufficient; inbound market data needs independent type/time/depth checks.
58. **What is unverified for Yubi?** Official API, exchange rules/scoring, candidate metadata and exact calendar cutoff.
59. **Why not embed the final SHA in its own commit?** Changing the file changes the hash; emit the frozen SHA externally after committing.
60. **What would you improve next?** Calibrate on separate development data, strengthen realistic counterparty incentives, and evaluate the profitability/protection frontier without reusing held-out seeds.
