"""Minimal calibration semantic scoring from post-arbiter accepted virtual effects."""
import math
from decimal import Decimal, Context, localcontext

from musicpower.music.models import INSTRUMENT_PROFILES
from ..policies import FAMILIES as LABEL_FAMILY, Offsets
from ..replay import decode
from ..runtime import Trial
from .data import FAMILIES, CalibrationError

FP_WEIGHTS = dict(zip(FAMILIES, (2, 2, 4, 4)))
FN_WEIGHTS = dict(zip(FAMILIES, (2, 4, 1, 1)))
CAPS = dict(zip(FAMILIES, (.250, .150, .400, .400)))


def decimal(value):
    # Canonical JSON numbers are interpreted by their shortest decimal token.
    # Fixed context below avoids cancellation and ambient decimal settings;
    # no epsilon/quantization can turn a true nextafter excess into acceptance.
    return Decimal(str(value))


def empirical_p95(values):
    return sorted(values)[math.ceil(.95 * len(values)) - 1] if values else None


def objective(metrics):
    cost = sum(FP_WEIGHTS[f] * metrics['families'][f]['fp'] +
               FN_WEIGHTS[f] * metrics['families'][f]['fn'] for f in FAMILIES)
    n = metrics['n_intended']
    if n <= 0:
        raise CalibrationError('N_intended must be positive')
    with localcontext(Context(prec=768)):
        capped = sum((decimal(v) for v in metrics['capped_latencies']), Decimal(0))
        return float(Decimal(cost) / n + Decimal('.1') * (capped / n) / Decimal('.500'))


def score_actions(episodes, outputs):
    families = {f: {'tp': 0, 'fp': 0, 'fn': 0, 'latencies': []} for f in FAMILIES}
    used = set()
    matches, capped = [], []
    with localcontext(Context(prec=768)):
        for i, ep in enumerate(episodes):
            onset = decimal(ep['onset'])
            end = min(onset + Decimal('.500'), decimal(episodes[i + 1]['onset']) if i + 1 < len(episodes) else Decimal('Infinity'))
            match = next((j for j, out in enumerate(outputs) if j not in used and
                          out['family'] == ep['family'] and out['epoch'] == ep['epoch'] and
                          out['destination'] == ep['destination'] and onset <= decimal(out['r']) < end), None)
            family = families[ep['family']]
            if match is None:
                family['fn'] += 1
                capped.append(.500)
            else:
                used.add(match)
                latency = float(decimal(outputs[match]['r']) - onset)
                family['tp'] += 1
                family['latencies'].append(latency)
                capped.append(min(latency, .500))
                matches.append({'episode_id': ep['episode_id'], 'output_index': match, 'latency': latency})
    for i, out in enumerate(outputs):
        if i not in used:
            families[out['family']]['fp'] += 1
    for family in families.values():
        family['p95'] = empirical_p95(family['latencies'])
    n = len(episodes)
    return {'families': families, 'n_intended': n, 'miss_rate': sum(f['fn'] for f in families.values()) / n if n else None,
            'capped_latencies': capped, 'matches': matches, 'safety_ok': True}


def screen(c, d, *, frozen_families=()):
    violations, insufficient = [], []
    for f in FAMILIES:
        if min(c['families'][f]['tp'], d['families'][f]['tp']) < 10:
            insufficient.append(f)
            continue
        dc, cc = decimal(d['families'][f]['p95']), decimal(c['families'][f]['p95'])
        with localcontext(Context(prec=768)):
            if dc > decimal(CAPS[f]): violations.append(f'{f}:ABSOLUTE_LATENCY')
            if dc > cc + Decimal('.050'): violations.append(f'{f}:RELATIVE_LATENCY')
    if 'n_intended' in c and 'n_intended' in d:
        # Exact FN/N difference: repeating displayed fractions cannot change an
        # inclusive +5 percentage point decision. Both denominators are positive.
        cn, dn = c['n_intended'], d['n_intended']
        cf = sum(c['families'][f]['fn'] for f in FAMILIES)
        df = sum(d['families'][f]['fn'] for f in FAMILIES)
        miss_excess = 20 * (df * cn - cf * dn) > cn * dn
    else:
        with localcontext(Context(prec=768)):
            miss_excess = decimal(d['miss_rate']) > decimal(c['miss_rate']) + Decimal('.05')
    if miss_excess: violations.append('MISS_RATE')
    if not d['safety_ok']: violations.append('LOGICAL_SAFETY')
    eligible = not violations and not (set(insufficient) - set(frozen_families))
    return {'passed': bool(eligible and not insufficient), 'eligible': bool(eligible),
            'violations': violations, 'insufficient_families': insufficient}


def tie_key(j, offsets, raw):
    preference = {0.: 0, .020: 1, -.020: 2}
    return (j, math.fsum(abs(v) for v in offsets), tuple(preference[v] for v in raw))


def replay_trace(recording, offsets=None):
    trial = Trial('C' if offsets is None else 'D', offsets=Offsets() if offsets is None else offsets)
    for row in recording.events:
        if row['kind'] == 'start': trial.start(row['stream_id'], row['epoch'], row['r'])
        elif row['kind'] == 'observation': trial.observe(decode(row))
        elif row['kind'] == 'tick': trial.tick(row['r'])
        else: trial.stop(row['r'])
    result = trial.result()
    if result['errors'] or any(s['reason'] in ('VALIDATION_ERROR', 'RUNTIME_ERROR') for s in result['safety']):
        raise CalibrationError('invalid recording replay')
    return result


def replay_recording(recording, offsets=None):
    result = replay_trace(recording, offsets)
    accepted = {r['identity']: r for r in result['dispatch'] if r['status'] == 'VIRTUAL_ACCEPTED'}
    actions, execution_misses = [], []
    for row in result['events']:
        if row['kind'] != 'POLICY' or not row['event'] or row['event']['current'] == 'UNKNOWN':
            continue
        family = next(v for k, v in LABEL_FAMILY.items() if k.value == row['event']['current'])
        prefix = f"frame-{row['sequence']}:{row['epoch']}:"
        batch = next((v for k, v in accepted.items() if k.startswith(prefix)), None)
        if batch is None:
            continue
        if family == 'PLAY' and not any(c['type'] == 'NOTE_ON' for c in batch['commands']):
            execution_misses.append(row['sequence'])
            continue
        destination = None
        if family == 'MODE': destination = batch['mode']
        elif family == 'INSTRUMENT':
            program = next(c['value'] for c in batch['commands'] if c['type'] == 'PROGRAM_CHANGE')
            destination = next(p.id.value for p in INSTRUMENT_PROFILES if p.midi_program == program)
        actions.append({'family': family, 'r': row['r'], 'epoch': row['epoch'], 'destination': destination})
    metrics = score_actions(recording.episodes, actions)
    metrics['safety_ok'] = (not result['notes'] and not result['indeterminate'] and
        all(s['cleanup_accepted'] and not s['indeterminate'] and not s['dispatch_budget_exceeded']
            for s in result['safety']) and all(r['status'] == 'VIRTUAL_ACCEPTED' for r in result['dispatch']))
    metrics['execution_misses'] = execution_misses
    return metrics


def evaluate(recordings, offsets=None):
    parts = [(r.recording_id, replay_recording(r, offsets)) for r in recordings]
    families = {}
    for f in FAMILIES:
        latencies = [v for _, p in parts for v in p['families'][f]['latencies']]
        families[f] = {k: sum(p['families'][f][k] for _, p in parts) for k in ('tp', 'fp', 'fn')}
        families[f].update(latencies=latencies, p95=empirical_p95(latencies))
    n = sum(p['n_intended'] for _, p in parts)
    metrics = {'families': families, 'n_intended': n,
               'miss_rate': sum(f['fn'] for f in families.values()) / n,
               'capped_latencies': [v for _, p in parts for v in p['capped_latencies']],
               'safety_ok': all(p['safety_ok'] for _, p in parts),
               'recordings': {rid: p for rid, p in parts}}
    metrics['objective'] = objective(metrics)
    return metrics
