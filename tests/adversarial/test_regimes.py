from dataclasses import replace
import pytest
from quantshield.core.config import Config
from quantshield.simulation.scenarios import REGIMES
from quantshield.simulation.runner import run_simulation


@pytest.mark.parametrize("regime", REGIMES)
def test_regime_invariants(regime):
    c = replace(Config(), steps=100, regime=regime, seed=17)
    if regime == "latency_race":
        c = replace(c, execution_latency_ms=170, cancel_latency_ms=250, report_jitter_ms=80, duplicate_reports=True)
    result = run_simulation(c)
    assert result.metrics['invariant_violations'] == 0
    assert all(abs(r['inventory']) <= c.risk.max_inventory for r in result.rows)


@pytest.mark.parametrize("strategy", ["fixed", "as", "adaptive"])
def test_all_strategies_reproducible(strategy):
    c = replace(Config(), steps=70, strategy=strategy)
    assert run_simulation(c).metrics['logical_sha256'] == run_simulation(c).metrics['logical_sha256']
