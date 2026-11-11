"""Portable copy of the accepted no-audio software verification harness.

Usage: python -B scripts/verify_magc.py RECEIPT.json [pytest arguments]
Use an output path outside the checkout. This runs tests, never a hardware demo.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.magc.live.no_audio import install, prepare_spawn

install()
prepare_spawn()
original = subprocess.Popen


class GuardedPopen(original):
    def __init__(self, args, *pos, **kwargs):
        first = args[0] if isinstance(args, (list, tuple)) and args else ''
        if Path(str(first)).name.lower().startswith('python'):
            env = dict(kwargs.get('env') or os.environ)
            paths = [str(ROOT/'experiments/magc/live/bootstrap'), str(ROOT), str(ROOT/'src')]
            paths += env.get('PYTHONPATH', '').split(os.pathsep)
            env['PYTHONPATH'] = os.pathsep.join(dict.fromkeys(p for p in paths if p))
            env['PYTHONDONTWRITEBYTECODE'] = '1'
            kwargs['env'] = env
        super().__init__(args, *pos, **kwargs)


if __name__ == '__main__':
    subprocess.Popen = GuardedPopen
    import pytest
    code = pytest.main(sys.argv[2:])
    Path(sys.argv[1]).write_text(json.dumps({
        'exit_code': code, 'postflight': install(), 'hardware_execution': 'NOT_RUN'
    }, indent=2)+'\n', encoding='utf-8')
    raise SystemExit(code)
