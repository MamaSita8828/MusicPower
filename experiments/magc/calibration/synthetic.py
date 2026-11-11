"""Deterministic software-verification fixture, never participant evidence."""
import argparse
from pathlib import Path

from ..replay import canonical
from .data import digest


def synthetic_dataset():
    labels = [('PLAY', 'OPEN_PALM', None), ('STOP', 'FIST', None),
              ('INSTRUMENT', 'VICTORY', 'VIOLIN'), ('MODE', 'INDEX_UP', 'CONTINUOUS')]
    recordings = []
    for name, split, y, count in [('a1', 'calibration-A', .45, 5),
                                  ('a2', 'calibration-A', .50, 5),
                                  ('b1', 'calibration-B', .55, 10)]:
        events, episodes = [], []
        for i in range(count * 4):
            family, label, destination = labels[i % 4]
            start, stream = i * .5, f'{name}-{i}'
            events.append({'kind': 'start', 'stream_id': stream, 'epoch': 0, 'r': start})
            for j in range(25):
                t = round(start + j * .01, 8)
                events.append({'kind': 'observation', 'stream_id': stream, 'epoch': 0, 'sequence': j,
                               't': t, 'r': t, 'label': label, 'score': 1., 'play_y': y})
            events.append({'kind': 'stop', 'r': start + .25})
            episodes.append({'episode_id': f'{name}-e{i}', 'family': family, 'onset': start,
                             'epoch': i, 'destination': destination})
        recordings.append({'recording_id': name, 'parent_recording_ids': [f'root-{name}'],
                           'participant_id': 'synthetic-p1', 'session_id': 'synthetic-calibration',
                           'block_id': name, 'split': split, 'source_sha256': digest(events),
                           'events': events, 'episodes': episodes})
    return {'schema': 'MAGC_CALIBRATION_V1', 'participant_id': 'synthetic-p1',
            'seed': 20261101, 'provenance': 'SYNTHETIC', 'recordings': recordings}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(canonical(synthetic_dataset()))
