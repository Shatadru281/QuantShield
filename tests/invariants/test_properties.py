from fractions import Fraction
from hypothesis import given, settings, strategies as st
from quantshield.accounting.ledger import Ledger
from quantshield.core.models import Fill, Order, Side
from quantshield.exchange.book import OrderBook


@settings(max_examples=120, deadline=None, derandomize=True)
@given(st.lists(st.tuples(st.integers(0, 2), st.integers(95, 105), st.integers(1, 20), st.booleans()), min_size=1, max_size=100))
def test_random_matching_conserves_and_never_overfills(actions):
    book = OrderBook()
    submitted, executed = {}, {}
    for i, (owner, price, qty, buy) in enumerate(actions):
        order = Order(str(i), str(owner), Side.BUY if buy else Side.SELL, price, qty)
        submitted[str(i)] = qty
        matches, _, _ = book.submit(order)
        for match in matches:
            assert match.maker.owner != match.taker.owner
            for participant in (match.maker, match.taker):
                oid = participant.order_id
                executed[oid] = executed.get(oid, 0) + match.quantity
                assert executed[oid] <= submitted[oid]
            assert match.quantity > 0
        book.assert_invariants()
        if i % 7 == 0:
            book.cancel(str(i), str(owner))
    assert sum(executed.values()) % 2 == 0


@settings(max_examples=120, deadline=None, derandomize=True)
@given(st.lists(st.tuples(st.booleans(), st.integers(1, 20), st.integers(1, 1000), st.integers(-10, 10)), min_size=1, max_size=80))
def test_accounting_matches_independent_cash_inventory_reference(actions):
    ledger = Ledger(100_000, 7)
    cash, inventory, fees = 100_000, 0, 0
    for i, (buy, qty, price, fee) in enumerate(actions):
        sign = 1 if buy else -1
        f = Fill(str(i), str(i), Side(sign), qty, price, fee, i, True)
        ledger.apply(f)
        assert not ledger.apply(f)
        inventory += sign * qty
        cash -= sign * qty * price * 7 + fee
        fees += fee
        assert (ledger.inventory, ledger.cash, ledger.fees) == (inventory, cash, fees)
        assert ledger.mark(Fraction(201, 2)) == cash + inventory * Fraction(201, 2) * 7
