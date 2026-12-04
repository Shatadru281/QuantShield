"""One command: create isolated environment, install locked deps, build, run.

Usage: python scripts/run.py [sample|test|benchmark|stress|dashboard|profile|install]
Requires Python 3.11. First install requires access to the public package index;
subsequent simulations need no network. No shell command composition is used.
"""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter
import venv


def main():
    started = perf_counter()
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    if sys.version_info[:2] != (3, 11):
        raise SystemExit('Use Python 3.11 for the pinned environment.')
    task = sys.argv[1] if len(sys.argv) > 1 else 'sample'
    choices = {'sample', 'test', 'benchmark', 'stress', 'dashboard', 'profile', 'install'}
    if task not in choices:
        raise SystemExit(f'Choose one of {sorted(choices)}')
    env_dir = root / '.venv'
    python = env_dir / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not python.exists():
        venv.EnvBuilder(with_pip=True).create(env_dir)
    lock = root / ('requirements-core.lock' if task in {'sample', 'stress'} else 'requirements.lock')
    digest = hashlib.sha256(lock.read_bytes()).hexdigest()
    stamp = env_dir / (lock.stem + '.sha256')
    if not stamp.exists() or stamp.read_text() != digest:
        subprocess.run([str(python), '-m', 'pip', 'install', '--require-hashes', '-r', str(lock)], check=True)
        subprocess.run([str(python), '-m', 'pip', 'check'], check=True)
        stamp.write_text(digest)
    subprocess.run([str(python), '-m', 'pip', 'install', '--no-deps', '--no-build-isolation', '-e', '.', '--quiet'], check=True)
    commands = {
        'sample': ['quantshield', 'sample'],
        'test': ['pytest', '-q', '--junitxml=results/reports/tests.xml'],
        'benchmark': ['quantshield', 'benchmark', '--config', 'configs/benchmark.yaml', '--workers', '4'],
        'stress': ['quantshield', 'stress', '--config', 'configs/stress.yaml'],
        'dashboard': ['streamlit', 'run', 'dashboard/app.py'],
        'profile': ['quantshield', 'profile'],
    }
    if task != 'install':
        subprocess.run([str(python), str(root / 'scripts/entry.py'), *commands[task]], check=True)
    print(f'Build/install/{task} completed in {perf_counter()-started:.3f}s', flush=True)


if __name__ == '__main__':
    main()
