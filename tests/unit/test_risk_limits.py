from dataclasses import replace
import pytest
from quantshield.core.config import Config, RiskConfig
from quantshield.core.events import EventLoop
from quantshield.core.models import Fill, Quote, Side, Snapshot
from quantshield.exchange.engine import Exchange
from quantshield.risk.gateway import RiskGateway
from quantshield.adapters.simulated import SimulatedAdapter


def gateway(limits=None):
    c = replace(Config(), risk=limits or RiskConfig())
    loop = EventLoop()
    exchange = Exchange(loop, c)
    g = RiskGateway('test', exchange, c)
    g.observe(Snapshot(0, 0, ((9999, 10),), ((10001, 10),)))
    return loop, exchange, g


@pytest.mark.parametrize('limits,quote,reason', [
    (replace(RiskConfig(), max_order=1), Quote(Side.BUY, 9999, 2), 'order_size'),
    (replace(RiskConfig(), max_exposure=100), Quote(Side.BUY, 9999, 1), 'exposure'),
    (replace(RiskConfig(), min_capital=1_000_000_000), Quote(Side.BUY, 9999, 1), 'capital'),
    (RiskConfig(), Quote(Side.BUY, -1, 1), 'invalid'),
])
def test_pretrade_boundaries(limits, quote, reason):
    _, _, g = gateway(limits)
    assert g.place(quote) is None
    assert g.rejections[reason] == 1


def test_order_count_and_self_trade():
    _, _, g = gateway(replace(RiskConfig(), max_orders=1))
    g.place(Quote(Side.SELL, 10001, 1))
    assert g.place(Quote(Side.BUY, 9999, 1)) is None
    assert g.rejections['order_count'] == 1
    _, _, g = gateway()
    g.place(Quote(Side.SELL, 10001, 1))
    assert g.place(Quote(Side.BUY, 10001, 1)) is None
    assert g.rejections['self_trade'] == 1


def test_mark_to_market_gap_can_exceed_loss_limit_and_triggers_kill():
    _, _, g = gateway(replace(RiskConfig(), max_loss=1000, max_drawdown=1000))
    g.ledger.apply(Fill('fixture', 'fixture', Side.BUY, 4, 10000, 0, 0, True))
    g.observe(Snapshot(0, 0, ((8999, 10),), ((9001, 10),)))
    assert g.killed and g.kill_reason == 'loss'
    assert g.ledger.starting_capital - g.ledger.equity(9000) == 400000
    assert not g.recover()


def test_replace_waits_for_cancel_ack_and_new_order_loses_priority():
    loop, e, g = gateway()
    adapter = SimulatedAdapter(g)
    adapter.quotes((Quote(Side.BUY, 9999, 2),), 0, 1, 1)
    loop.run(20)
    old_id = next(iter(g.pending))
    adapter.quotes((Quote(Side.BUY, 9998, 2),), 20, 1, 1)
    assert old_id in g.pending and g.pending[old_id].cancelling
    adapter.quotes((Quote(Side.BUY, 9998, 2),), 21, 1, 1)
    assert len(g.pending) == 1
    loop.run(60)
    adapter.quotes((Quote(Side.BUY, 9998, 2),), 60, 1, 1)
    loop.run()
    assert old_id not in e.book.orders
    assert [r.order.price for r in e.book.orders.values()] == [9998]


def test_drawdown_from_high_water_and_capital_kill():
    _, _, g = gateway(replace(RiskConfig(), max_drawdown=1000, max_loss=10**9))
    g.ledger.apply(Fill('f', 'o', Side.BUY, 1, 10000, 0, 0, True))
    g.observe(Snapshot(0, 0, ((10099, 1),), ((10101, 1),)))
    g.observe(Snapshot(0, 0, ((10079, 1),), ((10081, 1),)))
    assert g.kill_reason == 'drawdown'
