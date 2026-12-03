from dataclasses import replace
import pytest
from quantshield.core.config import Config, RiskConfig
from quantshield.core.events import EventLoop
from quantshield.core.models import Order, Quote, Side, Snapshot
from quantshield.exchange.engine import Exchange
from quantshield.risk.gateway import RiskGateway


def setup(config=None):
    c = config or Config()
    loop = EventLoop()
    e = Exchange(loop, c)
    a, b = RiskGateway("a", e, c), RiskGateway("b", e, c)
    s = Snapshot(0, 0, ((9999, 40),), ((10001, 40),))
    a.observe(s)
    b.observe(s)
    return loop, e, a, b


def test_cannot_bypass_gateway():
    _, e, _, _ = setup()
    with pytest.raises(PermissionError):
        e.send(object(), Order("1", "a", Side.BUY, 10000, 1))


def test_pending_exposure_and_cancel_ack():
    loop, _, a, _ = setup(replace(Config(), risk=replace(RiskConfig(), max_inventory=8)))
    oid = a.place(Quote(Side.BUY, 9999, 8))
    assert oid and a.place(Quote(Side.BUY, 9998, 1)) is None
    a.cancel(oid)
    assert a.worst_inventory() == (0, 8)
    loop.run()
    assert a.worst_inventory() == (0, 0)


def test_race_fill_before_cancel_and_duplicate_reordered_reports():
    c = replace(Config(), report_jitter_ms=20, duplicate_reports=True)
    loop, e, a, b = setup(c)
    oid = a.place(Quote(Side.SELL, 10001, 4))
    loop.run(20)
    b.place(Quote(Side.BUY, 10002, 3), market=True)
    a.kill()
    assert a.place(Quote(Side.BUY, 9000, 1)) is None
    loop.run()
    assert a.ledger.inventory == -3 and b.ledger.inventory == 3
    assert not a.pending and not a._buffer
    assert a.ledger.cash + b.ledger.cash + e.fee_balance == 2 * c.capital
    assert len(a.ledger.fills) == 1
    assert not e.book.orders


def test_cancel_before_new_tombstone():
    c = replace(Config(), execution_latency_ms=100, cancel_latency_ms=1)
    loop, e, a, _ = setup(c)
    oid = a.place(Quote(Side.BUY, 9999, 4))
    a.cancel(oid)
    loop.run()
    assert not e.book.orders and not a.pending


def test_stale_fail_safe_and_manual_recovery():
    loop, _, a, _ = setup()
    a.place(Quote(Side.BUY, 9999, 4))
    loop.run(2000)
    a.observe(Snapshot(2000, 0, ((9999, 1),), ((10001, 1),)))
    assert a.place(Quote(Side.BUY, 9999, 1)) is None
    a.kill()
    assert not a.recover()
    loop.run()
    a.observe(Snapshot(loop.now, loop.now, ((9999, 1),), ((10001, 1),)))
    assert a.recover()


def test_event_sequence_is_stable():
    loop = EventLoop()
    result = []
    for i in range(10):
        loop.schedule(1, lambda i=i: result.append(i))
    loop.run()
    assert result == list(range(10))
    with pytest.raises(ValueError):
        loop.schedule(0, lambda: None)
