"""Boundary regressions: no optimistic release, silent replay or stale valuation."""
from dataclasses import replace
import pytest
from quantshield.accounting.ledger import fee_units
from quantshield.core.config import Config, RiskConfig, StrategyConfig
from quantshield.core.events import EventLoop
from quantshield.core.models import Fill, Order, Quote, Report, Side, Snapshot, Trade
from quantshield.exchange.engine import Exchange
from quantshield.risk.gateway import RiskGateway
from quantshield.analytics.features import FeatureEngine, Features
from quantshield.agents.strategies import AvellanedaStoikov
from quantshield.core.models import PortfolioView


def setup(c=None):
    c = c or Config()
    loop = EventLoop()
    exchange = Exchange(loop, c)
    g = RiskGateway('a', exchange, c)
    g.observe(Snapshot(0, 0, ((99, 10),), ((101, 10),)))
    return loop, exchange, g


def accepted(g, quantity=2):
    oid = g.place(Quote(Side.BUY, 99, quantity))
    g.receive(Report(1, oid, 'accepted'))
    return oid


@pytest.mark.parametrize('change', [
    {'price': 100}, {'quantity': 3}, {'side': Side.SELL},
    {'fee': 999}, {'time_ms': 1}, {'maker': 1}, {'execution_id': ''},
])
def test_bad_fill_does_not_commit_or_advance_and_latches_kill(change):
    _, _, g = setup()
    oid = accepted(g)
    f = Fill('f', oid, Side.BUY, 1, 99, fee_units(9900, 20), 0, True)
    with pytest.raises(ValueError):
        g.receive(Report(2, oid, 'fill', replace(f, **change)))
    assert g._next_report == 2
    assert g.ledger.cash == g.config.capital and g.ledger.inventory == 0
    assert g.pending[oid].remaining == 2
    assert g.killed and not g.recover()


def test_conflicting_old_sequence_is_not_silently_ignored():
    _, _, g = setup()
    oid = accepted(g)
    with pytest.raises(ValueError):
        g.receive(Report(1, oid, 'terminal'))
    assert oid in g.pending and g.killed


def test_duplicate_execution_after_terminal_is_idempotent():
    _, _, g = setup()
    oid = accepted(g, 1)
    f = Fill('f', oid, Side.BUY, 1, 99, 0, 0, True)
    g.receive(Report(2, oid, 'fill', f))
    g.receive(Report(3, oid, 'terminal'))
    g.receive(Report(4, oid, 'fill', f))
    assert g.ledger.inventory == 1 and len(g.ledger.fills) == 1


def test_terminal_cannot_smuggle_execution():
    _, _, g = setup()
    oid = accepted(g)
    with pytest.raises(ValueError):
        g.receive(Report(2, oid, 'terminal', Fill('f', oid, Side.BUY, 1, 99, 0, 0, True)))
    assert oid in g.pending and g.ledger.inventory == 0


def test_fill_loss_triggers_risk_before_next_snapshot():
    c = replace(Config(), risk=replace(RiskConfig(), max_loss=50))
    _, _, g = setup(c)
    oid = g.place(Quote(Side.BUY, 102, 1), market=True)
    g.receive(Report(1, oid, 'accepted'))
    g.receive(Report(2, oid, 'fill', Fill('f', oid, Side.BUY, 1, 102, 1, 0, False)))
    assert g.killed and g.kill_reason == 'loss'
    assert g.place(Quote(Side.BUY, 98, 1)) is None


def test_pending_fees_reserved_across_all_orders():
    c = replace(Config(), capital=201, tick_value=1, maker_fee_ppm=10_000,
                taker_fee_ppm=10_000, risk=replace(RiskConfig(), min_capital=0))
    _, _, g = setup(c)
    assert g.place(Quote(Side.BUY, 100, 1))
    assert g.place(Quote(Side.BUY, 100, 1)) is None


def test_fee_reserve_covers_rounding_of_partial_fills():
    c = replace(Config(), capital=11, tick_value=1, maker_fee_ppm=100_000,
                taker_fee_ppm=100_000, risk=replace(RiskConfig(), min_capital=0))
    _, _, g = setup(c)
    g.observe(Snapshot(0, 0, ((4, 10),), ((6, 10),)))
    assert g.place(Quote(Side.BUY, 5, 2)) is None  # two 0.5 fees round to 2, not 1


def test_sell_collar_reserves_entry_loss_and_marked_short_collateral():
    c = replace(Config(), capital=150, tick_value=1, maker_fee_ppm=0,
                taker_fee_ppm=0, risk=replace(RiskConfig(), min_capital=0))
    _, _, g = setup(c)
    assert g.place(Quote(Side.SELL, 1, 1), market=True) is None
    assert g.rejections['capital'] == 1


def test_direct_gateway_constructor_cannot_bypass_invalid_limits():
    with pytest.raises(ValueError):
        RiskGateway('invalid', Exchange(EventLoop(), Config()), Config(), replace(RiskConfig(), max_inventory=float('nan')))


def test_pending_exposure_rechecked_when_price_gaps():
    c = replace(Config(), tick_value=1, risk=replace(RiskConfig(), max_exposure=210))
    _, _, g = setup(c)
    oid = g.place(Quote(Side.BUY, 99, 2))
    g.observe(Snapshot(0, 0, ((199, 10),), ((201, 10),)))
    assert g.killed and g.pending[oid].cancelling


def test_duplicate_new_command_does_not_release_live_reservation():
    loop = EventLoop()
    exchange = Exchange(loop, Config())
    reports = []
    cap = exchange.register_gateway('a', reports.append)
    order = Order('o', 'a', Side.BUY, 99, 1)
    exchange.send(cap, order)
    exchange.send(cap, order)
    loop.run()
    assert 'o' in exchange.book.orders
    assert [r.kind for r in reports] == ['accepted']
    with pytest.raises(ValueError):
        exchange.send(cap, replace(order, quantity=2))


def test_older_observation_cannot_restore_trading():
    loop, _, g = setup()
    loop.run(100)
    g.observe(Snapshot(100, 100, ((99, 10),), ((101, 10),)))
    g.observe(Snapshot(50, 50, ((99, 10),), ((101, 10),)))
    assert g.place(Quote(Side.BUY, 99, 1)) is None


def test_nonmonotonic_feature_input_does_not_change_windows():
    f = FeatureEngine()
    f.update(Snapshot(100, 100, ((99, 10),), ((101, 10),)), [], 0, 40)
    assert not f.update(Snapshot(50, 50, ((99, 10),), ((101, 10),)), [], 0, 40).valid
    assert f.previous.time_ms == 100 and len(f.mids) == 1


def test_trade_sequence_gap_is_detected_instead_of_partial_flow():
    f = FeatureEngine()
    market = Snapshot(100, 100, ((99, 10),), ((101, 10),), (Trade(2, 100, 100, 1, Side.BUY),))
    assert not f.update(market, [], 0, 40).valid
    assert f.last_trade == 0


@pytest.mark.parametrize('inventory', [-40, 40])
def test_rounded_passive_quotes_obey_total_spread_limit(inventory):
    strategy = AvellanedaStoikov(StrategyConfig(max_spread=20))
    q = strategy.decide(Snapshot(0, 0, ((99, 10),), ((101, 10),)),
                        PortfolioView(inventory, 1000, 1000, False), Features(valid=True, sigma=10))
    assert len(q) == 2
    assert 2 <= q[1].price - q[0].price <= 20
    assert q[0].price < 101 and q[1].price > 99


@pytest.mark.parametrize('change', [{'seed': -1}, {'seed': True}, {'regime': 'typo'},
                                   {'duplicate_reports': 'yes'}, {'arrival_rate': True}])
def test_invalid_config_rejected_at_boundary(change):
    with pytest.raises(ValueError):
        replace(Config(), **change).validate()


def test_report_gap_has_bounded_buffer_and_keeps_reservation():
    c = replace(Config(), risk=replace(RiskConfig(), report_buffer_limit=4))
    _, _, g = setup(c)
    oid = g.place(Quote(Side.BUY, 99, 2))
    g.receive(Report(2, oid, 'terminal'))
    assert oid in g.pending
    with pytest.raises(ValueError):
        g.receive(Report(5, oid, 'terminal'))
    assert len(g._buffer) == 1 and oid in g.pending and g.killed


def test_missing_sequence_times_out_without_guessing_a_fill():
    c = replace(Config(), risk=replace(RiskConfig(), report_timeout_ms=10))
    loop, _, g = setup(c)
    oid = g.place(Quote(Side.BUY, 99, 2))
    g.receive(Report(2, oid, 'terminal'))
    loop.run(10)  # New order arrives at 15ms, so the missing report has not arrived.
    g.poll()
    assert g.kill_reason == 'report_timeout'
    assert g.worst_inventory() == (0, 2) and not g.recover()


def test_corrected_replay_can_reconcile_but_cannot_clear_integrity_latch():
    _, _, g = setup()
    oid = accepted(g, 1)
    good = Fill('f', oid, Side.BUY, 1, 99, 0, 0, True)
    with pytest.raises(ValueError):
        g.receive(Report(2, oid, 'fill', replace(good, quantity=3)))
    g.receive(Report(2, oid, 'fill', good))
    g.receive(Report(3, oid, 'terminal'))
    assert g.ledger.inventory == 1 and not g.pending
    assert not g.recover()


@pytest.mark.parametrize('kind', ['send', 'cancel'])
def test_uncertain_transport_retains_reservation_and_fails_closed(kind):
    _, exchange, g = setup()
    original_cancel = exchange.cancel
    def broken(*args):
        raise OSError('transport unavailable')
    if kind == 'send':
        exchange.send = broken
        with pytest.raises(OSError):
            g.place(Quote(Side.BUY, 99, 2))
    else:
        oid = g.place(Quote(Side.BUY, 99, 2))
        exchange.cancel = broken
        g.cancel(oid)
        assert not g.pending[oid].cancelling
        exchange.cancel = original_cancel
        g.poll()
        assert g.pending[oid].cancelling
    assert g.worst_inventory() == (0, 2) and g.killed and not g.recover()


def test_half_tick_equity_keeps_fraction_in_portfolio():
    _, _, g = setup(replace(Config(), tick_value=1))
    g.ledger.apply(Fill('f', 'fixture', Side.BUY, 1, 99, 0, 0, True))
    g.observe(Snapshot(0, 0, ((99, 10),), ((100, 10),)))
    assert g.portfolio().equity - g.config.capital == 0.5


def test_race_scenario_resolves_for_direct_api_calls():
    from quantshield.simulation.runner import run_simulation
    result = run_simulation(replace(Config(), steps=10, regime='latency_race'))
    assert result.config['execution_latency_ms'] >= 170
    assert result.config['cancel_latency_ms'] >= 250
    assert result.config['report_jitter_ms'] >= 80 and result.config['duplicate_reports']


@pytest.mark.parametrize('trade', [Trade(1, 101, 100, 1, Side.BUY), Trade(1, 0, 100, -1, Side.BUY),
                                 Trade(1, 0, 100, 1, 1)])
def test_malformed_trade_feed_is_invalid(trade):
    assert Snapshot(100, 100, ((99, 10),), ((101, 10),), (trade,)).mid is None


def test_invariants_still_execute_under_optimized_python():
    import subprocess
    import sys
    code = "from quantshield.exchange.book import OrderBook; b=OrderBook(); b.prices[1]=[99]; b.assert_invariants()"
    result = subprocess.run([sys.executable, '-O', '-c', code], capture_output=True, text=True)
    assert result.returncode != 0 and 'book price index disagreement' in result.stderr
