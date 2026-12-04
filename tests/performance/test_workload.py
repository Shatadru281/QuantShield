from dataclasses import replace
from time import perf_counter
from quantshield.core.config import Config
from quantshield.simulation.runner import run_simulation
from quantshield.benchmarks.profile import matching_throughput


def test_default_workload_has_bounded_runtime():
    start = perf_counter()
    r = run_simulation(Config())
    assert perf_counter() - start < 180
    assert r.metrics['events'] > 1000 and r.metrics['invariant_violations'] == 0


def test_large_matching_workload():
    result = matching_throughput(20_000)
    assert result['order_operations'] == 40_000 and result['fills_per_second'] > 0
