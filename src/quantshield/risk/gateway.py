"""Reserve before dispatch; release only after sequenced exchange reports."""
from collections import Counter
from dataclasses import dataclass
from quantshield.accounting.ledger import Ledger, fee_units
from quantshield.core.config import Config, RiskConfig
from quantshield.core.models import Order, PortfolioView, Quote, Report, Side, Snapshot
from quantshield.exchange.engine import Exchange


@dataclass(slots=True)
class Reservation:
    order: Order
    remaining: int
    cancelling: bool = False


class RiskGateway:
    def __init__(self, owner: str, exchange: Exchange, config: Config, limits: RiskConfig | None = None):
        self.owner, self.config, self.limits = owner, config, limits or config.risk
        self.ledger = Ledger(config.capital, config.tick_value)
        self.pending: dict[str, Reservation] = {}
        self.rejections: Counter[str] = Counter()
        self.killed = False
        self.kill_reason = ""
        self.market: Snapshot | None = None
        self._exchange = exchange
        self.__capability = exchange.register_gateway(owner, self.receive)
        self._next_order = 0
        self._next_report = 1
        self._buffer: dict[int, Report] = {}
        self.submitted_quantity = 0
        self.cancel_requests = 0
        self.history: list[dict] = []

    def receive(self, report: Report) -> None:
        if report.sequence < self._next_report:
            return
        if report.sequence in self._buffer and self._buffer[report.sequence] != report:
            raise ValueError("conflicting report sequence")
        self._buffer[report.sequence] = report
        while self._next_report in self._buffer:
            message = self._buffer.pop(self._next_report)
            self._next_report += 1
            reservation = self.pending.get(message.order_id)
            if message.fill is not None:
                if reservation is None:
                    raise RuntimeError("fill for unreserved order")
                fill = message.fill
                if (fill.order_id != message.order_id or fill.side != reservation.order.side or
                        type(fill.quantity) is not int or type(fill.price) is not int or
                        fill.quantity <= 0 or fill.price <= 0):
                    raise ValueError("execution disagrees with reserved order")
                if fill.execution_id not in self.ledger.executions and fill.quantity > reservation.remaining:
                    raise ValueError("execution exceeds remaining reservation")
                if self.ledger.apply(message.fill):
                    reservation.remaining -= message.fill.quantity
                    if reservation.remaining < 0:
                        raise RuntimeError("overfill")
            if message.kind == "terminal":
                self.pending.pop(message.order_id, None)
            self.history.append({"time_ms": self._exchange.loop.now, "order_id": message.order_id,
                                 "kind": message.kind, "sequence": message.sequence})

    def observe(self, market: Snapshot) -> None:
        self.market = market
        if not self.fresh():
            self.cancel_all()
            return
        mid = market.mid
        assert mid is not None
        equity = self.ledger.mark(mid)
        limits = self.limits
        if equity < limits.min_capital:
            self.kill("capital")
        elif self.ledger.starting_capital - equity >= limits.max_loss:
            self.kill("loss")
        elif self.ledger.peak_equity - equity >= limits.max_drawdown:
            self.kill("drawdown")
        elif abs(self.ledger.inventory) * mid * self.config.tick_value > limits.max_exposure:
            self.kill("price_gap_exposure")

    def fresh(self) -> bool:
        return (self.market is not None and self.market.mid is not None and
                0 <= self._exchange.loop.now - self.market.data_time_ms <= self.limits.stale_ms and
                self.market.time_ms <= self._exchange.loop.now)

    def worst_inventory(self) -> tuple[int, int]:
        buys = sum(r.remaining for r in self.pending.values() if r.order.side == Side.BUY)
        sells = sum(r.remaining for r in self.pending.values() if r.order.side == Side.SELL)
        return self.ledger.inventory - sells, self.ledger.inventory + buys

    def place(self, quote: Quote, *, market: bool = False) -> str | None:
        self._next_order += 1
        order = Order(f"{self.owner}:{self._next_order}", self.owner, quote.side, quote.price, quote.quantity, market)
        reason = self._check(order)
        if reason:
            self.rejections[reason] += 1
            return None
        self.pending[order.order_id] = Reservation(order, order.quantity)
        self.submitted_quantity += order.quantity
        self._exchange.send(self.__capability, order)
        return order.order_id

    def _check(self, order: Order) -> str | None:
        try:
            order.validate(self.config.lot)
        except (ValueError, TypeError):
            return "invalid"
        if self.killed:
            return "kill_switch"
        if not self.fresh():
            return "stale_or_empty"
        lim = self.limits
        if order.quantity > lim.max_order:
            return "order_size"
        if len(self.pending) >= lim.max_orders:
            return "order_count"
        low, high = self.worst_inventory()
        low -= order.quantity if order.side == Side.SELL else 0
        high += order.quantity if order.side == Side.BUY else 0
        if low < -lim.max_inventory or high > lim.max_inventory:
            return "inventory"
        assert self.market is not None and self.market.mid is not None
        price = max(order.price, self.market.mid, *(r.order.price for r in self.pending.values()))
        if max(abs(low), abs(high)) * price * self.config.tick_value > lim.max_exposure:
            return "exposure"
        # Conservative full collateral for all pending notional plus current inventory.
        reserved = sum(r.remaining * r.order.price * self.config.tick_value for r in self.pending.values())
        notional = order.price * order.quantity * self.config.tick_value
        fee = max(0, fee_units(notional, max(self.config.maker_fee_ppm, self.config.taker_fee_ppm)))
        free = self.ledger.equity(self.market.mid) - abs(self.ledger.inventory) * price * self.config.tick_value - reserved - notional - fee
        if free < lim.min_capital:
            return "capital"
        for r in self.pending.values():
            if r.order.side != order.side and ((order.side == Side.BUY and order.price >= r.order.price) or
                                               (order.side == Side.SELL and order.price <= r.order.price)):
                return "self_trade"
        return None

    def cancel(self, order_id: str) -> None:
        item = self.pending.get(order_id)
        if item is not None and not item.cancelling:
            item.cancelling = True
            self.cancel_requests += 1
            self._exchange.cancel(self.__capability, order_id)

    def cancel_all(self) -> None:
        for order_id in tuple(self.pending):
            self.cancel(order_id)

    def kill(self, reason: str = "manual") -> None:
        self.killed, self.kill_reason = True, reason
        self.cancel_all()

    def recover(self) -> bool:
        if self.pending or not self.fresh():
            return False
        self.killed = False
        self.kill_reason = ""
        assert self.market is not None
        self.observe(self.market)
        return not self.killed

    def portfolio(self) -> PortfolioView:
        mid = self.market.mid if self.market is not None else None
        value = self.ledger.equity(mid) if mid is not None else self.ledger.cash
        return PortfolioView(self.ledger.inventory, self.ledger.cash, int(value), self.killed)
