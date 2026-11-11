"""Strict recording-level partition and immutable calibration input snapshots."""
from dataclasses import dataclass
import hashlib
import json
import re

from musicpower.music.models import InstrumentId, PitchMode
from ..contracts import Ingress, integer, start_identity
from ..policies import finite
from ..replay import canonical, decode

FAMILIES = ('PLAY', 'STOP', 'INSTRUMENT', 'MODE')
SPLITS = ('calibration-A', 'calibration-B')


class CalibrationError(ValueError):
    pass


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def keys(obj, required, optional=()):
    if type(obj) is not dict or set(obj) - set(required) - set(optional) or set(required) - set(obj):
        raise CalibrationError('missing or unrecognized fields')


def identifier(value):
    if type(value) is not str or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', value):
        raise CalibrationError('invalid ID')
    return value


def load_dataset(text):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise CalibrationError('duplicate JSON key')
            result[key] = value
        return result
    try:
        return json.loads(text, object_pairs_hook=pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(CalibrationError('nonfinite JSON')))
    except (ValueError, TypeError, OverflowError) as cause:
        raise CalibrationError(str(cause)) from cause


@dataclass(frozen=True)
class Recording:
    recording_id: str
    split: str
    events_bytes: bytes
    episodes_bytes: bytes

    @property
    def events(self):
        return json.loads(self.events_bytes)

    @property
    def episodes(self):
        return json.loads(self.episodes_bytes)


@dataclass(frozen=True)
class Dataset:
    participant_id: str
    seed: int
    recordings: tuple[Recording, ...]
    manifest_bytes: bytes

    @property
    def manifest(self):
        return json.loads(self.manifest_bytes)


def _events(rows):
    if type(rows) is not list or not rows:
        raise CalibrationError('recording requires complete events')
    ingress = None
    active = False
    starts = set()
    last_r = 0.
    fingerprints = []
    first_r = finite(rows[0]['r'], 'origin')
    for row in rows:
        kind = row['kind']
        r = finite(row['r'], 'arrival')
        if r < last_r or r < 0:
            raise CalibrationError('decreasing/negative arrival')
        last_r = r
        if kind == 'start':
            keys(row, ('kind', 'stream_id', 'epoch', 'r'))
            start_identity(row['stream_id'], row['epoch'])
            identity = (row['stream_id'], row['epoch'])
            if active or identity in starts:
                raise CalibrationError('overlapping/reused stream generation')
            starts.add(identity)
            ingress = Ingress(*identity)
            active = True
        elif kind == 'observation':
            keys(row, ('kind', 'stream_id', 'epoch', 'sequence', 't', 'r', 'label', 'score', 'play_y'), ('fingers',))
            if not active:
                raise CalibrationError('observation outside active recording segment')
            obs = decode(row)
            # Validate clocks/labels even for a duplicate: no corrupt row may hide
            # behind R1's intentional duplicate/terminal short circuit.
            t = finite(obs.t, 'observation time')
            if not 0 <= t <= r:
                raise CalibrationError('incoherent observation clock')
            finite(obs.prediction.score, 'score')
            integer(obs.sequence, 'sequence')
            start_identity(obs.stream_id, obs.epoch)
            if (obs.stream_id, obs.epoch) != ingress.identity:
                raise CalibrationError('conflicting stream IDs')
            ingress.accept(obs)
        elif kind in ('tick', 'stop'):
            keys(row, ('kind', 'r'))
            if ingress is None or (kind == 'stop' and not active):
                raise CalibrationError('clock/stop outside segment')
            if kind == 'stop':
                active = False
        else:
            raise CalibrationError('unsupported calibration row kind')
        normalized = {k: v for k, v in row.items() if k not in ('stream_id', 'epoch', 'sequence', 'r', 't')}
        # Only duplicate detection uses 1 ns rounding; replay clocks are untouched.
        normalized['r'] = round(r - first_r, 9)
        if 't' in row:
            normalized['t'] = round(finite(row['t'], 't') - first_r, 9)
        fingerprints.append(normalized)
    if rows[0]['kind'] != 'start' or rows[-1]['kind'] != 'stop' or active:
        raise CalibrationError('recording must have complete start/stop boundaries')
    return digest(fingerprints), first_r, last_r


def validate_dataset(raw):
    """Validate ALL A and B data before any optimization; never skip bad records."""
    try:
        keys(raw, ('schema', 'participant_id', 'seed', 'provenance', 'recordings'))
        if raw['schema'] != 'MAGC_CALIBRATION_V1' or raw['provenance'] not in ('SYNTHETIC', 'RECORDED_OFFLINE'):
            raise CalibrationError('unsupported schema/provenance')
        participant = identifier(raw['participant_id'])
        integer(raw['seed'], 'seed')
        if type(raw['recordings']) is not list:
            raise CalibrationError('recordings must be list')
        # Inspect split headers first, so test/development payload is never consumed.
        for rec in raw['recordings']:
            if type(rec) is not dict or rec.get('split') not in SPLITS:
                raise CalibrationError('only calibration-A/B split permitted')
        counts = [sum(r['split'] == s for r in raw['recordings']) for s in SPLITS]
        if counts != [2, 1]:
            raise CalibrationError('require two whole A blocks and one independent B block')
        recordings = []
        manifest = []
        ids, lineages, sources, contents, blocks, episode_ids = set(), set(), set(), set(), set(), set()
        for rec in sorted(raw['recordings'], key=lambda r: (r['split'], r['recording_id'])):
            keys(rec, ('recording_id', 'parent_recording_ids', 'participant_id', 'session_id',
                       'block_id', 'split', 'source_sha256', 'events', 'episodes'))
            rid = identifier(rec['recording_id'])
            session, block = identifier(rec['session_id']), identifier(rec['block_id'])
            if rec['participant_id'] != participant:
                raise CalibrationError('conflicting participant ID')
            parents = rec['parent_recording_ids']
            if type(parents) is not list or not parents or len(set(parents)) != len(parents):
                raise CalibrationError('full nonempty unique parent lineage required')
            for parent in parents:
                identifier(parent)
            lineage = {rid, *parents}
            if rid in parents or lineage & lineages or rid in ids or (session, block) in blocks:
                raise CalibrationError('recording/block/parent overlap')
            source = rec['source_sha256']
            if type(source) is not str or not re.fullmatch('[0-9a-f]{64}', source) or source in sources:
                raise CalibrationError('invalid/duplicate source hash')
            content, start, end = _events(rec['events'])
            if content in contents:
                raise CalibrationError('duplicate observation content (including renamed/shifted copy)')
            episodes = rec['episodes']
            if type(episodes) is not list:
                raise CalibrationError('episodes must be list')
            last_onset = None
            for ep in episodes:
                keys(ep, ('episode_id', 'family', 'onset', 'epoch', 'destination'))
                eid = identifier(ep['episode_id'])
                if eid in episode_ids:
                    raise CalibrationError('duplicate episode ID')
                episode_ids.add(eid)
                if ep['family'] not in FAMILIES:
                    raise CalibrationError('invalid action family')
                onset = finite(ep['onset'], 'onset')
                if not start <= onset < end or (last_onset is not None and onset <= last_onset):
                    raise CalibrationError('invalid/unsorted onset')
                integer(ep['epoch'], 'safety epoch')
                destination = ep['destination']
                allowed = ([i.value for i in InstrumentId] if ep['family'] == 'INSTRUMENT' else
                           [p.value for p in PitchMode] if ep['family'] == 'MODE' else [None])
                if destination not in allowed:
                    raise CalibrationError('invalid destination')
                last_onset = onset
            ids.add(rid); lineages.update(lineage); sources.add(source)
            blocks.add((session, block)); contents.add(content)
            recordings.append(Recording(rid, rec['split'], canonical(rec['events']), canonical(episodes)))
            manifest.append({k: rec[k] for k in ('recording_id', 'parent_recording_ids', 'participant_id',
                                                'session_id', 'block_id', 'split', 'source_sha256')} |
                            {'observation_fingerprint': content, 'events_sha256': digest(rec['events']),
                             'episodes_sha256': digest(episodes), 'episode_count': len(episodes)})
        if any(not sum(len(r.episodes) for r in recordings if r.split == s) for s in SPLITS):
            raise CalibrationError('N_intended must be positive on both calibration splits')
        return Dataset(participant, raw['seed'], tuple(recordings), canonical({
            'participant_id': participant, 'provenance': raw['provenance'],
            'input_sha256': digest(raw), 'recordings': manifest}))
    except (ValueError, TypeError, KeyError, OverflowError, AttributeError) as cause:
        raise CalibrationError(str(cause)) from cause
