"""Offline measurements; no annualized Sharpe from a short synthetic session."""
import numpy as np


def summarize(result) -> dict:
    rows, fills, m = result.rows, result.fills, dict(result.metrics)
    c = result.config
    equity = np.array([c['capital']] + [r['equity'] for r in rows], dtype=float)
    changes = np.diff(equity) / c['capital']
    sd = float(changes.std(ddof=1)) if len(changes) > 1 else 0
    latency = np.array([r['decision_us'] for r in rows if not r.get('terminal')])
    active = [r for r in rows if not r.get('terminal')]
    marks = m.pop('markouts', [])
    volume = sum(f['quantity'] for f in fills)
    mark_volume = sum(x['quantity'] for x in marks)
    inventory = np.array([abs(r['inventory']) for r in active])
    competitive = []
    for row in active:
        for side, book in [('bid', 'bids'), ('ask', 'asks')]:
            if row[side] is not None and row[book]:
                competitive.append(abs(row[side] - row[book][0][0]))
    m.update({
        'strategy': c['strategy'], 'regime': c['regime'], 'seed': c['seed'], 'steps': c['steps'],
        'session_sharpe': float(changes.mean() / sd * np.sqrt(len(changes))) if sd else None,
        'return_on_capital': m['net_pnl'] / c['capital'],
        'pnl_to_drawdown': m['net_pnl'] / m['max_drawdown'] if m['max_drawdown'] else None,
        'filled_quantity': volume, 'fill_count': len(fills),
        'fill_rate': volume / max(1, m['submitted_quantity']),
        'mean_markout_ticks': sum(x['markout_ticks'] * x['quantity'] for x in marks) / mark_volume if mark_volume else None,
        'adverse_selection_loss': sum(max(0, -x['markout_ticks']) * x['quantity'] * c['tick_value'] for x in marks),
        'markout_coverage': len(marks) / len(fills) if fills else 0,
        'mean_abs_inventory': float(inventory.mean()), 'max_abs_inventory': int(inventory.max()),
        'mean_exposure': float(np.mean([abs(r['inventory']) * r['valuation_mid'] * c['tick_value'] for r in active])),
        'quote_distance_ticks': float(np.mean(competitive)) if competitive else None,
        'liquidity_time_fraction': sum(r['bid'] is not None or r['ask'] is not None for r in active) / len(active),
        'two_sided_time_fraction': sum(r['bid'] is not None and r['ask'] is not None for r in active) / len(active),
        'cancel_rate_per_second': m['cancel_requests'] / (c['steps'] * c['step_ms'] / 1000),
        'risk_rejection_count': sum(m['risk_rejections'].values()),
        'decision_mean_us': float(latency.mean()), 'decision_p50_us': float(np.percentile(latency, 50)),
        'decision_p95_us': float(np.percentile(latency, 95)), 'decision_p99_us': float(np.percentile(latency, 99)),
        'simulation_events_per_second': m['events'] / m['elapsed_s'],
        'terminal_liquidation_cost_estimate': abs(m['terminal_inventory']) * (3 * c['tick_value'] + round(m['terminal_mid'] * c['tick_value'] * max(0, c['taker_fee_ppm']) / 1_000_000)),
    })
    return m
