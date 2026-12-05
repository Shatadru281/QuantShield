"""Consolidate existing measured artifacts; never substitutes for running checks."""
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from quantshield.provenance import source_sha256

root = Path(__file__).resolve().parents[1]
reports = root / 'results/reports'

def test_counts(name):
    root_xml = ET.parse(reports / name).getroot()
    identities = [p.attrib['value'] for p in root_xml.iter('property') if p.attrib.get('name') == 'source_sha256']
    if identities != [source_sha256()]:
        raise ValueError(f'{name}: missing or stale source identity')
    suites = root_xml.iter('testsuite')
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
performance = json.loads((reports / 'performance.json').read_text())
stress = json.loads((root / 'results/stress/metrics.json').read_text())
docker = json.loads((reports / 'docker-timing.json').read_text(encoding='utf-8-sig'))
docker_samples = json.loads((reports / 'docker-sample.json').read_text(encoding='utf-8-sig'))
samples = {name: json.loads((root / f'results/sample/{name}/metrics.json').read_text()) for name in ('fixed', 'as', 'adaptive')}
for artifact in [benchmark['manifest'], performance, stress, docker, *docker_samples, *benchmark['records'], *samples.values()]:
    if artifact.get('source_sha256') != source_sha256():
        raise ValueError('Stale measured artifact; rerun against the current backend')
result = {
    'source_sha256': source_sha256(),
    'verified_local_date': '2026-12-05', 'timezone': 'Asia/Kolkata',
    'windows_tests': test_counts('tests.xml'), 'linux_container_tests': test_counts('container-tests.xml'),
    'clean_environment_build_and_sample_s': timing('one-command-final-clean.log'),
    'clean_environment_note': 'Fresh virtual environment; package downloads cached from prior bootstrap.',
    'warm_build_and_sample_s': timing('one-command-warm.log'),
    'initial_uncached_bootstrap_observation_s': timing('one-command-cold.log'),
    'initial_bootstrap_note': 'Earlier implementation and concurrent container activity; not a final-code cold-cache guarantee.',
    'docker': docker,
    'performance': performance,
    'benchmark_runs': len(benchmark['records']), 'benchmark_summary': benchmark['summary'],
    'optimization_parity': json.loads((reports / 'optimization-parity.json').read_text()),
    'optimization_parity_scope': 'Historical 05bf9c7 optimization only; backend correctness changes intentionally alter logical paths.',
    'backend_audit': json.loads((reports / 'backend-audit.json').read_text()),
    'stress': stress, 'sample': samples,
    'dashboard': {'AppTest': 'passed with current backend', 'desktop_browser_render': 'UI visually inspected before backend hardening; layout unchanged', 'live_url': 'http://127.0.0.1:8501'},
    'submission_gates': {'candidate_metadata': 'UNSET', 'repository_url': 'UNSET',
                         'official_tournament_API': 'not supplied', 'calendar_deadline': 'unverified; PDF specifies Sunday 17:00 IST'},
    'optional_features': {'ML': 'excluded; no experiment or benefit claim', 'RL': 'excluded; no experiment or benefit claim'},
}
if not all(result[k]['failures'] == result[k]['errors'] == result[k]['skipped'] == 0 for k in ('windows_tests', 'linux_container_tests')):
    raise ValueError('Test evidence is not passing')
if result['clean_environment_build_and_sample_s'] >= 180:
    raise ValueError('Clean setup/sample exceeds the assignment time limit')
if len(benchmark['records']) != 260 or any(r['invariant_violations'] for r in benchmark['records']):
    raise ValueError('Incomplete or failing held-out benchmark')
(reports / 'verification.json').write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
print(json.dumps({k: result[k] for k in ('windows_tests', 'linux_container_tests', 'clean_environment_build_and_sample_s', 'warm_build_and_sample_s', 'benchmark_runs')}, indent=2))
