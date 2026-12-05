"""Sorted levels with FIFO ordered dictionaries and O(1) order lookup."""
from bisect import insort
from collections import OrderedDict
from dataclasses import dataclass
from quantshield.core.models import Order, Side


@dataclass(slots=True)
class Resting:
    order: Order
    remaining: int


@dataclass(frozen=True, slots=True)
class Match:
    maker: Order
    taker: Order
    quantity: int
    price: int


class OrderBook:
    def __init__(self, lot: int = 1):
        self.lot = lot
        self.levels: dict[Side, dict[int, OrderedDict[str, Resting]]] = {s: {} for s in Side}
        self.prices: dict[Side, list[int]] = {s: [] for s in Side}
        self.orders: dict[str, Resting] = {}
        self.seen: set[str] = set()

    def cancel(self, order_id: str, owner: str) -> bool:
        item = self.orders.get(order_id)
        if item is None or item.order.owner != owner:
            return False
        self._remove(item)
        return True

    def _remove(self, item: Resting) -> None:
        order = item.order
        level = self.levels[order.side][order.price]
        del level[order.order_id]
        del self.orders[order.order_id]
        if not level:
            del self.levels[order.side][order.price]
            self.prices[order.side].remove(order.price)

    def submit(self, order: Order) -> tuple[list[Match], int, str]:
        order.validate(self.lot)
        if order.order_id in self.seen:
            raise ValueError("duplicate order ID")
        self.seen.add(order.order_id)
        remaining = order.quantity
        matches: list[Match] = []
        opposite = Side(-order.side)
        while remaining and self.prices[opposite]:
            price = self.prices[opposite][-1 if opposite == Side.BUY else 0]
            if (order.side == Side.BUY and price > order.price) or (order.side == Side.SELL and price < order.price):
                break
            maker = next(iter(self.levels[opposite][price].values()))
            if maker.order.owner == order.owner:
                return matches, remaining, "self_cancel"
            size = min(remaining, maker.remaining)
            if size <= 0:
                raise RuntimeError('nonpositive match size')
            remaining -= size
            maker.remaining -= size
            matches.append(Match(maker.order, order, size, price))
            if maker.remaining == 0:
                self._remove(maker)
        if remaining and not order.market:
            if order.price not in self.levels[order.side]:
                self.levels[order.side][order.price] = OrderedDict()
                insort(self.prices[order.side], order.price)
            item = Resting(order, remaining)
            self.orders[order.order_id] = item
            self.levels[order.side][order.price][order.order_id] = item
        return matches, remaining, "ioc" if order.market else "accepted"

    def depth(self, side: Side, count: int = 5) -> tuple[tuple[int, int], ...]:
        prices = reversed(self.prices[side]) if side == Side.BUY else iter(self.prices[side])
        result = []
        for price in prices:
            result.append((price, sum(x.remaining for x in self.levels[side][price].values())))
            if len(result) >= count:
                break
        return tuple(result)

    def assert_invariants(self) -> None:
        if not all(0 < x.remaining <= x.order.quantity and x.remaining % self.lot == 0 for x in self.orders.values()):
            raise RuntimeError('invalid resting quantity')
        indexed = {oid: item for levels in self.levels.values() for level in levels.values() for oid, item in level.items()}
        if (self.orders.keys() != indexed.keys() or any(self.orders[oid] is not item for oid, item in indexed.items()) or
                len(self.orders) != sum(len(level) for levels in self.levels.values() for level in levels.values())):
            raise RuntimeError('book order index disagreement')
        if not all(self.prices[s] == sorted(self.levels[s]) for s in Side):
            raise RuntimeError('book price index disagreement')
        if self.prices[Side.BUY] and self.prices[Side.SELL]:
            if self.prices[Side.BUY][-1] >= self.prices[Side.SELL][0]:
                raise RuntimeError('crossed resting book')
