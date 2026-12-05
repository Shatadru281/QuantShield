"""Bounded online windows; labels mature only after observable horizon."""
from collections import deque
from dataclasses import dataclass
from math import sqrt
from quantshield.core.models import Fill, Side, Snapshot


class RollingMoments:
    def __init__(self, size: int):
        self.size = size
        self.values: deque[float] = deque()
        self.total = 0.0
        self.squares = 0.0

    def add(self, value: float) -> None:
        if len(self.values) == self.size:
            old = self.values.popleft()
            self.total -= old
            self.squares -= old * old
        self.values.append(value)
        self.total += value
        self.squares += value * value

    @property
    def mean(self) -> float:
        return self.total / max(1, len(self.values))

    @property
    def variance(self) -> float:
        n = len(self.values)
        return max(0.0, (self.squares - self.total * self.total / n) / (n - 1)) if n > 1 else 0.0


@dataclass(frozen=True, slots=True)
class Features:
    valid: bool = False
    mid: float = 0.0
    microprice: float = 0.0
    spread: float = 0.0
    imbalance: float = 0.0
    ofi: float = 0.0
    sigma: float = 0.0
    aggressive_buy: int = 0
    aggressive_sell: int = 0
    intensity: float = 0.0
    depth: int = 0
    withdrawal: float = 0.0
    cancellation_rate: float = 0.0
    momentum: float = 0.0
    bid_markout: float = 0.0
    ask_markout: float = 0.0
    inventory_utilization: float = 0.0


class FeatureEngine:
    def __init__(self, window: int = 64, markout_ms: int = 1000, stale_ms: int = 1500):
        self.window, self.markout_ms, self.stale_ms = window, markout_ms, stale_ms
        self.returns = RollingMoments(window)
        self.flow = RollingMoments(window)
        self.depths = RollingMoments(window)
        self.mids: deque[tuple[int, float]] = deque(maxlen=window)
        self.trade_window: deque = deque()
        self.last_trade = 0
        self.previous: Snapshot | None = None
        self._pending: deque[Fill] = deque()
        self._fill_count = 0
        self.markouts: list[dict] = []
        self.side_markouts = {s: RollingMoments(window) for s in Side}
        self.invalid_reason = ''

    def update(self, market: Snapshot, fills: list[Fill], inventory: int, inventory_limit: int) -> Features:
        for fill in fills[self._fill_count:]:
            self._pending.append(fill)
        self._fill_count = len(fills)
        mid = market.mid
        if mid is None or not 0 <= market.time_ms - market.data_time_ms <= self.stale_ms:
            self.invalid_reason = 'invalid_or_stale_market'
            return Features()
        if self.previous is not None and (market.time_ms < self.previous.time_ms or
                                          market.data_time_ms < self.previous.data_time_ms):
            self.invalid_reason = 'reordered_market'
            return Features()
        expected = self.last_trade + 1
        for trade in market.trades:
            if trade.sequence <= self.last_trade:
                continue
            if trade.sequence != expected:
                self.invalid_reason = 'trade_sequence_gap'
                return Features()
            expected += 1
        self.invalid_reason = ''
        while self._pending and self._pending[0].time_ms + self.markout_ms <= market.time_ms:
            fill = self._pending.popleft()
            value = int(fill.side) * (mid - fill.price)
            self.side_markouts[fill.side].add(value)
            self.markouts.append({"execution_id": fill.execution_id, "fill_time_ms": fill.time_ms,
                                  "observed_time_ms": market.time_ms, "quantity": fill.quantity,
                                  "side": int(fill.side), "markout_ticks": value})
        bid, bq = market.bids[0]
        ask, aq = market.asks[0]
        dt = (market.time_ms - self.previous.time_ms) / 1000 if self.previous else 0
        ofi = 0.0
        cancellation_rate = 0.0
        if self.previous is not None and self.previous.mid is not None and dt > 0:
            pb, pbq = self.previous.bids[0]
            pa, paq = self.previous.asks[0]
            # Cont et al.: supply/demand change at the best prices.
            ofi = ((bq if bid >= pb else 0) - (pbq if bid <= pb else 0)
                   - (aq if ask <= pa else 0) + (paq if ask >= pa else 0)) / max(1, bq + aq)
            self.returns.add((mid - self.previous.mid) / sqrt(dt))
            cancellation_rate = max(0, market.cancellations - self.previous.cancellations) / dt
        self.flow.add(ofi)
        for trade in market.trades:
            if trade.sequence > self.last_trade and trade.time_ms <= market.time_ms:
                self.trade_window.append(trade)
                self.last_trade = trade.sequence
        cutoff = market.time_ms - 1000
        while self.trade_window and self.trade_window[0].time_ms < cutoff:
            self.trade_window.popleft()
        buys = sum(t.quantity for t in self.trade_window if t.aggressor == Side.BUY)
        sells = sum(t.quantity for t in self.trade_window if t.aggressor == Side.SELL)
        depth = sum(q for _, q in market.bids + market.asks)
        withdrawal = max(0.0, 1 - depth / max(1, self.depths.mean)) if self.depths.values else 0.0
        self.depths.add(depth)
        self.mids.append((market.time_ms, mid))
        elapsed = max(0.001, (market.time_ms - self.mids[0][0]) / 1000)
        momentum = (mid - self.mids[0][1]) / elapsed
        self.previous = market
        return Features(True, mid, (ask * bq + bid * aq) / (bq + aq), ask - bid,
                        (bq - aq) / (bq + aq), self.flow.mean, sqrt(self.returns.variance),
                        buys, sells, len(self.trade_window), depth, withdrawal, cancellation_rate,
                        momentum, self.side_markouts[Side.BUY].mean, self.side_markouts[Side.SELL].mean,
                        inventory / inventory_limit)
