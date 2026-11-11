"""Offline calibration CLI. Invalid datasets produce no partial calibration artifacts."""
import argparse
import hashlib
import sys
from pathlib import Path

from ..replay import canonical
from .data import CalibrationError, load_dataset, validate_dataset
from .scoring import replay_trace
from .search import calibrate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = load_dataset(args.dataset.read_text(encoding='utf-8'))
        result = calibrate(raw)
        validated = validate_dataset(raw)
        # Final-offset trace export is replay only: no annotations, matching,
        # objective, screening, or second optimization is performed here.
        traces = {f'D-{r.recording_id}.json': canonical(replay_trace(r, result.offsets))
                  for r in validated.recordings}
        files = {'report.json': result.report_bytes,
                 'offsets.json': canonical(result.report['chosen_offsets']), **traces}
    except (CalibrationError, OSError, UnicodeError) as cause:
        print(f'CALIBRATION_REJECTED: {cause}', file=sys.stderr)
        return 2
    args.output.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        temporary = args.output / (name + '.tmp')
        temporary.write_bytes(content)
        temporary.replace(args.output / name)
    summary = {'status': result.report['status'], 'execution': 'VIRTUAL_ONLY',
               'files': {n: hashlib.sha256(b).hexdigest() for n, b in sorted(files.items())}}
    (args.output / 'summary.json').write_bytes(canonical(summary))
    print(canonical(summary).decode('utf-8'), end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
