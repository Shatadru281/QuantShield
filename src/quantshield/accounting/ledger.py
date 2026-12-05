"""Integer cash; Fraction average-cost basis avoids rounding drift."""
from fractions import Fraction
from quantshield.core.models import Fill, Side


def fee_units(notional: int, ppm: int) -> int:
    product = notional * ppm
    return (1 if product >= 0 else -1) * ((abs(product) + 500_000) // 1_000_000)


class Ledger:
    def __init__(self, capital: int, tick_value: int):
        if type(capital) is not int or capital <= 0 or type(tick_value) is not int or tick_value <= 0:
            raise ValueError('capital and tick value must be positive integers')
        self.starting_capital = capital
        self.cash = capital
        self.tick_value = tick_value
        self.inventory = 0
        self.average = Fraction(0)
        self.realized = Fraction(0)
        self.fees = 0
        self.executions: dict[str, Fill] = {}
        self.fills: list[Fill] = []
        self.peak_equity = Fraction(capital)
        self.max_drawdown = Fraction(0)
        self.opened_ms: int | None = None
        self.closed_holding_ms: list[int] = []

    def apply(self, fill: Fill) -> bool:
        fill.validate()
        if fill.execution_id in self.executions:
            if self.executions[fill.execution_id] != fill:
                raise ValueError("conflicting duplicate execution")
            return False
        if self.fills and fill.time_ms < self.fills[-1].time_ms:
            raise ValueError("execution clock moved backwards")
        old = self.inventory
        change = int(fill.side) * fill.quantity
        price = fill.price * self.tick_value
        new = old + change
        if old == 0 or old * change > 0:
            self.average = (self.average * abs(old) + price * abs(change)) / abs(new)
        else:
            closing = min(abs(old), abs(change))
            self.realized += closing * (price - self.average) * (1 if old > 0 else -1)
            if new == 0:
                self.average = Fraction(0)
            elif old * new < 0:
                self.average = Fraction(price)
        if old and (new == 0 or old * new < 0) and self.opened_ms is not None:
            self.closed_holding_ms.append(fill.time_ms - self.opened_ms)
            self.opened_ms = None
        if new and (old == 0 or old * new < 0):
            self.opened_ms = fill.time_ms
        self.inventory = new
        self.cash -= change * price + fill.fee
        self.fees += fill.fee
        self.executions[fill.execution_id] = fill
        self.fills.append(fill)
        return True

    def equity(self, mid: float | Fraction) -> Fraction:
        return Fraction(self.cash) + self.inventory * Fraction(mid) * self.tick_value

    def unrealized(self, mid: float | Fraction) -> Fraction:
        return self.inventory * (Fraction(mid) * self.tick_value - self.average)

    def mark(self, mid: float | Fraction) -> Fraction:
        value = self.equity(mid)
        self.peak_equity = max(self.peak_equity, value)
        self.max_drawdown = max(self.max_drawdown, self.peak_equity - value)
        if value - self.starting_capital != self.realized + self.unrealized(mid) - self.fees:
            raise RuntimeError("accounting identity violated")
        return value
