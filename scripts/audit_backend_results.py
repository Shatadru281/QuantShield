"""Record the disclosed correctness rerun against the prior frozen baseline."""
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from quantshield.provenance import source_sha256

root = Path(__file__).resolve().parents[1]
reports = root / 'results/reports'
baseline = json.loads((reports / 'backend-baseline.json').read_text())
current = json.loads((root / 'results/benchmarks/benchmark.json').read_text())
if current['manifest']['source_sha256'] != source_sha256():
    raise ValueError('Benchmark was not generated with this backend')
hashes = {f"{r['variant']}|{r['regime']}|{r['seed']}": r['logical_sha256'] for r in current['records']}
if hashes.keys() != baseline['hashes'].keys() or any(r['invariant_violations'] for r in current['records']):
    raise ValueError('Incomplete or failing benchmark')
changed = [key for key, value in hashes.items() if baseline['hashes'][key] != value]
raw = (reports / 'backend-regressions-before.txt').read_text(encoding='utf-8-sig')
failures = re.search(r'(\d+) failed in', raw)
if failures is None:
    raise ValueError('Missing authentic failing-regression evidence')
tests = {}
for platform, name in [('Windows', 'tests.xml'), ('Linux Docker', 'container-tests.xml')]:
    xml = ET.parse(reports / name).getroot()
    identities = [p.attrib['value'] for p in xml.iter('property') if p.attrib.get('name') == 'source_sha256']
    if identities != [source_sha256()]:
        raise ValueError(f'Stale {platform} tests')
    tests[platform] = {k: sum(int(s.attrib.get(k, 0)) for s in xml.iter('testsuite'))
                       for k in ('tests', 'failures', 'errors', 'skipped')}
    if any(tests[platform][k] for k in ('failures', 'errors', 'skipped')):
        raise ValueError(f'Incomplete {platform} tests')
result = {'verified_local_date': '2026-12-05', 'source_sha256': source_sha256(),
          'baseline_commit': baseline['commit'], 'initial_regression_failures': int(failures[1]),
          'tests': tests, 'generated_property_examples_per_platform': 360,
          'benchmark_runs': len(hashes), 'changed_logical_paths': len(changed),
          'unchanged_logical_paths': len(hashes) - len(changed), 'changed_cases': changed,
          'before_summary': baseline['summary'], 'after_summary': current['summary'],
          'parameter_tuning': False,
          'change_policy': 'Correctness rerun: per-action risk, conservative collateral, validated reports, stale/gap handling and enforced final spread bounds intentionally change behavior.',
          'covered_boundaries': ['atomic execution reports', 'conflicting/duplicate replay', 'bounded sequencing and timeout',
                                 'uncertain transport delivery', 'collateral and fragmented fees', 'loss and pending exposure rechecks',
                                 'snapshot/trade validation', 'rounded passive spread bounds', 'effective race configuration',
                                 'runtime invariants under python -O'],
          'external_gates': ['official tournament API absent', 'candidate metadata and repository URL absent', 'calendar deadline unconfirmed']}
(reports / 'backend-audit.json').write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
print(json.dumps({k: result[k] for k in ('tests', 'benchmark_runs', 'changed_logical_paths', 'unchanged_logical_paths')}, indent=2))
