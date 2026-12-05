# QuantShield

**An Adaptive Adversarial Market-Making Engine with Toxic Order Flow Detection and Invariant-Driven Risk Management.**

QuantShield implements Yubi Engineering Campus Challenge **Problem 3 — Adversarial Market-Making Agent** as a local, reproducible research system. It contains a working exchange, V1 fixed-spread baseline, V2 Avellaneda–Stoikov strategy, V3 adaptive strategy, independent risk gateway, adversarial scenarios, measured benchmarks and optional Streamlit terminal. All trading is simulated. There is no broker connection or internet requirement during simulations.

**Measured conclusion:** V3 reduces risk substantially but underperforms V1 on mean net PnL in this synthetic benchmark. It is not a proven tournament winner. Official API/scoring, candidate metadata and the exact calendar cutoff remain external submission gates.

## One command (Windows PowerShell, macOS/Linux with Python 3.11)

From this repository root:

```powershell
python scripts/run.py
```

This creates `.venv`, installs the hash-locked core environment, builds/installs QuantShield and executes all three strategies on the deterministic 1,200-step sample. Results appear in `results/sample/{fixed,as,adaptive}/`. The first install requires access to the public package index; subsequent runtime is local. Python **3.11.14** was verified; pyproject restricts the supported major/minor to 3.11. Final-code Windows setup in a fresh environment plus sample measured **91.689 seconds** with previously downloaded packages cached. An earlier uncached bootstrap measured 174.401 seconds, with little margin under the official 180-second requirement. Download speed and machine load can exceed that limit. Use a prepared environment or prebuilt container for evaluation. The cached Docker rebuild and sample measured **20.334 seconds**. See the final verification report for warm execution timing.

No GNU Make is required. Equivalent `make run` is included for environments that have it. The launcher prefers locked environment packages over accidental files next to a Windows Python executable.

## Run in VS Code

Open the **QuantShield** folder (the folder containing this README and `pyproject.toml`) with **File → Open Folder**. Use Python 3.11 and the Microsoft Python extension. Open **Terminal → New Terminal**, then run `python scripts/run.py dashboard`. The launcher creates the virtual environment, installs the locked dependencies and starts Streamlit; open `http://localhost:8501`. The first dashboard install needs an internet connection.

After setup, use **Ctrl+Shift+P → Python: Select Interpreter** and select `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux/macOS. Run `python scripts/run.py sample` for the backend simulation, `python scripts/run.py test` for tests, or `python scripts/run.py stress` for the large race scenario. Press **Ctrl+C** in the terminal to stop the dashboard. If `python` is not found, use `py -3.11` instead. If port 8501 is occupied, use the existing dashboard or launch another with `.venv\Scripts\python.exe scripts/entry.py streamlit run dashboard/app.py --server.port 8502`.

| Task | Command |
|---|---|
| Install full development/dashboard dependencies | `python scripts/run.py install` |
| Run default sample | `python scripts/run.py sample` |
| Run tests | `python scripts/run.py test` |
| Full held-out benchmark + ablations | `python scripts/run.py benchmark` |
| 10× latency/race stress | `python scripts/run.py stress` |
| Profile 1×/10× and matching | `python scripts/run.py profile` |
| Launch terminal | `python scripts/run.py dashboard` |
| Validate submission structure/word limit | `python scripts/check_submission.py` |

After installation, direct commands include `.venv\Scripts\python -m quantshield run --config configs/default.yaml` (Windows) or `.venv/bin/python -m quantshield run --config configs/default.yaml` (Linux). Use `--steps`, `--seed`, `--output`, and benchmark `--workers` to adjust workload. ML/RL training commands are intentionally absent because those optional features were not implemented or evaluated.

For Docker on Windows, one command builds and runs the sample:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/docker-run.ps1
```

On Linux: `docker build -t quantshield:1.0 . && docker run --rm quantshield:1.0`. Docker Desktop/Engine must be running. The base image is pinned by digest. Default Docker includes core dependencies; use `--build-arg INCLUDE_TOOLS=1` for pytest and the dashboard. A cold image/package download is network-dependent and is not promised to finish in three minutes. The optional full tooling image is substantially larger.

## Architecture

```mermaid
flowchart LR
  G[Seeded generator and opponents] --> E[Event-driven exchange / FIFO book]
  E --> P[Public snapshots]
  P --> F[Causal features and directional toxicity]
  F --> S[V1 / V2 / V3 strategy]
  S --> A[Exchange adapter]
  A --> R[Independent risk gateway]
  R --> E
  E --> X[Ordered fills and acknowledgements]
  X --> L[Exact portfolio accounting]
  L --> R
  L --> B[Benchmarks / replay terminal]
```

The exchange is a deterministic single writer with configurable order/cancel/report latency, price-time priority, partial fills, cancel/ack/new replacements, self-trade prevention, fees/rebates and IOC market collars. The gateway reserves outstanding exposure before dispatch, retains it during cancellation races, validates reports before committing sequences, bounds reorder buffering, rejects conflicting replays, reserves fragmented fees and collar losses, and enforces inventory/order/capital/exposure/staleness/loss/drawdown limits. The strategy has no exchange capability or private future state.

Prices and quantities use integer ticks/shares; cash and fees use integer 0.0001-currency units; rational average cost preserves exact realized/unrealized reconciliation. Tick value, lot, fees, latency, capital, risk limits, gamma/k/horizon, toxicity weights and participant switches are configurable. Portfolio gaps can exceed reactive loss thresholds even when every pretrade check is correct.

## Mathematical and research basis

V2 uses reservation price `r = S - q*gamma*sigma²*tau` and total spread `delta = gamma*sigma²*tau + 2/gamma*log(1+gamma/k)`. Volatility is ticks/√second, horizon is seconds, and parameters are dimensionally consistent with tick prices. V3 adds distinct bid/ask severity derived from OFI, aggressive direction, intensity, withdrawal, momentum, volatility and matured markouts. It modifies price, size, refresh cadence and bounded risk aversion. Scores are **not calibrated probabilities**.

The formulas are established research, not newly invented algorithms. [Mathematical foundations](docs/mathematical_foundations.md) documents original assumptions, queue-model deviations, every metric and verified references to Avellaneda–Stoikov, Cont–Kukanov–Stoikov, Glosten–Milgrom, Ho–Stoll and ABIDES. The engineering contribution is the integrated causal/risk/accounting lifecycle and reproducible verification.

## Adversaries and evaluation

Noise, informed, momentum, mean-reversion, aggressive and burst takers interact with fixed-spread, inventory-aware and depth-providing competitors. Participant activation and aggressive/burst sizing are configurable through `participants`. The twelve regimes cover normal, bull, bear, sideways, high volatility, low liquidity, toxic flow, flash crash, spread expansion, transitions, extreme arrivals and latency races. Hidden information belongs only to privileged opposing components.

Development seeds are 1–19; reserved calibration seeds 101–119; held-out evaluation uses 1001–1005. Defaults were frozen before held-out results. Benchmarks contain **180 main runs** (3 strategies × 12 regimes × 5 seeds) and **80 ablation runs** (four removals × four regimes × five seeds), 600 observations per session. The backend correctness rerun changes 180 of 260 logical paths (80 remain identical); frozen parameters are unchanged. Historical optimization parity is scoped to the prior solution. The backend audit records both versions. No held-out performance tuning is performed.

| Strategy | Mean net PnL, currency | Mean max drawdown, currency | Mean absolute inventory | Quantity fill rate |
|---|---:|---:|---:|---:|
| V1 fixed | 20.1478 | 7.0890 | 19.0417 | 77.90% |
| V2 AS | 6.0112 | 7.0597 | 1.7668 | 35.01% |
| V3 adaptive | 4.1697 | 0.4528 | 0.4003 | 15.94% |

V3 minus V1 paired mean PnL is **-15.9781 currency**, with a descriptive 95% interval **[-21.6953, -10.2609]** over five seed-level regime averages. V3 underperforms V1 in 11 of 12 regime means; it leads in extreme arrivals. V3's average adverse-selection loss is 0.9572 currency versus V1's 5.0955, but it also participates less. Terminal inventory is marked at the last valid public midpoint; an indicative liquidation-cost estimate is separate. These numbers are simulation measurements, not official tournament scores or real-market forecasts.

See [runs CSV](results/benchmarks/runs.csv), [paired intervals](results/benchmarks/paired.csv), [matched ablations](results/benchmarks/ablations.csv), [benchmark JSON](results/benchmarks/benchmark.json), [strategy plot](results/figures/strategy_comparison.html) and [paired plot](results/figures/paired_comparison.html). HTML plots embed their plotting runtime and work offline. Ablation means cover only four regimes and must not be compared directly to twelve-regime means. All output financial metrics are stored in accounting units unless their label explicitly says currency.

## Verification and performance

Pytest reference cases and deterministic Hypothesis properties cover integer validity, quantity conservation, FIFO, partial fills, duplicate executions, exact cash/asset/PnL reconciliation, self-trades, pending risk, cancellation races, out-of-order messages, stale/invalid data, empty books, inventory saturation, kills/recovery, seeded repeatability and privileged-data boundaries. Streamlit AppTest executes real controls and verifies engine-backed results. Explicit runtime checks, active even under `python -O`, verify every sampled book/risk state and terminal market-wide conservation. Zero recorded violations means these checks passed, not a proof of universal correctness.

The backend audit found 25 initially failing regression cases; the corrected suite passes **121 tests on Windows and Linux Docker**, including 360 generated property examples per platform. [Backend audit](results/reports/backend-audit.json) records the boundaries, original failures and changed benchmark paths.

The final [verification report](results/reports/verification.json), [performance measurements](results/reports/performance.json), [Windows test XML](results/reports/tests.xml) and [Linux container test XML](results/reports/container-tests.xml) provide actual counts/timings. Mean/P50/P95/P99 decision latency includes features, strategy and gateway; matching microbenchmark throughput excludes network/accounting. Profile reports identify exact accounting, gateway work and audit retention as costs. Default 1,200-step and 12,000-step workloads are measured separately. Independent benchmark runs can use processes; a single exchange stays serial.

The stack is Python 3.11, NumPy, SciPy, PyYAML, Pandas/Plotly/Streamlit for optional analysis/UI, Pytest/Hypothesis and Docker. `requirements-core.lock` and `requirements.lock` pin direct/transitive versions with hashes and platform markers. CI runs Windows/Linux tests plus a Linux container test. No Numba, GPU, paid API or external LLM runtime is needed.

## Known limits and submission gates

This is a complete simulation research implementation, not certified live financial infrastructure. Synthetic liquidity and latent paths are stylized; no real-market calibration, production crash recovery, packet-loss recovery, multi-asset margin or official tournament compatibility is claimed. Finite-session dedupe/audit storage grows with total events; price-level insertion/removal is O(L). V3 remains too conservative for the current profit-only benchmark. ML and RL were excluded without fabricated improvement claims.

The supplied PDF confirms Sunday **5:00 PM IST** but omits the date. December 6, 2026 is provisional. Candidate name/institution/roll and repository URL remain UNSET. The 800-word report uses the official eight-section template; the final frozen SHA must be sent separately because a commit cannot straightforwardly contain its own hash. No remote has been created or pushed. See [submission](SUBMISSION.md), [requirements](REQUIREMENTS.md), [plan](IMPLEMENTATION_PLAN.md), [integration/freeze procedure](docs/tournament_integration.md), [AI audit](docs/ai_assistance_log.md), and [60-question technical defense](docs/technical_defense.md).
