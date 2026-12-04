"""Consolidate existing measured artifacts; never substitutes for running checks."""
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
reports = root / 'results/reports'

def test_counts(name):
    suites = ET.parse(reports / name).getroot().iter('testsuite')
    values = {key: 0 for key in ('tests', 'failures', 'errors', 'skipped')}
    for suite in suites:
        for key in values:
            values[key] += int(suite.attrib.get(key, 0))
    values['passed'] = values['tests'] - values['failures'] - values['errors'] - values['skipped']
    return values

def timing(name):
    raw = (reports / name).read_text(encoding='utf-8-sig')
    match = re.search(r'Build/install/sample completed in ([\d.]+)s', raw)
    if match is None:
        raise ValueError(f'Missing successful timing in {name}')
    return float(match[1])

benchmark = json.loads((root / 'results/benchmarks/benchmark.json').read_text())
result = {
    'verified_local_date': '2026-12-04', 'timezone': 'Asia/Kolkata',
    'windows_tests': test_counts('tests.xml'), 'linux_container_tests': test_counts('container-tests.xml'),
    'clean_environment_build_and_sample_s': timing('one-command-final-clean.log'),
    'clean_environment_note': 'Fresh virtual environment; package downloads cached from prior bootstrap.',
    'warm_build_and_sample_s': timing('one-command-warm.log'),
    'initial_uncached_bootstrap_observation_s': timing('one-command-cold.log'),
    'initial_bootstrap_note': 'Earlier implementation and concurrent container activity; not a final-code cold-cache guarantee.',
    'docker': json.loads((reports / 'docker-timing.json').read_text(encoding='utf-8-sig')),
    'performance': json.loads((reports / 'performance.json').read_text()),
    'benchmark_runs': len(benchmark['records']), 'benchmark_summary': benchmark['summary'],
    'optimization_parity': json.loads((reports / 'optimization-parity.json').read_text()),
    'stress': json.loads((root / 'results/stress/metrics.json').read_text()),
    'dashboard': {'AppTest': 'passed', 'desktop_browser_render': 'visually inspected at 1280x720', 'live_url': 'http://127.0.0.1:8501'},
    'submission_gates': {'candidate_metadata': 'UNSET', 'repository_url': 'UNSET',
                         'official_tournament_API': 'not supplied', 'calendar_deadline': 'unverified; PDF specifies Sunday 17:00 IST'},
    'optional_features': {'ML': 'excluded; no experiment or benefit claim', 'RL': 'excluded; no experiment or benefit claim'},
}
assert all(result[k]['failures'] == result[k]['errors'] == 0 for k in ('windows_tests', 'linux_container_tests'))
assert result['optimization_parity']['mismatches'] == 0
assert result['clean_environment_build_and_sample_s'] < 180
(reports / 'verification.json').write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
print(json.dumps({k: result[k] for k in ('windows_tests', 'linux_container_tests', 'clean_environment_build_and_sample_s', 'warm_build_and_sample_s', 'benchmark_runs')}, indent=2))
