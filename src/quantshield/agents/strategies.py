from math import ceil, floor, isfinite, log1p
from quantshield.analytics.features import Features
from quantshield.analytics.toxicity import StatisticalToxicity, Toxicity
from quantshield.core.config import StrategyConfig
from quantshield.core.models import PortfolioView, Quote, Side, Snapshot


def bounded_passive_prices(market: Snapshot, bid: int, ask: int, config: StrategyConfig) -> tuple[int, int] | None:
    """Project the rounded pair onto tick, spread and passive constraints together."""
    width = max(ceil(config.min_spread), min(floor(config.max_spread), ask - bid))
    lower = max(1, market.bids[0][0] + 1 - width)
    upper = min(10**9 - width, market.asks[0][0] - 1)
    if lower > upper or width < 1:
        return None
    projected_bid = max(lower, min(upper, floor((bid + ask - width) / 2)))
    return projected_bid, projected_bid + width


class FixedSpread:
    def __init__(self, config: StrategyConfig, lot: int = 1):
        self.config, self.lot = config, lot
        self.session_end_ms: int | None = None

    def horizon(self, now_ms: int) -> float:
        return self.config.horizon_s if self.session_end_ms is None else min(self.config.horizon_s, max(0, (self.session_end_ms - now_ms) / 1000))

    def decide(self, market: Snapshot, portfolio: PortfolioView, features=None) -> tuple[Quote, ...]:
        if market.mid is None or portfolio.killed:
            return ()
        half = self.config.half_spread
        pair = bounded_passive_prices(market, floor(market.mid - half), ceil(market.mid + half), self.config)
        return () if pair is None else (Quote(Side.BUY, pair[0], self.config.quantity),
                                       Quote(Side.SELL, pair[1], self.config.quantity))

    def refresh(self, features=None) -> int:
        return self.config.refresh_ms


def avellaneda_stoikov(mid: float, inventory: int, gamma: float, sigma: float,
                      tau: float, k: float) -> tuple[float, float]:
    """Ticks, shares, seconds: sigma in ticks/sqrt(second); gamma and k in 1/tick.

    Share counts are dimensionless units of the instrument; gamma's inventory
    normalization is calibrated to those units. This is the supplied approximation.
    """
    if not all(isfinite(x) for x in (mid, inventory, gamma, sigma, tau, k)):
        raise ValueError("nonfinite model input")
    if gamma <= 0 or k <= 0 or sigma < 0 or tau < 0:
        raise ValueError("invalid model domain")
    risk = gamma * sigma * sigma * tau
    # log1p is accurate for small gamma/k; zero-limit avoids division underflow.
    ratio = gamma / k
    liquidity = 2 / k if ratio < 1e-8 else 2 * log1p(ratio) / gamma
    reservation, spread = mid - inventory * risk, risk + liquidity
    if not isfinite(reservation) or not isfinite(spread):
        raise ValueError("model overflow")
    return reservation, spread


class AvellanedaStoikov(FixedSpread):
    def decide(self, market: Snapshot, portfolio: PortfolioView, features: Features | None = None) -> tuple[Quote, ...]:
        if market.mid is None or portfolio.killed or features is None or not features.valid:
            return ()
        q = portfolio.inventory if self.config.inventory_management else 0
        sigma = features.sigma if self.config.volatility_adaptation else 1.0
        tau = self.horizon(market.time_ms)
        try:
            reservation, spread = avellaneda_stoikov(market.mid, q, self.config.gamma, sigma, tau, self.config.k)
        except (ValueError, OverflowError):
            return ()
        spread = max(self.config.min_spread, min(self.config.max_spread, spread))
        reservation = max(market.mid - self.config.max_spread, min(market.mid + self.config.max_spread, reservation))
        return self._quotes(market, reservation, spread, Toxicity(0, 0), features)

    def _quotes(self, market: Snapshot, reservation: float, spread: float,
                toxicity: Toxicity, features: Features) -> tuple[Quote, ...]:
        bid = floor(reservation - min(self.config.max_spread / 2, spread / 2 * (1 + toxicity.bid)))
        ask = ceil(reservation + min(self.config.max_spread / 2, spread / 2 * (1 + toxicity.ask)))
        pair = bounded_passive_prices(market, bid, ask, self.config)
        if pair is None:
            return ()
        result = []
        for side, score in ((Side.BUY, toxicity.bid), (Side.SELL, toxicity.ask)):
            if score >= self.config.suspend_score:
                continue
            size = self.config.quantity
            if isinstance(self, Adaptive) and self.config.dynamic_size:
                inventory_penalty = max(0, int(side) * features.inventory_utilization)
                size = max(self.lot, int(size * (1 - 0.7 * score) / (1 + features.sigma / 10) * (1 - 0.7 * inventory_penalty)) // self.lot * self.lot)
            result.append(Quote(side, pair[0 if side == Side.BUY else 1], size))
        return tuple(result)


class Adaptive(AvellanedaStoikov):
    def __init__(self, config: StrategyConfig, lot: int = 1):
        super().__init__(config, lot)
        self.detector = StatisticalToxicity()
        self.last_toxicity = Toxicity(0, 0)

    def decide(self, market: Snapshot, portfolio: PortfolioView, features: Features | None = None) -> tuple[Quote, ...]:
        if market.mid is None or portfolio.killed or features is None or not features.valid:
            self.last_toxicity = Toxicity(1, 1)
            return ()
        self.last_toxicity = self.detector.score(features) if self.config.toxicity else Toxicity(0, 0)
        gamma = self.config.gamma * min(4, 1 + max(self.last_toxicity.bid, self.last_toxicity.ask) * 2)
        sigma = features.sigma if self.config.volatility_adaptation else 1.0
        q = portfolio.inventory if self.config.inventory_management else 0
        try:
            reservation, spread = avellaneda_stoikov(market.mid, q, gamma, sigma, self.horizon(market.time_ms), self.config.k)
        except (ValueError, OverflowError):
            return ()
        spread = max(self.config.min_spread, min(self.config.max_spread, spread))
        reservation = max(market.mid - self.config.max_spread, min(market.mid + self.config.max_spread, reservation))
        return self._quotes(market, reservation, spread, self.last_toxicity, features)

    def refresh(self, features: Features | None = None) -> int:
        severity = max(self.last_toxicity.bid, self.last_toxicity.ask)
        return max(50, round(self.config.refresh_ms / (1 + 2 * severity)))


def make_strategy(name: str, config: StrategyConfig, lot: int = 1) -> FixedSpread:
    return {"fixed": FixedSpread, "as": AvellanedaStoikov, "adaptive": Adaptive}[name](config, lot)
