"""Reserve before dispatch; validate before commit; never infer missing fills."""
from collections import Counter
from dataclasses import dataclass, replace
from fractions import Fraction
from quantshield.accounting.ledger import Ledger, fee_units
from quantshield.adapters.protocol import ExecutionTransport
from quantshield.core.config import Config, RiskConfig
from quantshield.core.models import Order, PortfolioView, Quote, Report, Side, Snapshot


@dataclass(slots=True)
class Reservation:
    order: Order
    remaining: int
    cancelling: bool = False


class RiskGateway:
    def __init__(self, owner: str, exchange: ExecutionTransport, config: Config, limits: RiskConfig | None = None):
        replace(config, risk=limits or config.risk).validate()
        self.owner, self.config, self.limits = owner, config, limits or config.risk
        self.ledger = Ledger(config.capital, config.tick_value)
        self.pending: dict[str, Reservation] = {}
        self.rejections: Counter[str] = Counter()
        self.killed = False
        self.kill_reason = ''
        self.market: Snapshot | None = None
        self._last_mid: Fraction | None = None
        self._market_clock = (-1, -1)
        self._exchange = exchange
        self.__capability = exchange.register_gateway(owner, self.receive)
        self._next_order = 0
        self._next_report = 1
        self._buffer: dict[int, Report] = {}
        self._processed: dict[int, Report] = {}
        self._orders: dict[str, Order] = {}
        self._accepted: set[str] = set()
        self._gap_since: int | None = None
        self.integrity_error = ''
        self.submitted_quantity = 0
        self.cancel_requests = 0
        self.history: list[dict] = []

    def receive(self, report: Report) -> None:
        """Atomic per report, including when a valid prefix precedes a bad report."""
        try:
            self.poll()
            if (not isinstance(report, Report) or type(report.sequence) is not int or report.sequence < 1 or
                    not isinstance(report.order_id, str) or report.order_id not in self._orders or
                    report.kind not in ('accepted', 'fill', 'terminal') or
                    (report.kind == 'fill') != (report.fill is not None)):
                raise ValueError('invalid execution report')
            if report.sequence < self._next_report:
                if self._processed[report.sequence] != report:
                    raise ValueError('conflicting processed report sequence')
                return
            if report.sequence - self._next_report >= self.limits.report_buffer_limit:
                raise ValueError('execution report sequence gap exceeds buffer limit')
            previous = self._buffer.get(report.sequence)
            if previous is not None and previous != report:
                raise ValueError('conflicting buffered report sequence')
            self._buffer[report.sequence] = report
            while self._next_report in self._buffer:
                message = self._buffer[self._next_report]
                try:
                    self._apply_report(message)
                except (ValueError, TypeError, AttributeError):
                    del self._buffer[self._next_report]  # Sequence remains uncommitted.
                    raise
                del self._buffer[self._next_report]
                self._processed[self._next_report] = message
                self._next_report += 1
                self.history.append({'time_ms': self._exchange.now_ms, 'order_id': message.order_id,
                                     'kind': message.kind, 'sequence': message.sequence})
                self._enforce_limits()
            if self._buffer:
                if self._gap_since is None:
                    self._gap_since = self._exchange.now_ms
            else:
                self._gap_since = None
        except (ValueError, TypeError, AttributeError) as error:
            self.integrity_error = str(error)
            self.kill('report_integrity')
            raise ValueError(self.integrity_error) from error

    def _apply_report(self, message: Report) -> None:
        reservation = self.pending.get(message.order_id)
        if message.kind == 'fill':
            fill = message.fill
            if fill is None:
                raise ValueError('missing fill')
            fill.validate()
            order = self._orders[message.order_id]
            if (fill.order_id != message.order_id or fill.side != order.side or
                    fill.quantity % self.config.lot or fill.time_ms > self._exchange.now_ms or
                    (order.side == Side.BUY and fill.price > order.price) or
                    (order.side == Side.SELL and fill.price < order.price) or
                    (fill.maker and (order.market or fill.price != order.price))):
                raise ValueError('execution disagrees with reserved order')
            ppm = self.config.maker_fee_ppm if fill.maker else self.config.taker_fee_ppm
            if fill.fee != fee_units(fill.price * fill.quantity * self.config.tick_value, ppm):
                raise ValueError('execution fee disagrees with configured schedule')
            previous = self.ledger.executions.get(fill.execution_id)
            if previous is not None:
                if previous != fill:
                    raise ValueError('conflicting duplicate execution')
                return
            if reservation is None or message.order_id not in self._accepted:
                raise ValueError('fill for unaccepted or closed order')
            if fill.quantity > reservation.remaining:
                raise ValueError('execution exceeds remaining reservation')
            self.ledger.apply(fill)
            reservation.remaining -= fill.quantity
        elif message.kind == 'accepted':
            if reservation is None or message.order_id in self._accepted:
                raise ValueError('invalid acceptance transition')
            self._accepted.add(message.order_id)
        else:
            # Repeated terminal acknowledgements are valid for cancel-before-new.
            self.pending.pop(message.order_id, None)

    def poll(self) -> None:
        """Call on every heartbeat; transport integrations must poll while data is idle."""
        if self._gap_since is not None and self._exchange.now_ms - self._gap_since >= self.limits.report_timeout_ms:
            self.integrity_error = 'execution report gap timed out; reconciliation required'
            self.kill('report_timeout')
        if self.killed or not self.fresh():
            self.cancel_all()

    def observe(self, market: Snapshot) -> None:
        self.poll()
        if (market.mid is None or market.time_ms < self._market_clock[0] or
                market.data_time_ms < self._market_clock[1] or market.time_ms > self._exchange.now_ms):
            self.market = None
            self.rejections['invalid_or_reordered_market'] += 1
            self.cancel_all()
            return
        self.market = market
        self._market_clock = (market.time_ms, market.data_time_ms)
        if not self.fresh():
            self.cancel_all()
            return
        self._last_mid = Fraction(market.bids[0][0] + market.asks[0][0], 2)
        self._enforce_limits()

    def _enforce_limits(self) -> None:
        if self._last_mid is None:
            return
        equity = self.ledger.mark(self._last_mid)
        if self.killed:
            return
        limits = self.limits
        low, high = self.worst_inventory()
        price = max(self._last_mid, *(r.order.price for r in self.pending.values()), 0)
        if equity < limits.min_capital:
            self.kill('capital')
        elif self.ledger.starting_capital - equity >= limits.max_loss:
            self.kill('loss')
        elif self.ledger.peak_equity - equity >= limits.max_drawdown:
            self.kill('drawdown')
        elif low < -limits.max_inventory or high > limits.max_inventory:
            self.kill('inventory')
        elif max(abs(low), abs(high)) * price * self.config.tick_value > limits.max_exposure:
            self.kill('price_gap_exposure')
        elif self._free_capital(price) < limits.min_capital:
            self.kill('reserved_capital')

    def fresh(self) -> bool:
        return (self.market is not None and self.market.mid is not None and
                0 <= self._exchange.now_ms - self.market.data_time_ms <= self.limits.stale_ms and
                self.market.time_ms <= self._exchange.now_ms)

    def worst_inventory(self) -> tuple[int, int]:
        buys = sum(r.remaining for r in self.pending.values() if r.order.side == Side.BUY)
        sells = sum(r.remaining for r in self.pending.values() if r.order.side == Side.SELL)
        return self.ledger.inventory - sells, self.ledger.inventory + buys

    def _collateral(self, order: Order, quantity: int, reference: Fraction | int) -> Fraction:
        notional_per_lot = reference * self.config.tick_value * self.config.lot
        ppm = max(0, self.config.maker_fee_ppm, self.config.taker_fee_ppm)
        # Ceiling per smallest fill covers all partitions and half-away rounding.
        fee_per_lot = -(-notional_per_lot * ppm // 1_000_000)
        adverse_entry = max(0, int(order.side) * (order.price - self._last_mid))
        return quantity * (reference + adverse_entry) * self.config.tick_value + quantity // self.config.lot * fee_per_lot

    def _free_capital(self, price: Fraction | int) -> Fraction:
        if self._last_mid is None:
            return Fraction(0)
        reserved = sum(self._collateral(r.order, r.remaining, price) for r in self.pending.values())
        return self.ledger.equity(self._last_mid) - abs(self.ledger.inventory) * price * self.config.tick_value - reserved

    def place(self, quote: Quote, *, market: bool = False) -> str | None:
        self.poll()
        self._enforce_limits()
        self._next_order += 1
        order = Order(f'{self.owner}:{self._next_order}', self.owner, quote.side, quote.price, quote.quantity, market)
        reason = self._check(order)
        if reason:
            self.rejections[reason] += 1
            return None
        self.pending[order.order_id] = Reservation(order, order.quantity)
        self._orders[order.order_id] = order
        self.submitted_quantity += order.quantity
        try:
            self._exchange.send(self.__capability, order)
        except Exception as error:
            # Delivery may have succeeded: retain the entire reservation.
            self.integrity_error = f'uncertain send: {error}'
            self.kill('transport_error')
            raise
        return order.order_id

    def _check(self, order: Order) -> str | None:
        try:
            order.validate(self.config.lot)
        except (ValueError, TypeError):
            return 'invalid'
        if self.killed:
            return 'kill_switch'
        if not self.fresh():
            return 'stale_or_empty'
        lim = self.limits
        if order.quantity > lim.max_order:
            return 'order_size'
        if len(self.pending) >= lim.max_orders:
            return 'order_count'
        low, high = self.worst_inventory()
        low -= order.quantity if order.side == Side.SELL else 0
        high += order.quantity if order.side == Side.BUY else 0
        if low < -lim.max_inventory or high > lim.max_inventory:
            return 'inventory'
        price = max(order.price, self._last_mid, *(r.order.price for r in self.pending.values()))
        if max(abs(low), abs(high)) * price * self.config.tick_value > lim.max_exposure:
            return 'exposure'
        if self._free_capital(price) - self._collateral(order, order.quantity, price) < lim.min_capital:
            return 'capital'
        for r in self.pending.values():
            if r.order.side != order.side and ((order.side == Side.BUY and order.price >= r.order.price) or
                                               (order.side == Side.SELL and order.price <= r.order.price)):
                return 'self_trade'
        return None

    def cancel(self, order_id: str) -> None:
        item = self.pending.get(order_id)
        if item is not None and not item.cancelling:
            try:
                self._exchange.cancel(self.__capability, order_id)
            except Exception as error:
                self.integrity_error = f'uncertain cancel: {error}'
                self.killed, self.kill_reason = True, 'transport_error'
                self.history.append({'time_ms': self._exchange.now_ms, 'order_id': order_id,
                                     'kind': 'cancel_error', 'error': str(error)})
                return  # Retain reservation; later heartbeat retries cancellation.
            item.cancelling = True
            self.cancel_requests += 1

    def cancel_all(self) -> None:
        for order_id in tuple(self.pending):
            self.cancel(order_id)

    def kill(self, reason: str = 'manual') -> None:
        if not self.killed:
            self.killed, self.kill_reason = True, reason
        self.cancel_all()

    def recover(self) -> bool:
        self.poll()
        if self.integrity_error or self._buffer or self.pending or not self.fresh():
            return False
        self.killed = False
        self.kill_reason = ''
        self._enforce_limits()
        return not self.killed

    def portfolio(self) -> PortfolioView:
        value = self.ledger.equity(self._last_mid) if self._last_mid is not None else Fraction(self.ledger.cash)
        return PortfolioView(self.ledger.inventory, self.ledger.cash, value, self.killed)
