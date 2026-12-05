from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path
import csv
import json
import platform
from time import perf_counter
import numpy as np
from scipy.stats import t
from quantshield.core.config import Config
from quantshield.simulation.runner import run_simulation
from quantshield.simulation.scenarios import REGIMES
from quantshield.provenance import source_sha256


def write_csv(path: Path, records: list[dict]) -> None:
    if not records:
        return
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for row in records for k in row)))
        writer.writeheader()
        writer.writerows({k: json.dumps(v) if isinstance(v, (dict, list, tuple)) else v for k, v in r.items()} for r in records)


def save_result(result, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / 'run.json').write_text(json.dumps(asdict(result), indent=2, allow_nan=False), encoding='utf-8')
    write_csv(directory / 'timeseries.csv', result.rows)
    write_csv(directory / 'fills.csv', result.fills)
    write_csv(directory / 'orders.csv', result.orders)
    (directory / 'metrics.json').write_text(json.dumps(result.metrics, indent=2, allow_nan=False), encoding='utf-8')


def paired_comparison(records: list[dict], baseline='fixed', candidate='adaptive') -> list[dict]:
    result = []
    regimes = sorted({r['regime'] for r in records})
    for regime in regimes + ['all_regimes_seed_average']:
        selected = records if regime == 'all_regimes_seed_average' else [r for r in records if r['regime'] == regime]
        pairs = {}
        for row in selected:
            pairs.setdefault((row['seed'], row['regime']), {})[row['strategy']] = row['net_pnl']
        seed_diffs = {}
        for (seed, _), pair in pairs.items():
            if candidate in pair and baseline in pair:
                seed_diffs.setdefault(seed, []).append(pair[candidate] - pair[baseline])
        differences = np.array([np.mean(x) for x in seed_diffs.values()])
        if not len(differences):
            continue
        mean = float(differences.mean())
        half = float(t.ppf(.975, len(differences) - 1) * differences.std(ddof=1) / np.sqrt(len(differences))) if len(differences) > 1 else None
        result.append({'regime': regime, 'candidate': candidate, 'baseline': baseline, 'n_seeds': len(differences),
                       'mean_paired_pnl_difference': mean, 'ci95_low': mean - half if half is not None else None,
                       'ci95_high': mean + half if half is not None else None, 'underperforming_seeds': int((differences < 0).sum())})
    return result


def _evaluate(job):
    config, variant = job
    metrics = run_simulation(config).metrics
    metrics['variant'] = variant
    return metrics


def benchmark(config: Config, destination: Path, seeds=(1001, 1002, 1003, 1004, 1005), workers=1, ablations=True) -> dict:
    destination.mkdir(parents=True, exist_ok=True)
    started = perf_counter()
    jobs = []
    for regime in REGIMES:
        for seed in seeds:
            for strategy in ('fixed', 'as', 'adaptive'):
                c = replace(config, regime=regime, seed=seed, strategy=strategy)
                jobs.append((c.resolved(), strategy))
    if ablations:
        for feature in ('inventory_management', 'volatility_adaptation', 'toxicity', 'dynamic_size'):
            for regime in ('normal', 'bull', 'toxic', 'flash_crash'):
                for seed in seeds:
                    c = replace(config, regime=regime, seed=seed, strategy='adaptive',
                                quoting=replace(config.quoting, **{feature: False}))
                    jobs.append((c, 'without_' + feature))
    manifest = {'source_sha256': source_sha256(), 'config': asdict(config), 'seeds': seeds, 'regimes': REGIMES, 'jobs': len(jobs),
                'effective_regime_configs': {regime: asdict(replace(config, regime=regime).resolved()) for regime in REGIMES},
                'python': platform.python_version(), 'platform': platform.platform(),
                'workers': workers, 'started_utc': datetime.now(timezone.utc).isoformat(),
                'parameter_policy': 'Parameters fixed before held-out run; no performance tuning on these seeds.'}
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            records = list(pool.map(_evaluate, jobs, chunksize=2))
    else:
        records = [_evaluate(job) for job in jobs]
    baseline_records = [r for r in records if not r['variant'].startswith('without_')]
    comparisons = paired_comparison(baseline_records)
    summary = []
    for variant in sorted({r['variant'] for r in records}):
        group = [r for r in records if r['variant'] == variant]
        summary.append({'variant': variant, 'runs': len(group),
                        **{key: float(np.mean([r[key] for r in group])) for key in
                           ('net_pnl', 'gross_pnl', 'max_drawdown', 'adverse_selection_loss', 'fill_rate',
                            'mean_abs_inventory', 'liquidity_time_fraction', 'decision_p95_us', 'elapsed_s')}})
    result = {'manifest': manifest, 'elapsed_s': perf_counter() - started, 'summary': summary,
              'paired': comparisons, 'records': records}
    (destination / 'benchmark.json').write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    write_csv(destination / 'runs.csv', records)
    write_csv(destination / 'summary.csv', summary)
    write_csv(destination / 'paired.csv', comparisons)
    # Compare ablations only to V3 on the SAME regimes/seeds.
    ablation_rows = []
    full = {(r['seed'], r['regime']): r for r in baseline_records if r['strategy'] == 'adaptive'}
    for row in records:
        if row['variant'].startswith('without_'):
            base = full[(row['seed'], row['regime'])]
            ablation_rows.append({'variant': row['variant'], 'seed': row['seed'], 'regime': row['regime'],
                                  'pnl_difference_vs_full': row['net_pnl'] - base['net_pnl'],
                                  'drawdown_difference_vs_full': row['max_drawdown'] - base['max_drawdown']})
    write_csv(destination / 'ablations.csv', ablation_rows)
    make_figures(result, destination.parent / 'figures')
    return result


def make_figures(result: dict, destination: Path) -> None:
    import plotly.graph_objects as go
    destination.mkdir(parents=True, exist_ok=True)
    rows = [r for r in result['summary'] if not r['variant'].startswith('without_')]
    fig = go.Figure(go.Bar(x=[r['variant'] for r in rows], y=[r['net_pnl'] / 10000 for r in rows], marker_color=['#58a6ff', '#b39dff', '#40d9ad']))
    fig.update_layout(template='plotly_dark', title='Held-out mean net PnL (synthetic sessions)', yaxis_title='Currency units', xaxis_title='Strategy')
    fig.write_html(destination / 'strategy_comparison.html', include_plotlyjs=True)
    pairs = [r for r in result['paired'] if r['regime'] != 'all_regimes_seed_average']
    fig2 = go.Figure(go.Bar(x=[r['regime'] for r in pairs], y=[r['mean_paired_pnl_difference'] / 10000 for r in pairs],
                          error_y=dict(type='data', array=[(r['ci95_high'] - r['mean_paired_pnl_difference']) / 10000 for r in pairs])))
    fig2.update_layout(template='plotly_dark', title='V3 minus V1: paired mean and 95% t intervals', yaxis_title='Currency units')
    fig2.write_html(destination / 'paired_comparison.html', include_plotlyjs=True)
