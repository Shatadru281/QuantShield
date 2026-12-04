from dataclasses import replace
from quantshield.core.config import Config, ParticipantConfig
from quantshield.simulation.scenarios import Scenario
from quantshield.simulation.runner import run_simulation


def test_participant_switches_are_respected():
    c = replace(Config(), participants=replace(ParticipantConfig(), informed=False, burst=False), steps=20)
    s = Scenario(c)
    for i in range(20):
        assert all(kind not in {'informed', 'burst'} for kind, _, _ in s.advance(i).events)


def test_no_initial_liquidity_fails_safe_without_fills():
    c = replace(Config(), steps=10, participants=replace(ParticipantConfig(), liquidity_provider=False,
                                                        fixed_competitor=False, inventory_competitor=False))
    r = run_simulation(c)
    assert r.fills == [] and r.metrics['invariant_violations'] == 0
