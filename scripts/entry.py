"""Run installed packages before accidental host-root modules on Windows."""
from pathlib import Path
import runpy
import sys
import sysconfig

# Some host installations contain user scripts beside python.exe. Prefer the
# environment's locked packages. Standard library Lib/ and DLLs stay intact.
purelib = sysconfig.get_path('purelib')
sys.path.insert(0, purelib)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
module = sys.argv.pop(1)
sys.argv[0] = module
runpy.run_module(module, run_name='__main__', alter_sys=True)
