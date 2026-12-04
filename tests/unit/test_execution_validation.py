from dataclasses import replace
import pytest
from quantshield.accounting.ledger import Ledger
from quantshield.core.config import Config
from quantshield.core.events import EventLoop
from quantshield.core.models import Fill, Quote, Report, Side, Snapshot
from quantshield.exchange.engine import Exchange
from quantshield.risk.gateway import RiskGateway


@pytest.mark.parametrize('change', [{'quantity':1.5}, {'price':100.5}, {'fee':.2}, {'time_ms':-1}])
def test_ledger_rejects_non_fixed_point_execution(change):
    l = Ledger(1000, 1)
    f = replace(Fill('x', 'x', Side.BUY, 1, 100, 0, 0, True), **change)
    with pytest.raises(ValueError):
        l.apply(f)
    assert l.cash == 1000 and l.inventory == 0


def test_overfill_is_rejected_before_accounting_changes():
    c = Config()
    exchange = Exchange(EventLoop(), c)
    g = RiskGateway('a', exchange, c)
    g.observe(Snapshot(0, 0, ((99, 10),), ((101, 10),)))
    oid = g.place(Quote(Side.BUY, 99, 1))
    with pytest.raises(ValueError):
        g.receive(Report(1, oid, 'fill', Fill('bad', oid, Side.BUY, 2, 99, 0, 0, True)))
    assert g.ledger.cash == c.capital and g.ledger.inventory == 0
    assert g.pending[oid].remaining == 1
