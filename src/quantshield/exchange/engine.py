from collections import defaultdict, deque
from collections.abc import Callable
from functools import partial
from quantshield.accounting.ledger import fee_units
from quantshield.core.config import Config
from quantshield.core.events import EventLoop
from quantshield.core.models import Fill, Order, Report, Side, Snapshot, Trade
from quantshield.exchange.book import OrderBook


class Exchange:
    """Only registered risk gateways receive a command capability.

    This is an application boundary, not a sandbox against malicious Python code.
    The strategy receives neither this object nor a capability.
    """
    def __init__(self, loop: EventLoop, config: Config):
        config.validate()
        self.loop, self.config = loop, config
        self.book = OrderBook(config.lot)
        self._caps: dict[object, str] = {}
        self._receivers: dict[str, Callable[[Report], None]] = {}
        self._seq: dict[str, int] = defaultdict(int)
        self._cancelled: set[tuple[str, str]] = set()
        self._commands: dict[str, Order] = {}
        self._trade_seq = 0
        self.trades: deque[Trade] = deque(maxlen=4096)
        self.fee_balance = 0
        self.cancellations = 0
        self.last_update = 0
        self.matched_quantity = 0
        self.submitted = 0

    def register_gateway(self, owner: str, receive: Callable[[Report], None]) -> object:
        if not isinstance(owner, str) or not owner or not callable(receive):
            raise ValueError("invalid gateway registration")
        if owner in self._receivers:
            raise ValueError("owner already registered")
        token = object()
        self._caps[token] = owner
        self._receivers[owner] = receive
        return token

    @property
    def now_ms(self) -> int:
        return self.loop.now

    def _owner(self, token: object) -> str:
        if token not in self._caps:
            raise PermissionError("risk gateway capability required")
        return self._caps[token]

    def send(self, token: object, order: Order) -> None:
        if self._owner(token) != order.owner:
            raise PermissionError("owner mismatch")
        order.validate(self.config.lot)
        previous = self._commands.get(order.order_id)
        if previous is not None:
            if previous != order:
                raise ValueError("conflicting duplicate command")
            return
        self._commands[order.order_id] = order
        self.loop.schedule(self.loop.now + self.config.execution_latency_ms, partial(self._accept, order))

    def cancel(self, token: object, order_id: str) -> None:
        owner = self._owner(token)
        order = self._commands.get(order_id)
        if order is None or order.owner != owner:
            raise ValueError("cancel for unknown or foreign order")
        self.loop.schedule(self.loop.now + self.config.cancel_latency_ms, partial(self._cancel, owner, order_id))

    def _report(self, owner: str, order_id: str, kind: str, fill: Fill | None = None) -> None:
        self._seq[owner] += 1
        seq = self._seq[owner]
        report = Report(seq, order_id, kind, fill)
        # Deterministic network reordering, independent of market random stream.
        delay = self.config.report_latency_ms + (seq % 3) * self.config.report_jitter_ms
        self.loop.schedule(self.loop.now + delay, partial(self._receivers[owner], report))
        if self.config.duplicate_reports:
            self.loop.schedule(self.loop.now + delay + 1, partial(self._receivers[owner], report))

    def _cancel(self, owner: str, order_id: str) -> None:
        # Tombstone prevents a cancel-before-new race from resurrecting the order.
        self._cancelled.add((owner, order_id))
        if self.book.cancel(order_id, owner):
            self.cancellations += 1
            self.last_update = self.loop.now
        self._report(owner, order_id, "terminal")

    def _accept(self, order: Order) -> None:
        self.submitted += 1
        if (order.owner, order.order_id) in self._cancelled:
            self._report(order.owner, order.order_id, "terminal")
            return
        matches, remaining, status = self.book.submit(order)
        self.last_update = self.loop.now
        self._report(order.owner, order.order_id, "accepted")
        for match in matches:
            self._trade_seq += 1
            self.matched_quantity += match.quantity
            self.trades.append(Trade(self._trade_seq, self.loop.now, match.price, match.quantity, order.side))
            for participant, maker in ((match.maker, True), (order, False)):
                ppm = self.config.maker_fee_ppm if maker else self.config.taker_fee_ppm
                fee = fee_units(match.price * self.config.tick_value * match.quantity, ppm)
                self.fee_balance += fee
                fill = Fill(f"{self._trade_seq}:{participant.owner}", participant.order_id, participant.side,
                            match.quantity, match.price, fee, self.loop.now, maker)
                self._report(participant.owner, participant.order_id, "fill", fill)
            if match.maker.order_id not in self.book.orders:
                self._report(match.maker.owner, match.maker.order_id, "terminal")
        if not remaining or order.market or status == "self_cancel":
            self._report(order.owner, order.order_id, "terminal")

    def snapshot(self, depth: int = 5, since_sequence: int = 0) -> Snapshot:
        recent = []
        for trade in reversed(self.trades):
            if trade.sequence <= since_sequence:
                break
            recent.append(trade)
        return Snapshot(self.loop.now, self.last_update, self.book.depth(Side.BUY, depth),
                        self.book.depth(Side.SELL, depth), tuple(reversed(recent)), self.cancellations)
