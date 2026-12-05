from dataclasses import asdict, dataclass, field, replace
from math import isfinite
from pathlib import Path
import yaml

REGIMES = ("normal", "bull", "bear", "sideways", "high_volatility", "low_liquidity",
           "toxic", "flash_crash", "spread_expansion", "transitions", "extreme_arrivals", "latency_race")


@dataclass(frozen=True)
class RiskConfig:
    max_inventory: int = 40
    max_order: int = 8
    max_orders: int = 8
    max_exposure: int = 100_000_000
    max_drawdown: int = 5_000_000
    max_loss: int = 5_000_000
    min_capital: int = 100_000
    stale_ms: int = 1500
    report_buffer_limit: int = 512
    report_timeout_ms: int = 5000


@dataclass(frozen=True)
class StrategyConfig:
    quantity: int = 4
    half_spread: float = 3.0
    gamma: float = 0.03
    k: float = 0.45
    min_spread: float = 2.0
    max_spread: float = 60.0
    horizon_s: float = 10.0
    refresh_ms: int = 300
    price_threshold: int = 1
    window: int = 64
    markout_ms: int = 1000
    suspend_score: float = 0.88
    inventory_management: bool = True
    volatility_adaptation: bool = True
    toxicity: bool = True
    dynamic_size: bool = True


@dataclass(frozen=True)
class ToxicityConfig:
    ofi_weight: float = 0.25
    trade_weight: float = 0.25
    momentum_weight: float = 0.20
    baseline: float = 0.08
    withdrawal_weight: float = 0.22
    volatility_weight: float = 0.12
    intensity_weight: float = 0.12
    markout_weight: float = 0.18
    ofi_scale: float = 3.0
    volatility_scale: float = 10.0
    intensity_threshold: float = 30.0
    intensity_scale: float = 30.0
    markout_scale: float = 5.0


@dataclass(frozen=True)
class ParticipantConfig:
    noise: bool = True
    informed: bool = True
    momentum: bool = True
    reversion: bool = True
    aggressive: bool = True
    burst: bool = True
    liquidity_provider: bool = True
    fixed_competitor: bool = True
    inventory_competitor: bool = True
    informed_multiplier: int = 3
    aggressive_multiplier: int = 3
    burst_count: int = 4


@dataclass(frozen=True)
class Config:
    seed: int = 1
    steps: int = 1200
    step_ms: int = 100
    regime: str = "normal"
    strategy: str = "adaptive"
    initial_price: int = 10_000
    tick_value: int = 100
    lot: int = 1
    capital: int = 1_000_000_000
    maker_fee_ppm: int = 20
    taker_fee_ppm: int = 80
    execution_latency_ms: int = 15
    cancel_latency_ms: int = 25
    report_latency_ms: int = 5
    report_jitter_ms: int = 0
    duplicate_reports: bool = False
    initial_depth: int = 40
    levels: int = 4
    arrival_rate: float = 1.8
    fundamental_sigma: float = 0.6
    drift: float = 0.0
    risk: RiskConfig = field(default_factory=RiskConfig)
    quoting: StrategyConfig = field(default_factory=StrategyConfig)
    toxicity_model: ToxicityConfig = field(default_factory=ToxicityConfig)
    participants: ParticipantConfig = field(default_factory=ParticipantConfig)

    def resolved(self) -> "Config":
        """A named race scenario always exercises delayed, reordered executions.

        Explicitly larger configured delays are retained. Effective settings are
        serialized with every result, rather than hidden inside benchmark code.
        """
        self.validate()
        if self.regime != 'latency_race':
            return self
        return replace(self, execution_latency_ms=max(170, self.execution_latency_ms),
                       cancel_latency_ms=max(250, self.cancel_latency_ms),
                       report_jitter_ms=max(80, self.report_jitter_ms), duplicate_reports=True)

    def validate(self) -> "Config":
        if type(self.seed) is not int or self.seed < 0:
            raise ValueError("seed must be a nonnegative integer")
        if type(self.duplicate_reports) is not bool:
            raise ValueError("duplicate_reports must be boolean")
        for key in ('arrival_rate', 'fundamental_sigma', 'drift'):
            if type(getattr(self, key)) not in (int, float):
                raise ValueError(f"invalid numeric {key}")
        for key, cls in (('risk', RiskConfig), ('quoting', StrategyConfig),
                         ('toxicity_model', ToxicityConfig), ('participants', ParticipantConfig)):
            if not isinstance(getattr(self, key), cls):
                raise ValueError(f"invalid configuration section {key}")
        for key, value in asdict(self).items():
            if isinstance(value, (int, float)) and not isfinite(value):
                raise ValueError(f"nonfinite {key}")
        for key in ("steps", "step_ms", "initial_price", "tick_value", "lot", "capital", "initial_depth", "levels"):
            value = getattr(self, key)
            if type(value) is not int or value <= 0:
                raise ValueError(f"invalid {key}")
        for key in ("execution_latency_ms", "cancel_latency_ms", "report_latency_ms", "report_jitter_ms"):
            if type(getattr(self, key)) is not int or getattr(self, key) < 0:
                raise ValueError(f"invalid {key}")
        for key, value in asdict(self.risk).items():
            if type(value) is not int or value < (0 if key == "min_capital" else 1):
                raise ValueError(f"invalid risk {key}")
        for key, value in asdict(self.quoting).items():
            if key in ('inventory_management', 'volatility_adaptation', 'toxicity', 'dynamic_size'):
                if type(value) is not bool:
                    raise ValueError(f"strategy {key} must be boolean")
            elif type(value) not in (int, float) or not isfinite(value) or value <= 0:
                raise ValueError(f"invalid strategy {key}")
        for key, value in asdict(self.toxicity_model).items():
            if type(value) not in (int, float) or not isfinite(value) or value < 0 or (key.endswith('scale') and value == 0):
                raise ValueError(f"invalid toxicity {key}")
        for key, value in asdict(self.participants).items():
            if key.endswith('multiplier') or key == 'burst_count':
                if type(value) is not int or value <= 0:
                    raise ValueError(f"invalid participant {key}")
            elif type(value) is not bool:
                raise ValueError(f"participant {key} must be boolean")
        if self.quoting.quantity % self.lot or self.initial_depth % self.lot:
            raise ValueError("configured sizes must be integer lots")
        for key in ("quantity", "refresh_ms", "price_threshold", "window", "markout_ms"):
            if type(getattr(self.quoting, key)) is not int:
                raise ValueError(f"strategy {key} must be integer")
        from math import ceil, floor
        if (ceil(self.quoting.min_spread) > floor(self.quoting.max_spread) or
                self.quoting.suspend_score > 1 or self.initial_price > 10**9):
            raise ValueError("invalid spread/score bounds")
        if self.arrival_rate < 0 or self.fundamental_sigma < 0:
            raise ValueError("negative market parameters")
        if any(type(x) is not int or abs(x) > 100_000 for x in (self.maker_fee_ppm, self.taker_fee_ppm)):
            raise ValueError("fee must be integer ppm within +/- 10%")
        if self.strategy not in {"fixed", "as", "adaptive"}:
            raise ValueError("unknown strategy")
        if self.regime not in REGIMES:
            raise ValueError("unknown regime")
        return self


def load_config(path: str | Path) -> Config:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError("configuration must be a mapping")
    data["risk"] = RiskConfig(**data.get("risk", {}))
    data["quoting"] = StrategyConfig(**data.get("quoting", {}))
    data["toxicity_model"] = ToxicityConfig(**data.get("toxicity_model", {}))
    data["participants"] = ParticipantConfig(**data.get("participants", {}))
    return Config(**data).validate()
