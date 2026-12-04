"""Privileged market generator. Latent variables never enter agent inputs."""
from dataclasses import dataclass
import numpy as np
from quantshield.core.config import Config

REGIMES = ("normal", "bull", "bear", "sideways", "high_volatility", "low_liquidity",
           "toxic", "flash_crash", "spread_expansion", "transitions", "extreme_arrivals", "latency_race")


@dataclass(frozen=True)
class MarketPulse:
    reference: int
    fundamental: float
    spread: int
    withdraw: bool
    events: tuple[tuple[str, int, int], ...]
    regime: str


class Scenario:
    def __init__(self, config: Config):
        if config.regime not in REGIMES:
            raise ValueError("unknown regime")
        self.c = config
        streams = np.random.SeedSequence(config.seed).spawn(2)
        self.price_rng, self.flow_rng = (np.random.default_rng(x) for x in streams)
        self.fundamental = float(config.initial_price)
        self.reference = float(config.initial_price)

    def advance(self, step: int) -> MarketPulse:
        c = self.c
        regime = c.regime
        if regime == "transitions":
            regime = ("normal", "bull", "toxic", "high_volatility")[min(3, step * 4 // c.steps)]
        drift = c.drift + (0.13 if regime == "bull" else -0.13 if regime == "bear" else 0)
        sigma = c.fundamental_sigma * (4 if regime in {"high_volatility", "flash_crash"} else 1)
        if regime == "sideways":
            drift += 0.025 * (c.initial_price - self.fundamental)
        self.fundamental = max(100, self.fundamental + drift + sigma * self.price_rng.normal())
        if regime == "flash_crash" and step == c.steps // 2:
            self.fundamental = max(100, self.fundamental - 180)
        self.reference += 0.3 * (self.fundamental - self.reference)
        withdraw = regime == "low_liquidity" and step % 40 < 10
        withdraw |= regime == "flash_crash" and c.steps // 2 <= step < c.steps // 2 + 12
        spread = 14 if regime == "spread_expansion" and step > c.steps // 2 else 6
        rate = c.arrival_rate * (10 if regime == "extreme_arrivals" else 1)
        count = int(self.flow_rng.poisson(rate))
        events = []
        for _ in range(count):
            kind_draw = self.flow_rng.random()
            kinds = ("noise", "informed", "momentum", "reversion", "aggressive", "burst")
            kind = kinds[min(5, int(kind_draw * 6))]
            if regime == "toxic" and kind_draw < 0.7:
                kind = "informed"
            direction = 1 if self.flow_rng.random() > 0.5 else -1
            quantity = int(self.flow_rng.integers(1, 6)) * c.lot
            if getattr(c.participants, kind):
                events.append((kind, direction, quantity))
        return MarketPulse(round(self.reference), self.fundamental, spread, withdraw, tuple(events), regime)
