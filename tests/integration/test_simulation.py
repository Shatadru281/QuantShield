from dataclasses import replace
from quantshield.core.config import Config
from quantshield.simulation.runner import run_simulation


def test_deterministic_end_to_end_baseline():
    config = replace(Config(), steps=100, strategy="fixed")
    a, b = run_simulation(config), run_simulation(config)
    assert a.metrics["logical_sha256"] == b.metrics["logical_sha256"]
    assert a.metrics["invariant_violations"] == 0
    assert a.metrics["matched_quantity"] > 0
    assert a.fills
