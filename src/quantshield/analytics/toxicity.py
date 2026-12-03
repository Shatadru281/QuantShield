from dataclasses import dataclass
from math import tanh
from quantshield.analytics.features import Features


@dataclass(frozen=True, slots=True)
class Toxicity:
    bid: float
    ask: float


class StatisticalToxicity:
    """Heuristic severity scores, not calibrated probabilities."""
    def score(self, f: Features) -> Toxicity:
        if not f.valid:
            return Toxicity(1.0, 1.0)
        trade_direction = (f.aggressive_buy - f.aggressive_sell) / max(1, f.aggressive_buy + f.aggressive_sell)
        directional = 0.25 * tanh(f.ofi * 3) + 0.25 * trade_direction + 0.2 * tanh(f.momentum / max(1, f.sigma))
        common = 0.08 + 0.22 * f.withdrawal + 0.12 * tanh(f.sigma / 10) + 0.12 * tanh(max(0, f.intensity - 30) / 30)
        return Toxicity(min(1, max(0, common - directional + 0.18 * tanh(max(0, -f.bid_markout) / 5))),
                        min(1, max(0, common + directional + 0.18 * tanh(max(0, -f.ask_markout) / 5))))
