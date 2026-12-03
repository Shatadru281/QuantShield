from quantshield.core.models import PortfolioView, Quote, Side, Snapshot
from quantshield.risk.gateway import RiskGateway


class SimulatedAdapter:
    """Cancel/ack/new replacement: no optimistic release of pending exposure."""
    def __init__(self, gateway: RiskGateway):
        self._gateway = gateway
        self.last_refresh = -10**12

    def observe(self, snapshot: Snapshot) -> None:
        self._gateway.observe(snapshot)

    def portfolio(self) -> PortfolioView:
        return self._gateway.portfolio()

    def quotes(self, desired: tuple[Quote, ...], now_ms: int, refresh_ms: int, threshold: int) -> None:
        target = {q.side: q for q in desired}
        refresh = now_ms - self.last_refresh >= refresh_ms
        changed = False
        for side in Side:
            live = [r for r in self._gateway.pending.values() if r.order.side == side]
            q = target.get(side)
            if q is None:
                for r in live:
                    self._gateway.cancel(r.order.order_id)
                continue
            if not live:
                self._gateway.place(q)
                changed = True
            elif refresh:
                for r in live:
                    if abs(r.order.price - q.price) >= threshold or r.remaining != q.quantity:
                        self._gateway.cancel(r.order.order_id)
                        changed = True
        if changed:
            self.last_refresh = now_ms

    def stop(self) -> None:
        self._gateway.kill("shutdown")
