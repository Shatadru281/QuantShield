from dataclasses import asdict, dataclass, replace
from fractions import Fraction
from collections import Counter
from time import perf_counter, perf_counter_ns
import hashlib
import json
from quantshield.adapters.simulated import SimulatedAdapter
from quantshield.agents.strategies import make_strategy
from quantshield.analytics.features import FeatureEngine
from quantshield.analytics.toxicity import StatisticalToxicity
from quantshield.core.config import Config, RiskConfig
from quantshield.core.events import EventLoop
from quantshield.core.models import Quote, Side, Snapshot
from quantshield.exchange.engine import Exchange
from quantshield.risk.gateway import RiskGateway
from quantshield.simulation.scenarios import Scenario
from quantshield.provenance import source_sha256


@dataclass
class SimulationResult:
    config: dict
    rows: list[dict]
    fills: list[dict]
    orders: list[dict]
    metrics: dict


def run_simulation(config: Config) -> SimulationResult:
    c = config.resolved()
    started = perf_counter()
    loop = EventLoop()
    exchange = Exchange(loop, c)
    main = RiskGateway("quantshield", exchange, c)
    adapter = SimulatedAdapter(main)
    strategy = make_strategy(c.strategy, c.quoting, c.lot)
    strategy.session_end_ms = c.steps * c.step_ms
    if hasattr(strategy, 'detector'):
        strategy.detector = StatisticalToxicity(c.toxicity_model)
    features = FeatureEngine(c.quoting.window, c.quoting.markout_ms, c.risk.stale_ms)
    external_config = replace(c, capital=10**15)
    generous = RiskConfig(10**8, 10**6, 1000, 10**17, 10**14, 10**14, 0, 10_000)
    providers = {name: RiskGateway(name, exchange, external_config, generous)
                 for name in ("liquidity", "fixed_competitor", "inventory_competitor")
                 if getattr(c.participants, 'liquidity_provider' if name == 'liquidity' else name)}
    takers = {name: RiskGateway(name, exchange, external_config, generous)
              for name in ("noise", "informed", "momentum", "reversion", "aggressive", "burst")}
    accounts = [main, *providers.values(), *takers.values()]
    scenario = Scenario(c)
    rows, timings = [], []
    feature_rejections = Counter()
    last_mid = float(c.initial_price)
    prior_mid = last_mid
    last_trade_sequence = 0

    def replenish(reference: int, spread: int, withdraw: bool) -> None:
        # Background providers have their own indicative reference; QuantShield does not.
        indicative = Snapshot(loop.now, loop.now, ((max(1, reference - spread), c.initial_depth),),
                              ((reference + spread, c.initial_depth),))
        for name, gateway in providers.items():
            gateway.observe(indicative)
            if withdraw:
                gateway.cancel_all()
                continue
            levels = c.levels if name == "liquidity" else 1
            half = spread if name == "liquidity" else max(2, spread // 2)
            skew = max(-10, min(10, gateway.ledger.inventory // 15)) if name == "inventory_competitor" else 0
            target = reference - skew
            if gateway.pending:
                if any(abs(r.order.price - target) > half + levels * 2 for r in gateway.pending.values()):
                    gateway.cancel_all()
                continue
            for level in range(levels):
                qty = c.initial_depth if name == "liquidity" else 6 * c.lot
                for side in Side:
                    gateway.place(Quote(side, max(1, target - int(side) * (half + 2 * level)), qty))

    replenish(c.initial_price, 6, False)
    for step in range(c.steps):
        loop.run((step + 1) * c.step_ms)
        for gateway in accounts:
            gateway.poll()
        pulse = scenario.advance(step)
        market = exchange.snapshot(since_sequence=last_trade_sequence)
        mid = market.mid
        if mid is not None:
            last_mid = mid
        replenish(pulse.reference, pulse.spread, pulse.withdraw)
        for kind, direction, qty in pulse.events:
            trader = takers[kind]
            trader.observe(market)
            if kind == "informed":
                direction = 1 if pulse.fundamental > last_mid else -1
            elif kind == "momentum":
                direction = 1 if last_mid >= prior_mid else -1
            elif kind == "reversion":
                direction = 1 if last_mid < c.initial_price else -1
            size = qty * (c.participants.informed_multiplier if kind == 'informed' else
                          c.participants.aggressive_multiplier if kind == 'aggressive' else 1)
            repetitions = c.participants.burst_count if kind == "burst" else 1
            for _ in range(repetitions):
                trader.place(Quote(Side(direction), max(1, round(last_mid + direction * 40)), size), market=True)
        prior_mid = last_mid
        adapter.observe(market)
        t0 = perf_counter_ns()
        feature = features.update(market, main.ledger.fills, main.ledger.inventory, c.risk.max_inventory)
        last_trade_sequence = features.last_trade
        desired = strategy.decide(market, adapter.portfolio(), feature)
        if not feature.valid:
            feature_rejections[features.invalid_reason] += 1
            desired = ()
        adapter.quotes(desired, loop.now, strategy.refresh(feature), c.quoting.price_threshold)
        timings.append((perf_counter_ns() - t0) / 1000)
        equity = main.ledger.mark(last_mid)
        own = [r for r in exchange.book.orders.values() if r.order.owner == main.owner]
        rows.append({"time_ms": loop.now, "mid": mid, "valuation_mid": last_mid,
                     "bid": max((r.order.price for r in own if r.order.side == Side.BUY), default=None),
                     "ask": min((r.order.price for r in own if r.order.side == Side.SELL), default=None),
                     "inventory": main.ledger.inventory, "cash": main.ledger.cash,
                     "equity": float(equity), "net_pnl": float(equity - c.capital),
                     "realized": float(main.ledger.realized), "unrealized": float(main.ledger.unrealized(last_mid)),
                     "fees": main.ledger.fees, "regime": pulse.regime,
                     "bids": market.bids, "asks": market.asks, "killed": main.killed,
                     "bid_toxicity": getattr(getattr(strategy, "last_toxicity", None), "bid", 0.0),
                     "ask_toxicity": getattr(getattr(strategy, "last_toxicity", None), "ask", 0.0),
                     "sigma": feature.sigma, "ofi": feature.ofi, "microprice": feature.microprice,
                     "inventory_utilization": feature.inventory_utilization, "decision_us": timings[-1]})
        exchange.book.assert_invariants()
        low, high = main.worst_inventory()
        if not -c.risk.max_inventory <= low <= high <= c.risk.max_inventory:
            raise RuntimeError('worst-case inventory invariant violated')
    adapter.stop()
    for gateway in accounts[1:]:
        gateway.cancel_all()
    loop.run()
    if exchange.book.orders or any(g.pending or g._buffer or g.integrity_error for g in accounts):
        raise RuntimeError('shutdown left orders or unreconciled reports')
    if sum(g.ledger.inventory for g in accounts) != 0:
        raise RuntimeError('inventory conservation violated')
    if sum(g.ledger.cash for g in accounts) + exchange.fee_balance != sum(g.ledger.starting_capital for g in accounts):
        raise RuntimeError('cash and fee conservation violated')
    terminal = main.ledger.mark(last_mid)
    rows.append({**rows[-1], "time_ms": loop.now, "terminal": True,
                 "bid": None, "ask": None, "inventory": main.ledger.inventory,
                 "cash": main.ledger.cash, "equity": float(terminal), "net_pnl": float(terminal - c.capital),
                 "realized": float(main.ledger.realized), "unrealized": float(main.ledger.unrealized(last_mid)),
                 "fees": main.ledger.fees, "killed": main.killed, "decision_us": 0.0})
    logical = [{k: v for k, v in row.items() if k != "decision_us"} for row in rows]
    metrics = {"source_sha256": source_sha256(), "net_pnl": float(terminal - c.capital), "gross_pnl": float(terminal - c.capital + main.ledger.fees),
               "fees": main.ledger.fees, "max_drawdown": float(main.ledger.max_drawdown),
               "terminal_inventory": main.ledger.inventory, "terminal_mid": last_mid,
               "terminal_cash": main.ledger.cash, "events": loop.executed,
               "matched_quantity": exchange.matched_quantity, "invariant_violations": 0,
               "risk_rejections": dict(main.rejections), "cancel_requests": main.cancel_requests,
               "feature_rejections": dict(feature_rejections), "kill_reason": main.kill_reason,
               "submitted_quantity": main.submitted_quantity, "elapsed_s": perf_counter() - started,
               "markouts": features.markouts, "censored_fills": len(main.ledger.fills) - len(features.markouts),
               "mean_closed_holding_ms": sum(main.ledger.closed_holding_ms) / max(1, len(main.ledger.closed_holding_ms)),
               "open_holding_ms": loop.now - main.ledger.opened_ms if main.ledger.opened_ms is not None else 0,
               "logical_sha256": hashlib.sha256(json.dumps(logical, sort_keys=True).encode()).hexdigest()}
    result = SimulationResult(asdict(c), rows, [asdict(f) for f in main.ledger.fills], main.history, metrics)
    from quantshield.analytics.metrics import summarize
    result.metrics = summarize(result)
    return result
