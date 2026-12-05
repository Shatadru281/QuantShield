# Mathematical foundations and measurement definitions

## Units and accounting

One accounting unit is 0.0001 unspecified currency unit. Default tick value is 100 accounting units (0.01 currency), price is an integer number of ticks, quantity an integer number of shares divisible by `lot`. Initial price 10,000 ticks therefore means 100 currency units. Fees are integer parts-per-million of actual executed notional, rounded to nearest accounting unit with halves away from zero. Negative maker fees implement rebates. No exchange-specific currency or fee is implied.

For signed fill quantity d and execution price P in accounting units: cash' = cash - dP - fee; inventory' = inventory + d. Average acquisition cost uses exact rational arithmetic. Closing a long realizes quantity times (sell price - average cost); closing a short reverses the sign. Position reversals establish a new basis at execution price. Net equity = cash + inventory × public midpoint × tick value. The invariant equity - starting capital = realized + unrealized - fees is checked exactly. Midpoints are integer or half-ticks, exactly representable. Drawdown is peak observed equity minus current equity; the reported maximum is the largest observed drop.

Terminal inventory is marked at the last valid public midpoint, not sold at that midpoint. Reports include residual inventory and a separate indicative three-tick-plus-taker-fee liquidation cost, which is not deducted from reported PnL and is not a simulated liquidation. A stale final mark can understate economic loss; no hidden fundamental price is used to make results look better. Inventory holding time measures continuous nonzero position spells, not FIFO-lot age.

## Avellaneda–Stoikov approximation

Reservation price r = S - qγσ²τ. Total base spread δ = γσ²τ + (2/γ) log(1 + γ/k). S and r are ticks; σ is ticks per square-root second; τ is seconds; γ and k are inverse ticks with shares counted as dimensionless instrument units. `FeatureEngine` estimates σ from sample variance of midpoint increments divided by square-root elapsed seconds. `horizon` uses the smaller of configured control horizon and time remaining in the session. `log1p` and the γ/k -> 0 limit keep the liquidity term stable. Invalid/overflowing parameters produce no quote.

This is an established approximation, not a new optimality result. The original model assumes Brownian midprices, exponential utility and distance-dependent Poisson executions. Here execution comes from a discrete FIFO queue with competing agents, fixed lots, fees and latency. Spread/center bounds, passive-price constraints, asymmetric toxicity changes and quantity adaptation break the original model's exact assumptions. After rounding, the pair is projected jointly onto integer prices, passive constraints and the configured minimum/maximum total spread. The center may shift during this projection; infeasible pairs produce no quotes. k is configurable; it has not been fitted to real market data. [Avellaneda & Stoikov, 2008](https://doi.org/10.1080/14697680701381228).

## Public microstructure features

Midpoint = (best bid + best ask)/2; microprice = (ask × bid quantity + bid × ask quantity)/(bid quantity + ask quantity). Book imbalance = (bid quantity - ask quantity)/(bid quantity + ask quantity). These use top-of-book size. Depth totals the visible five levels per side.

For successive best bids b and asks a, OFI event contribution is I[b>=b_prev]qb - I[b<=b_prev]qb_prev - I[a<=a_prev]qa + I[a>=a_prev]qa_prev. QuantShield normalizes by current top depth and takes a bounded-window mean. Because observations are sampled, multiple between-snapshot book events may cancel out: this is a sampled proxy, not a tick-for-tick replication of the paper. [Cont, Kukanov & Stoikov, 2014](https://doi.org/10.1093/jjfinec/nbt003).

Aggressive buy/sell volume and trade intensity use the last second; cancellation rate uses change in the cumulative exchange counter divided by elapsed time. Momentum is midpoint change across the rolling window divided by seconds. Withdrawal compares current depth with trailing mean depth. A fill's signed markout is side × (future observed midpoint - execution price). It becomes a feature only at the first valid observation at or after the configured horizon. End-of-session unresolved markouts are censored and reported with coverage, never silently zero-labelled.

## Statistical toxicity

The detector combines normalized OFI, aggressive direction and volatility-scaled momentum into a signed directional component. Baseline severity, liquidity withdrawal, volatility and above-threshold intensity are common to both sides. Prior negative bid/ask markouts add side-specific severity. Clamp(common - direction + bid harm) protects bids from toxic selling; clamp(common + direction + ask harm) protects asks from toxic buying. Weights and normalization scales are configurable via `toxicity_model` in YAML. Scores are severity heuristics, not probabilities; no precision/recall or calibration claims are made.

V3 bounds risk aversion between γ and 4γ, widens each vulnerable side, reduces quantities by severity/volatility/inventory utilization, shortens refresh intervals and suspends quotes above threshold. Hysteresis checks price movement and size changes after a minimum interval. The gateway remains independent of the score. Inventory risk differs from information asymmetry: an informed counterparty can systematically trade just before prices move, even against a flat dealer. [Glosten & Milgrom, 1985](https://business.columbia.edu/faculty/research/bid-ask-and-transaction-prices-specialist-market-heterogeneously-informed-traders).

## Metrics and uncertainty

- Gross PnL = net PnL + fees, including rebates with their sign. Net PnL is terminal equity minus initial capital.
- Session Sharpe = mean(Δequity / starting capital) / sample standard deviation × sqrt(number of samples). Observations are normally 100 ms plus the final drain observation; this is a session statistic, not an annualized investment Sharpe. Autocorrelation and short sessions limit interpretation.
- Fill rate = executed share quantity / submitted share quantity, including eventually cancelled orders in the denominator. Liquidity uptime is the fraction of decision observations with at least one actual resting own quote; two-sided uptime is separate.
- Competitiveness is mean distance in ticks between resting own quotes and visible best quotes, conditional on quoting. A strategy's own best quote can make its distance zero. These are sampled, not continuously integrated measurements.
- Adverse-selection loss sums negative matured signed markouts × quantity × tick value. It is an overlapping diagnostic, not an additional charge against PnL.
- Paired PnL differences use the same exogenous seed and regime. For aggregate intervals, regime differences are averaged per seed before a 95% Student-t interval; this avoids treating correlated regimes under one seed as independent replications. Five seeds provide weak tail evidence. Intervals are descriptive, without multiple-comparison adjustment.
- Decision latency includes feature update, strategy, and adapter/gateway submission work. Matching throughput is a separate synthetic OrderBook-only microbenchmark; it excludes reports, network and accounting. cProfile timings are separated from unprofiled wall-clock measurements. Memory reports distinguish traced Python allocations from full process RSS.

## Verified bibliography

1. Marco Avellaneda and Sasha Stoikov. *High-frequency trading in a limit order book*. Quantitative Finance 8(3), 217–224, 2008. DOI 10.1080/14697680701381228. [Author PDF](https://math.nyu.edu/inmemoriam/avellaneda/HighFrequencyTrading.pdf).
2. Rama Cont, Arseniy Kukanov and Sasha Stoikov. *The Price Impact of Order Book Events*. Journal of Financial Econometrics 12(1), 47–88, Winter 2014; online June 2013. DOI 10.1093/jjfinec/nbt003. [Publisher](https://academic.oup.com/jfec/article-abstract/12/1/47/816163?login=false).
3. Lawrence R. Glosten and Paul R. Milgrom. *Bid, Ask and Transaction Prices in a Specialist Market with Heterogeneously Informed Traders*. Journal of Financial Economics 14(1), 71–100, 1985. DOI 10.1016/0304-405X(85)90044-3. [Author institution](https://business.columbia.edu/faculty/research/bid-ask-and-transaction-prices-specialist-market-heterogeneously-informed-traders).
4. Thomas Ho and Hans R. Stoll. *Optimal dealer pricing under transactions and return uncertainty*. Journal of Financial Economics 9(1), 47–73, 1981. DOI 10.1016/0304-405X(81)90020-9. [Publisher](https://www.sciencedirect.com/science/article/pii/0304-405X%2881%2990020-9). Foundational inventory-pricing work, not a QuantShield invention.
5. David Byrd, Maria Hybinette and Tucker Hybinette Balch. *ABIDES: Towards High-Fidelity Multi-Agent Market Simulation*. SIGSIM-PADS '20, 2020. DOI 10.1145/3384441.3395986. [Author research paper](https://arxiv.org/abs/1904.12066), [proceedings manuscript](https://par.nsf.gov/servlets/purl/10185795). It motivates event-driven agent/latency separation; QuantShield is a smaller independent implementation, not ABIDES or a validated replacement.

The original engineering contribution is the integration of a causal public-state boundary, pending-risk lifecycle, report sequencing, exact reconciliation and reproducible adversarial evaluation. No established mathematical algorithm is claimed as original.
