"""Public data objects contain no participant identity or latent price."""
from dataclasses import dataclass
from enum import IntEnum
from functools import cached_property


class Side(IntEnum):
    BUY = 1
    SELL = -1


@dataclass(frozen=True, slots=True)
class Order:
    order_id: str
    owner: str
    side: Side
    price: int  # limit or mandatory market-order protection collar, in ticks
    quantity: int
    market: bool = False

    def validate(self, lot: int = 1) -> None:
        if not self.order_id or not self.owner or not isinstance(self.side, Side):
            raise ValueError("invalid order identity/side")
        if type(self.price) is not int or not 0 < self.price <= 10**9:
            raise ValueError("price must be positive integer ticks <= 1e9")
        if type(self.quantity) is not int or self.quantity <= 0 or self.quantity % lot:
            raise ValueError("quantity must be positive integer lots")
        if type(self.market) is not bool:
            raise ValueError("invalid order type")


@dataclass(frozen=True, slots=True)
class Fill:
    execution_id: str
    order_id: str
    side: Side
    quantity: int
    price: int
    fee: int
    time_ms: int
    maker: bool


@dataclass(frozen=True, slots=True)
class Report:
    sequence: int
    order_id: str
    kind: str
    fill: Fill | None = None


@dataclass(frozen=True, slots=True)
class Trade:
    sequence: int
    time_ms: int
    price: int
    quantity: int
    aggressor: Side


@dataclass(frozen=True)
class Snapshot:
    time_ms: int
    data_time_ms: int
    bids: tuple[tuple[int, int], ...]
    asks: tuple[tuple[int, int], ...]
    trades: tuple[Trade, ...] = ()
    cancellations: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, 'bids', tuple(tuple(level) for level in self.bids))
        object.__setattr__(self, 'asks', tuple(tuple(level) for level in self.asks))
        object.__setattr__(self, 'trades', tuple(self.trades))

    @cached_property
    def mid(self) -> float | None:
        if type(self.time_ms) is not int or type(self.data_time_ms) is not int or not 0 <= self.data_time_ms <= self.time_ms:
            return None
        for levels, reverse in ((self.bids, True), (self.asks, False)):
            if any(type(p) is not int or type(q) is not int or not 0 < p <= 10**9 or q <= 0 for p, q in levels):
                return None
            prices = [p for p, _ in levels]
            if prices != sorted(set(prices), reverse=reverse):
                return None
        if not self.bids or not self.asks or self.bids[0][0] >= self.asks[0][0]:
            return None
        return (self.bids[0][0] + self.asks[0][0]) / 2


@dataclass(frozen=True, slots=True)
class Quote:
    side: Side
    price: int
    quantity: int


@dataclass(frozen=True, slots=True)
class PortfolioView:
    inventory: int
    cash: int
    equity: int
    killed: bool

