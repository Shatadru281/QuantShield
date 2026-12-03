import pytest
from quantshield.core.models import Order, Side
from quantshield.exchange.book import OrderBook


def order(i, owner="a", side=Side.SELL, price=100, quantity=5, market=False):
    return Order(str(i), owner, side, price, quantity, market)


def test_fifo_price_priority_partial_and_conservation():
    b = OrderBook()
    b.submit(order(1, price=101))
    b.submit(order(2))
    b.submit(order(3))
    trades, remaining, _ = b.submit(order(4, "b", Side.BUY, 102, 12))
    assert [(t.maker.order_id, t.quantity, t.price) for t in trades] == [("2", 5, 100), ("3", 5, 100), ("1", 2, 101)]
    assert remaining == 0 and b.orders["1"].remaining == 3
    assert sum(t.quantity for t in trades) + 3 == 15
    b.assert_invariants()


def test_cancel_and_self_trade():
    b = OrderBook()
    b.submit(order(1))
    assert not b.cancel("1", "b")
    trades, _, state = b.submit(order(2, side=Side.BUY))
    assert trades == [] and state == "self_cancel"
    assert b.cancel("1", "a")
    assert not b.submit(order(3, "b", Side.BUY, market=True))[0]


@pytest.mark.parametrize("price,quantity", [(0, 1), (-1, 1), (1.5, 1), (1, 0), (1, -1), (True, 1), (1, 1.5)])
def test_invalid(price, quantity):
    with pytest.raises(ValueError):
        OrderBook().submit(order(1, price=price, quantity=quantity))


def test_duplicate_order_and_lot():
    b = OrderBook(2)
    with pytest.raises(ValueError):
        b.submit(order(1, quantity=3))
    b.submit(order(1, quantity=4))
    with pytest.raises(ValueError):
        b.submit(order(1, quantity=4))


def test_market_collar_and_unfilled_remainder_expire():
    b = OrderBook()
    b.submit(order(1, price=100))
    b.submit(order(2, price=110))
    trades, rem, status = b.submit(order(3, "b", Side.BUY, 105, 20, True))
    assert len(trades) == 1 and rem == 15 and status == "ioc"
    assert "3" not in b.orders
