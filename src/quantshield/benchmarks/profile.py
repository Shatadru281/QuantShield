import cProfile
from dataclasses import replace
import io
import json
from pathlib import Path
import platform
import pstats
from time import perf_counter
import tracemalloc
import psutil
from quantshield.core.config import Config
from quantshield.core.models import Order, Side
from quantshield.exchange.book import OrderBook
from quantshield.simulation.runner import run_simulation
from quantshield.provenance import source_sha256


def matching_throughput(pairs: int) -> dict:
    book = OrderBook()
    start = perf_counter()
    for i in range(pairs):
        book.submit(Order(f's{i}', 'maker', Side.SELL, 100, 1))
        book.submit(Order(f'b{i}', 'taker', Side.BUY, 100, 1, True))
    elapsed = perf_counter() - start
    book.assert_invariants()
    return {'pairs': pairs, 'order_operations': pairs * 2, 'elapsed_s': elapsed,
            'orders_per_second': pairs * 2 / elapsed, 'fills_per_second': pairs / elapsed,
            'scope': 'OrderBook insert/match only; excludes gateway, network and accounting'}


def profile_system(c: Config, destination: Path) -> dict:
    destination.mkdir(parents=True, exist_ok=True)
    runs = []
    for multiplier in (1, 10):
        run_config = replace(c, steps=c.steps * multiplier)
        profiler = cProfile.Profile()
        profiler.enable()
        result = run_simulation(run_config)
        profiler.disable()
        text = io.StringIO()
        pstats.Stats(profiler, stream=text).strip_dirs().sort_stats('cumulative').print_stats(35)
        (destination / f'profile_{multiplier}x.txt').write_text(text.getvalue(), encoding='utf-8')
        # Wall-clock measurement is separate from the profiled run.
        measured = run_simulation(run_config)
        runs.append({'multiplier': multiplier, 'steps': run_config.steps,
                     'profiled_elapsed_s': result.metrics['elapsed_s'],
                     **{key: measured.metrics[key] for key in ('elapsed_s', 'events', 'simulation_events_per_second',
                                                              'decision_mean_us', 'decision_p50_us', 'decision_p95_us', 'decision_p99_us')}})
    tracemalloc.start()
    run_simulation(c)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    result = {'source_sha256': source_sha256(), 'python': platform.python_version(), 'platform': platform.platform(),
              'logical_cpus': psutil.cpu_count(), 'system_ram_bytes': psutil.virtual_memory().total,
              'simulation': runs, 'matching': [matching_throughput(10_000), matching_throughput(100_000)],
              'python_traced_peak_bytes_1x': peak,
              'process_rss_after_profiling_bytes': psutil.Process().memory_info().rss,
              'memory_note': 'Tracemalloc peak is Python allocations in a separate 1x run; RSS includes interpreter/native libraries and retained allocator pages.'}
    (destination / 'performance.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return result
