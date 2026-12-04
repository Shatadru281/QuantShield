import argparse
from dataclasses import replace
import json
from pathlib import Path
from quantshield.core.config import load_config
from quantshield.simulation.runner import run_simulation
from quantshield.benchmarks.evaluate import benchmark, save_result


def main() -> None:
    parser = argparse.ArgumentParser(description='QuantShield simulation only')
    parser.add_argument('command', choices=['run', 'sample', 'benchmark', 'stress', 'profile'], nargs='?', default='sample')
    parser.add_argument('--config', default='configs/default.yaml')
    parser.add_argument('--output', default=None)
    parser.add_argument('--steps', type=int)
    parser.add_argument('--seed', type=int)
    parser.add_argument('--workers', type=int, default=1)
    args = parser.parse_args()
    c = load_config(args.config)
    if args.steps is not None:
        c = replace(c, steps=args.steps)
    if args.seed is not None:
        c = replace(c, seed=args.seed)
    if args.command == 'benchmark':
        result = benchmark(c, Path(args.output or 'results/benchmarks'), workers=args.workers)
        print(json.dumps({'summary': result['summary'], 'elapsed_s': result['elapsed_s']}, indent=2))
    elif args.command == 'profile':
        from quantshield.benchmarks.profile import profile_system
        print(json.dumps(profile_system(c, Path(args.output or 'results/reports')), indent=2))
    elif args.command == 'sample':
        summaries = []
        for name in ('fixed', 'as', 'adaptive'):
            result = run_simulation(replace(c, strategy=name))
            save_result(result, Path(args.output or 'results/sample') / name)
            summaries.append(result.metrics)
        print(json.dumps(summaries, indent=2))
    else:
        result = run_simulation(c)
        save_result(result, Path(args.output or ('results/stress' if args.command == 'stress' else 'results/replay')))
        print(json.dumps(result.metrics, indent=2))


if __name__ == '__main__':
    main()
