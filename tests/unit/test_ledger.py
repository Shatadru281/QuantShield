from fractions import Fraction
import pytest
from quantshield.accounting.ledger import Ledger, fee_units
from quantshield.core.models import Fill, Side


def fill(i, side, qty, price, fee=0):
    return Fill(str(i), str(i), side, qty, price, fee, i * 100, True)


def test_independent_long_short_cross_reference():
    l = Ledger(100_000, 1)
    for f in [fill(1, Side.BUY, 3, 100, 1), fill(2, Side.BUY, 2, 110, 1),
              fill(3, Side.SELL, 7, 120, 2), fill(4, Side.BUY, 1, 115, 1)]:
        l.apply(f)
    assert l.inventory == -1
    assert l.cash == 100_200
    assert l.average == 120
    assert l.realized == 85
    assert l.unrealized(110) == 10
    assert l.mark(110) == 100_090
    assert l.closed_holding_ms == [200]


def test_fractional_cost_and_duplicate():
    l = Ledger(1000, 1)
    f = fill(1, Side.BUY, 1, 100)
    assert l.apply(f)
    assert not l.apply(f)
    l.apply(fill(2, Side.BUY, 2, 101))
    assert l.average == Fraction(302, 3)
    l.apply(fill(3, Side.SELL, 1, 105))
    assert l.realized == Fraction(13, 3)
    assert l.mark(Fraction(201, 2)) - 1000 == 4
    with pytest.raises(ValueError):
        l.apply(fill(1, Side.BUY, 2, 100))


@pytest.mark.parametrize("notional,ppm,result", [(10000, 50, 1), (10000, -50, -1), (9999, 50, 0), (1000000, 100, 100)])
def test_fee_rounding(notional, ppm, result):
    assert fee_units(notional, ppm) == result
