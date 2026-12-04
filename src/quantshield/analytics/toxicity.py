from dataclasses import dataclass
from math import tanh
from quantshield.analytics.features import Features
from quantshield.core.config import ToxicityConfig


@dataclass(frozen=True, slots=True)
class Toxicity:
    bid: float
    ask: float


class StatisticalToxicity:
    """Heuristic severity scores, not calibrated probabilities."""
    def __init__(self, config: ToxicityConfig | None = None):
        self.config = config or ToxicityConfig()

    def score(self, f: Features) -> Toxicity:
        if not f.valid:
            return Toxicity(1.0, 1.0)
        trade_direction = (f.aggressive_buy - f.aggressive_sell) / max(1, f.aggressive_buy + f.aggressive_sell)
        c = self.config
        directional = c.ofi_weight * tanh(f.ofi * c.ofi_scale) + c.trade_weight * trade_direction + c.momentum_weight * tanh(f.momentum / max(1, f.sigma))
        common = c.baseline + c.withdrawal_weight * f.withdrawal + c.volatility_weight * tanh(f.sigma / c.volatility_scale) + c.intensity_weight * tanh(max(0, f.intensity - c.intensity_threshold) / c.intensity_scale)
        return Toxicity(min(1, max(0, common - directional + c.markout_weight * tanh(max(0, -f.bid_markout) / c.markout_scale))),
                        min(1, max(0, common + directional + c.markout_weight * tanh(max(0, -f.ask_markout) / c.markout_scale))))
