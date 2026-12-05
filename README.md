# QuantShield

**A deterministic market-making simulator with adaptive quoting, toxic-flow detection, and independent risk controls.**

QuantShield implements **Problem 3 — Adversarial Market-Making Agent** from the Yubi Engineering Campus Challenge. It provides a simulated exchange, three market-making strategies, competing participants, exact portfolio accounting, automated correctness checks, and a Streamlit dashboard.

A market maker posts a **bid** to buy and an **ask** to sell. The difference is the spread. Earning that spread is uncertain: only one side may fill, prices can move against the position, and transaction fees reduce returns. QuantShield makes these trade-offs observable and reproducible.

> All trading is simulated. The measured adaptive strategy reduces drawdown and inventory substantially, but the fixed-spread baseline earns more on average in the current synthetic benchmark. Official tournament compatibility remains unverified because its API and scoring specification have not been supplied.

## Contents

- [Quick start](#quick-start)
- [Run in VS Code](#run-in-vs-code)
- [Architecture](#architecture)
- [Order lifecycle](#order-lifecycle)
- [Trading strategies](#trading-strategies)
- [Risk and accounting](#risk-and-accounting)
- [Configuration](#configuration)
- [Commands and output files](#commands-and-output-files)
- [Using the dashboard](#using-the-dashboard)
- [Testing and verification](#testing-and-verification)
- [Benchmark results](#benchmark-results)
- [Performance and scaling](#performance-and-scaling)
- [Docker](#docker)
- [Repository layout](#repository-layout)
- [Troubleshooting](#troubleshooting)
- [Limitations and submission status](#limitations-and-submission-status)

## Quick start

### Requirements

- **Python 3.11**. Verification used Python 3.11.14; other Python minor versions are outside the pinned environment.
- Internet access for the first dependency installation. Simulations run locally after installation.
- Docker Desktop/Engine only if you choose the container workflow.

Run commands from the **QuantShield repository root**, where `pyproject.toml` and `scripts/` are located.

To build the environment and run the backend sample:

```powershell
python scripts/run.py sample
```

The launcher creates `.venv`, installs dependencies from the hash-locked core requirements, installs the project, and runs **fixed**, **as**, and **adaptive** strategies for 1,200 market steps each. Their results are written to `results/sample/`.

To start the interactive dashboard:

```powershell
python scripts/run.py dashboard
```

Open **[http://localhost:8501](http://localhost:8501)**. Keep the terminal open while using the dashboard; press **Ctrl+C** to stop it. The first dashboard launch installs the larger full dependency set, including Streamlit, Pandas, and Plotly, and can take several minutes.

On macOS/Linux, use a Python 3.11 executable such as `python3.11` in place of `python` if necessary. No virtual-environment activation or GNU Make is required for launcher commands.

## Run in VS Code

1. Choose **File → Open Folder** and select the `QuantShield` folder, not its parent or the ZIP file.
2. Open **Terminal → New Terminal**.
3. Check the Python version and launch the application:

   ```powershell
   python --version
   python scripts/run.py dashboard
   ```

4. After environment setup, choose **Ctrl+Shift+P → Python: Select Interpreter**. Select `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on macOS/Linux. Install the Microsoft Python extension if that command is unavailable.
5. Open the URL printed in the terminal. Use the dashboard's **Run simulation** button after changing its controls.

On Windows, `py -3.11 scripts/run.py dashboard` is an alternative when `python` is not on PATH or selects a different version. For backend-only work, replace `dashboard` with `sample`, `test`, or `stress`.

## Architecture

![QuantShield architecture: simulator, public observations, quoting, risk checks, execution reports, accounting and recorded results](docs/architecture.svg)

The backend is a **Python package running in one process per simulation**. The CLI and Streamlit application both call `run_simulation(config)` directly. There is no separate REST server, database, broker service, or API key to configure. JSON and CSV files provide the recorded outputs.

### Components and responsibilities

| Component | Main implementation | Responsibility |
|---|---|---|
| Composition root | [simulation/runner.py](src/quantshield/simulation/runner.py) | Creates participants and components, advances time, records observations, and checks conservation at shutdown. |
| Market generator | [simulation/scenarios.py](src/quantshield/simulation/scenarios.py) | Produces seeded price paths, regimes, shocks, and opposing order flow. |
| Event loop | [core/events.py](src/quantshield/core/events.py) | Executes events by simulated time and insertion sequence, making equal-time races reproducible. |
| Order book and exchange | [exchange/book.py](src/quantshield/exchange/book.py), [exchange/engine.py](src/quantshield/exchange/engine.py) | Match orders by price and FIFO priority; apply latency, fees, IOC collars, and self-trade prevention; emit public trades and execution reports. |
| Public data models | [core/models.py](src/quantshield/core/models.py) | Define immutable snapshots, orders, quotes, trades, fills, and reports with validation boundaries. |
| Feature engine | [analytics/features.py](src/quantshield/analytics/features.py) | Maintains rolling volatility, flow, depth, microprice, momentum, and matured fill markouts. |
| Toxicity model | [analytics/toxicity.py](src/quantshield/analytics/toxicity.py) | Estimates separate bid-side and ask-side adverse-selection severity. |
| Strategies | [agents/strategies.py](src/quantshield/agents/strategies.py) | Convert public observations, features, and portfolio state into quote intentions. |
| Adapter | [adapters/simulated.py](src/quantshield/adapters/simulated.py) | Reconciles desired quotes with pending orders using refresh thresholds and cancel/acknowledge/new replacement. |
| Risk gateway | [risk/gateway.py](src/quantshield/risk/gateway.py) | Reserves exposure before dispatch, validates sequenced reports, enforces limits, and owns the account ledger. |
| Ledger | [accounting/ledger.py](src/quantshield/accounting/ledger.py) | Tracks cash, inventory, fees, exact cost basis, realized/unrealized PnL, and drawdown. |
| Evaluation and UI | [benchmarks/evaluate.py](src/quantshield/benchmarks/evaluate.py), [dashboard/app.py](dashboard/app.py) | Produce measured comparisons, exported artifacts, and interactive replay. |

### How one simulation step works

1. The event loop processes orders, cancels, and reports due at the next observation time. Every account gateway receives a heartbeat.
2. The scenario advances its market state. The runner obtains a public book snapshot and new trades; opposing participants submit their actions through their own gateways.
3. QuantShield's gateway observes the snapshot and updates risk checks. The feature engine consumes only valid, ordered public information.
4. The selected strategy proposes prices and quantities. The adapter decides which orders need submission or cancellation.
5. The gateway validates every new order and reserves its worst-case exposure before the exchange receives it. Configured delays determine when it reaches matching.
6. Sequenced reports return through the gateway. Valid fills update the ledger exactly once; terminal acknowledgements release reservations. Recorded observations feed the metrics and dashboard.

The **latent fundamental price and informed-participant identity never enter the strategy's public inputs**. The strategy receives only `Snapshot`, `PortfolioView`, and `Features`. Historical markout labels become available only after their observation horizon has elapsed, preventing look-ahead in quoting decisions.

A single writer owns exchange state. Independent benchmark sessions may run in separate processes, but a single exchange does not use concurrent matching threads. Python object privacy is an application boundary, not a security sandbox for hostile strategy code.

## Order lifecycle

```mermaid
sequenceDiagram
    participant S as Strategy
    participant A as Adapter
    participant G as Risk gateway
    participant E as Exchange
    participant L as Ledger
    S->>A: Desired bid and ask
    A->>G: New order intent
    G->>G: Validate limits and reserve exposure
    G->>E: Dispatch after approval
    Note over G,E: Configured execution latency
    E-->>G: Sequenced acceptance
    E-->>G: Partial or full fill
    G->>G: Validate message before committing sequence
    G->>L: Apply unique execution
    G->>G: Reduce remaining quantity and recheck risk
    A->>G: Cancel old quote
    G->>E: Cancel request
    Note over G,E: Reservation remains until acknowledgement
    E-->>G: Terminal acknowledgement
    G->>G: Release remaining reservation
    A->>G: Replacement intent on a later reconciliation
```

Replacement is **cancel → acknowledgement → new order**. It loses queue priority and can leave a temporary quoting gap. A cancel request alone never releases pending exposure: the old order could still fill before cancellation reaches the exchange.

Limit orders may rest; market orders are IOC orders with a mandatory protection price. Unfilled IOC quantity does not remain in the book. A cancel-before-new tombstone prevents a delayed submission from resurrecting a cancelled order. Identical new-command retries are idempotent; conflicting reuse of an ID is rejected.

## Trading strategies

| Version | CLI/config name | Behaviour | Main trade-off |
|---|---|---|---|
| V1: fixed spread | `fixed` | Quotes a configured distance around the observed midpoint with fixed size. | Simple and active, but accumulates more inventory and adverse-selection exposure. |
| V2: Avellaneda–Stoikov | `as` | Adjusts the quote centre for inventory and spread for volatility, risk aversion, and time remaining. | Model assumptions differ from execution in a competing FIFO book. |
| V3: adaptive | `adaptive` | Adds directional toxicity, variable size, spread adjustments, faster refresh, and vulnerable-side suspension. | Reduces participation and risk; can sacrifice profitable fills. |

V2 uses the approximation:

```text
reservation_price = midpoint - inventory × gamma × sigma² × tau
base_total_spread = gamma × sigma² × tau + (2 / gamma) × log(1 + gamma / k)
```

`gamma` controls risk aversion, `sigma` is volatility in ticks per square-root second, `tau` is remaining control horizon in seconds, and `k` controls the assumed decay of execution intensity with quote distance. Positive inventory lowers the quote centre, encouraging sales and discouraging further purchases.

V3 combines order-flow imbalance, aggressive trade direction, momentum, depth withdrawal, volatility, intensity, and matured markouts. Bid and ask scores can differ: heavy selling can threaten a resting bid, while heavy buying can threaten an ask. These bounded scores are **severity measures, not calibrated probabilities**.

Rounded quote pairs are jointly constrained to positive integer prices, passive prices relative to the current book, and configured minimum/maximum total spread. This projection can shift the centre. No quote is produced when constraints cannot be satisfied. A subsequent book move during latency can still change execution conditions.

The statistical model is implemented; optional ML and RL are excluded because no measured learning benefit has been established. See [mathematical foundations](docs/mathematical_foundations.md) for model assumptions, metric definitions, and research references.

## Risk and accounting

### Independent risk controls

Every participant submits through a gateway; strategies cannot directly invoke matching.

| Control | Enforcement |
|---|---|
| Order size and pending-order count | Reject orders exceeding configured limits. |
| Inventory | Include current inventory and every outstanding order, including cancelling orders. |
| Exposure | Recheck worst-case pending exposure against marked/order prices. |
| Capital | Reserve full collateral, possible adverse entry at the collar, and positive fees rounded upward per lot. Rebates do not increase pretrade capacity. |
| Loss and drawdown | Recheck after committed reports, before new orders, and on fresh observations. |
| Stale/invalid observations | Cancel quotes and reject new orders until usable data is available. |
| Report integrity | Validate identity, state transition, side, quantity, lot, price, fee, and timestamp before accounting or sequence advancement. |
| Missing or conflicting reports | Buffer bounded reordering; stop trading on excessive gaps, heartbeat timeouts, or integrity faults. |
| Transport uncertainty | Retain reservations when send/cancel delivery is uncertain; retry failed cancels on later heartbeats. |
| Kill switch | Block all new orders and request cancellation; continue accounting for valid in-flight fills. |

For inventory `q`, pending buy quantity `B`, and pending sell quantity `S`, the possible inventory interval is:

```text
[q - S, q + B]
```

For example, inventory 10 with 8 shares of pending buys and 6 of pending sells reserves the interval **[4, 18]**. Cancelling those buys leaves the upper bound at 18 until the terminal report is processed.

Default report buffering admits 512 sequence positions and times out after 5,000ms on the next heartbeat/action. The simulator polls every step. Exact duplicate executions are ignored; conflicting duplicates latch a fault. Ordinary recovery cannot clear an integrity fault—an actual venue adapter would need explicit replay and reconciliation.

### Exact accounting and units

| Quantity | Representation / default |
|---|---|
| Price | Positive integer ticks; initial price 10,000 ticks |
| Quantity | Integer shares, subject to the configured lot; default lot 1 |
| Cash and fees | Integer accounting units; 10,000 units = 1 currency unit |
| Tick value | 100 accounting units = 0.01 currency per share |
| Starting capital | 1,000,000,000 accounting units = 100,000 currency |
| Time | Integer simulated milliseconds |
| Average cost and marked equity | Exact rational arithmetic where fractional values occur |

The ledger maintains:

```text
net PnL = realized gross PnL + unrealized PnL - fees
net PnL = cash + inventory × marked price × tick value - starting capital
```

Fees are configured in parts per million of executed notional and rounded half away from zero per fill. Negative fees represent rebates. Terminal inventory is valued at the last valid observed midpoint; it is **not automatically liquidated**. A separate liquidation-cost estimate is indicative, not an executed outcome. Price gaps can exceed reactive loss thresholds despite correct pretrade checks.

## Configuration

Use [configs/default.yaml](configs/default.yaml) for the sample, [configs/benchmark.yaml](configs/benchmark.yaml) for evaluation, and [configs/stress.yaml](configs/stress.yaml) for the longer latency-race scenario. Missing settings use defaults from [core/config.py](src/quantshield/core/config.py).

A minimal custom file can contain:

```yaml
seed: 1
steps: 1200
step_ms: 100
strategy: adaptive
regime: normal
execution_latency_ms: 15
cancel_latency_ms: 25
maker_fee_ppm: 20
taker_fee_ppm: 80
risk:
  max_inventory: 40
  max_order: 8
  max_orders: 8
  stale_ms: 1500
quoting:
  quantity: 4
  gamma: 0.03
  k: 0.45
  horizon_s: 10.0
  refresh_ms: 300
```

After setup, run a chosen configuration from PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts/entry.py quantshield run --config configs/default.yaml --seed 7 --steps 600 --output results/local-example
```

On macOS/Linux, replace the executable with `.venv/bin/python`. `scripts/entry.py` ensures the project and environment packages take precedence over accidentally shadowing files near a Python installation.

Supported regimes are `normal`, `bull`, `bear`, `sideways`, `high_volatility`, `low_liquidity`, `toxic`, `flash_crash`, `spread_expansion`, `transitions`, `extreme_arrivals`, and `latency_race`. The race regime enforces minimum order/cancel delays of 170/250ms, report jitter of at least 80ms, and duplicate reports; larger configured delays are retained. Effective settings are saved with results.

Opponents include noise, informed, momentum, mean-reversion, aggressive, and burst takers, plus depth-providing, fixed-spread, and inventory-aware competing makers. Their activation and sizing are configurable under `participants`.

## Commands and output files

| Task | Command | Output |
|---|---|---|
| Build and sample | `python scripts/run.py sample` | `results/sample/{fixed,as,adaptive}/` |
| Dashboard | `python scripts/run.py dashboard` | Local Streamlit application |
| Full dependencies | `python scripts/run.py install` | Project `.venv` |
| Tests | `python scripts/run.py test` | Pytest output and `results/reports/tests.xml` |
| Benchmark and ablations | `python scripts/run.py benchmark` | `results/benchmarks/` and `results/figures/` |
| 12,000-step stress | `python scripts/run.py stress` | `results/stress/` |
| Profile 1× and 10× | `python scripts/run.py profile` | `results/reports/performance.json` and profile reports |
| Submission structure | `python scripts/check_submission.py` | Eight-section/800-word validation and missing-metadata notice |

Each saved simulation contains `run.json`, `metrics.json`, `timeseries.csv`, and nonempty fill/order tables. The full JSON includes the effective configuration, observations, fills, report history, and metrics. Financial outputs use accounting units unless a label explicitly says currency. Timing measurements naturally vary between runs; logical hashes exclude decision timings.

Development commands can overwrite the corresponding local evidence files. To retain the packaged evidence while experimenting, use the direct CLI with a separate `--output results/local-...` destination. `scripts/generate_verification.py` consolidates existing measurements and rejects stale source fingerprints; it does not execute the tests or benchmarks itself.

## Using the dashboard

Choose a strategy, regime, random seed, number of steps, inventory limit, and order latency in the sidebar, then click **Run simulation**.

| Tab | What to inspect |
|---|---|
| Market replay | Midpoint and actual resting quotes, visible depth, PnL, cash, and inventory at a selected observation. |
| Risk & toxicity | Separate bid/ask severity, inventory limits, rejection counts, and observed markout coverage. |
| Strategy comparison | Previously generated benchmark summaries and paired comparisons. Run the benchmark command to refresh these files. |
| Execution audit | Fills, sequenced acknowledgements, full metrics, and JSON/CSV downloads. |

The dashboard executes the same simulation backend as the CLI. Changing a control does not change the recorded run until **Run simulation** is pressed. Comparison data comes from the benchmark file and is separate from the currently selected replay.

## Testing and verification

The current backend evidence records **121 passing tests on Windows and 121 in Linux Docker**, with zero failures or skips. Three deterministic Hypothesis property tests exercise **360 generated examples per platform**. These examples are included within the test suite, not additional named tests.

Coverage includes FIFO priority, partial fills, cash/asset/PnL conservation, fees and rebates, worst-case collateral under fragmented fills, cancellation races, duplicate/reordered reports, report timeouts, malformed data, causal feature windows, strategy constraints, reproducibility, and dashboard controls. Runtime invariants remain active under `python -O`.

The backend audit initially exposed **25 failing regression cases**. Corrections are recorded with captured failure evidence and a fresh benchmark comparison. Tests establish the behaviour of exercised paths, not universal correctness or production certification.

- [Verification summary](results/reports/verification.json)
- [Backend audit](results/reports/backend-audit.json)
- [Windows test XML](results/reports/tests.xml) and [Linux test XML](results/reports/container-tests.xml)
- [AI assistance audit](docs/ai_assistance_log.md)

CI is configured for Windows/Linux tests, samples, and a Linux container check. Local platform results are included; no remote CI execution is claimed. Dependencies use complete version/hash locks, and the Docker base is pinned by digest.

## Benchmark results

Evaluation uses **180 main runs**: three strategies × twelve regimes × five held-out seeds (1001–1005). Another **80 ablations** remove four features individually across four regimes and five seeds. Each session has 600 observations spaced 100ms apart.

Development seeds are 1–19; 101–119 are reserved for calibration. Strategy parameters were frozen before held-out evaluation. The subsequent correctness audit intentionally changes 180 of 260 logical paths; 80 remain identical. Parameters were not tuned to improve the held-out results. Earlier optimization-parity evidence applies to the prior solution only.

| Strategy | Mean net PnL, currency | Mean max drawdown, currency | Mean absolute inventory, shares | Quantity fill rate |
|---|---:|---:|---:|---:|
| V1 fixed | 20.1478 | 7.0890 | 19.0417 | 77.90% |
| V2 AS | 6.0112 | 7.0597 | 1.7668 | 35.01% |
| V3 adaptive | 4.1697 | 0.4528 | 0.4003 | 15.94% |

V3's paired mean PnL difference from V1 is **−15.9781 currency**, with a descriptive 95% interval **[−21.6953, −10.2609]** across five seed-level regime averages. V3 leads in the extreme-arrivals regime and trails V1 in the other eleven regime means. It carries less inventory and has lower drawdown, but fills fewer submitted shares. This supports a risk/participation trade-off, not a claim of superior profitability.

Fill rate is executed quantity divided by submitted quantity. Adverse-selection loss measures negative observed fill markouts; not every late-session fill reaches its markout horizon. The reported session Sharpe is not annualized. Terminal wealth includes marked inventory rather than guaranteed liquidation proceeds.

Explore [raw runs](results/benchmarks/runs.csv), [paired intervals](results/benchmarks/paired.csv), [matched ablations](results/benchmarks/ablations.csv), [benchmark JSON](results/benchmarks/benchmark.json), and the offline [strategy](results/figures/strategy_comparison.html) and [paired-comparison](results/figures/paired_comparison.html) plots. Ablation means cover only four regimes and must be compared with matched full-V3 runs, not pooled twelve-regime means.

## Performance and scaling

Measurements below are observations from the verified machine, not guarantees for other hardware or networks.

| Measurement | Recorded result | Scope |
|---|---:|---|
| Fresh environment build + three-strategy sample | 91.689s | Windows; package downloads already cached |
| Warm build + sample | 15.979s | User's Python launcher, prepared environment |
| Docker build + sample | 20.334s | Running daemon and cached dependency layers |
| 1,200-step adaptive simulation | 2.331s | Isolated wall-clock run |
| 12,000-step adaptive simulation | 21.667s | 10× workload |
| Decision mean / P50 / P95 / P99 | 104.0 / 66.5 / 265.3 / 318.3µs | Features, strategy, and quote reconciliation/gateway work in the 1× run |
| Matching throughput | About 281,258 order operations/s | 200,000 insert/match operations; excludes network, gateway, and ledger |

The verified fresh-environment sample meets the assignment's three-minute target on this machine with cached downloads. An earlier uncached bootstrap took 174.401s on an earlier implementation; that is not a final-version cold-cache guarantee. First-time full dashboard installation is a different, larger workload.

The exchange uses a heap event queue, order-ID maps, sorted price levels, and FIFO ordered dictionaries. Order lookup is expected O(1); adding/removing price levels can cost O(L), where L is the number of levels. Profiling identifies frequent gateway checks, collateral calculation, and rational accounting as major costs. Audit records, order IDs, tombstones, and deduplication history grow with session length.

See [measured profiles](results/reports/performance.json) and [design decisions](docs/design_decisions.md) for the 10× bottleneck and proposed remedies, including replay-safe history pruning, durable journaling, and alternative price-level structures.

## Docker

With Docker Desktop/Engine running, build and run the core sample:

```powershell
docker build -t quantshield:1.0 .
docker run --rm quantshield:1.0
```

The Windows one-command wrapper is:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/docker-run.ps1
```

For tests or the dashboard, build the full tooling image:

```powershell
docker build --build-arg INCLUDE_TOOLS=1 -t quantshield:tooling .
docker run --rm quantshield:tooling python -m pytest -q
docker run --rm -p 127.0.0.1:8501:8501 quantshield:tooling python -m streamlit run dashboard/app.py --server.address 0.0.0.0 --server.headless true --browser.gatherUsageStats false
```

The last command exposes the dashboard on the host's loopback interface. The container image excludes recorded `results/`, so run or mount benchmark artifacts if you want its comparison tab populated. Generated container files are ephemeral when using `--rm` unless a volume is mounted. Cold image/package downloads are network-dependent.

## Repository layout

```text
QuantShield/
├── README.md                    Setup, architecture and measured behaviour
├── SUBMISSION.md                Official eight-section report
├── REQUIREMENTS.md              Assignment/master-prompt traceability
├── IMPLEMENTATION_PLAN.md       Milestones and external gates
├── pyproject.toml               Package metadata and entry point
├── requirements-core.lock       Pinned core environment with hashes
├── requirements.lock            Pinned full environment with hashes
├── Dockerfile                   Reproducible container
├── configs/                     Default, benchmark and stress settings
├── scripts/                     Bootstrap, entry and evidence utilities
├── src/quantshield/
│   ├── core/                    Data models, configuration, event loop
│   ├── exchange/                FIFO book and delayed exchange
│   ├── accounting/              Exact portfolio ledger
│   ├── risk/                    Mandatory order/report gateway
│   ├── adapters/                Strategy and transport contracts
│   ├── agents/                  Fixed, AS and adaptive strategies
│   ├── analytics/               Features, toxicity and metrics
│   ├── simulation/              Scenarios and composition root
│   ├── benchmarks/              Evaluation, ablations and profiling
│   └── provenance.py           Portable source fingerprint
├── dashboard/                   Streamlit application
├── tests/                       Unit, integration, property and stress checks
├── results/                     Samples, benchmarks, figures and reports
├── docs/                        Architecture, mathematics, audit and defense
└── .github/workflows/            CI definition
```

The main stack is Python 3.11, NumPy, SciPy, and PyYAML. Optional UI/analysis uses Streamlit, Pandas, and Plotly. Verification uses Pytest, Hypothesis, and psutil. No GPU, paid API, external LLM runtime, or broker SDK is required.

## Troubleshooting

| Symptom | What to do |
|---|---|
| `python` not found or wrong version | On Windows use `py -3.11`; otherwise select an installed Python 3.11 executable. |
| `scripts/run.py` cannot be found | Open the extracted `QuantShield` folder and run from its root. |
| First dashboard run appears slow | Allow package installation to finish. Plotly and other full-environment packages contain many files; later runs reuse the environment. |
| Missing Streamlit/Pandas/Plotly | Run `python scripts/run.py dashboard` or `python scripts/run.py install` rather than launching through an unrelated interpreter. |
| Port 8501 already in use | Open the existing local app or stop its terminal with Ctrl+C. For another instance, use the alternate-port command below. |
| PowerShell blocks virtual-environment activation | Activation is unnecessary; use the launcher or the environment executable directly. |
| Unexpected local file shadows NumPy or another package | Use `scripts/run.py` or `scripts/entry.py`, which prioritizes the project environment. |
| Comparison tab has no results | Run `python scripts/run.py benchmark`; container images do not include precomputed results. |
| No quotes / low fill rate | Check invalid or stale market data, risk rejections, toxicity suspension, and the effective configuration before changing parameters. |
| Verification reports stale evidence | Regenerate the affected artifacts against the same source revision; do not edit fingerprints to force a match. |

Alternate local dashboard port, after full dependency setup:

```powershell
.\.venv\Scripts\python.exe scripts/entry.py streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8502 --browser.gatherUsageStats false
```

## Limitations and submission status

This is a finite-session research simulator. Its synthetic liquidity and price paths are not calibrated to a real venue. It has no persistent crash recovery, automatic missing-packet replay, multi-asset margin, auctions, hidden liquidity, or live broker integration. A trade gap in the bounded public trade journal suppresses quotes rather than silently using incomplete flow. A real transport would require heartbeat, fee, sequencing, and reconciliation conformance tests.

The supplied assignment does not provide a tournament endpoint, authentication scheme, event schema, or scoring API. The repository therefore provides typed `ExchangeAdapter` and `ExecutionTransport` contracts plus a working simulator implementation. Tournament interoperability is an open integration task.

Candidate name, institution/roll, and repository URL remain **UNSET**. The PDF states **Sunday, 17:00 IST**, without a calendar date; December 6, 2026 remains provisional. The submission report identifies a verified solution ancestor, while the external freeze manifest records the final commit and archive hash to avoid commit self-reference. No remote publication or coordinator message has been performed. The current evidence is local; final submission requires the missing metadata, confirmed deadline/API, and human review.

Further reading: [architecture details](docs/architecture.md), [mathematical foundations](docs/mathematical_foundations.md), [design decisions](docs/design_decisions.md), [requirement mapping](REQUIREMENTS.md), [AI audit](docs/ai_assistance_log.md), [60-question technical defense](docs/technical_defense.md), and [tournament integration/freeze procedure](docs/tournament_integration.md).
