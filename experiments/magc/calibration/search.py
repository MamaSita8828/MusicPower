"""Exhaustive A-only optimization, followed by one independent B check."""
from dataclasses import dataclass
from itertools import product
import hashlib
import json
from pathlib import Path

from ..policies import Offsets, PARAMS
from ..replay import canonical
from .data import CalibrationError, FAMILIES, validate_dataset, digest
from .scoring import evaluate, screen, tie_key, FP_WEIGHTS, FN_WEIGHTS, CAPS

R1_MANIFEST_SHA256 = '4cc2bf1ba1bb1af469ea526abe7ecd190b8995bf679deb554acda2b31f90b2df'


def grid():
    return tuple(product((-.020, 0., .020), repeat=4))


def select_candidate(candidates):
    eligible = [c for c in candidates if c['screen']['eligible']]
    return min(eligible, key=lambda c: tie_key(c['objective'], c['applied'], c['raw_grid'])) if eligible else None


def compact(metrics):
    return {k: metrics[k] for k in ('n_intended', 'miss_rate', 'safety_ok', 'objective')} | {
        'families': {f: {k: metrics['families'][f][k] for k in ('tp', 'fp', 'fn', 'p95')}
                     for f in FAMILIES}, 'full_metrics_sha256': digest(metrics)}


def search_a(recordings):
    if not recordings or any(r.split != 'calibration-A' for r in recordings):
        raise CalibrationError('A search accepts only calibration-A recordings')
    counts = {f: sum(ep['family'] == f for r in recordings for ep in r.episodes) for f in FAMILIES}
    rho = {f: counts[f] / (counts[f] + 20) for f in FAMILIES}
    baseline = evaluate(recordings)
    frozen = [f for f in FAMILIES if counts[f] < 10 or baseline['families'][f]['tp'] < 10]
    cache = {}

    def replay(applied):
        key = tuple(applied)
        if key not in cache:
            cache[key] = evaluate(recordings, Offsets(*key))
        return cache[key]

    candidates = []
    for index, raw in enumerate(grid()):
        disabled = set(frozen)
        support_resets = []
        while True:
            applied = [0. if f in disabled else rho[f] * raw[i] for i, f in enumerate(FAMILIES)]
            metrics = replay(applied)
            insufficient = {f for f in FAMILIES if min(baseline['families'][f]['tp'], metrics['families'][f]['tp']) < 10}
            newly_disabled = insufficient - disabled
            if not newly_disabled:
                break
            disabled.update(newly_disabled)
            support_resets.append([f for f in FAMILIES if f in newly_disabled])
        screening = screen(baseline, metrics, frozen_families=disabled)
        candidates.append({'index': index, 'raw_grid': list(raw), 'applied': applied,
                           'objective': metrics['objective'], 'screen': screening,
                           'frozen_families': [f for f in FAMILIES if f in disabled],
                           'support_resets': support_resets, 'metrics': compact(metrics)})
    selected = select_candidate(candidates)
    chosen = [0.] * 4 if selected is None else selected['applied']
    chosen_metrics = replay(chosen)
    return {'episode_counts': counts, 'rho': rho, 'baseline_C': baseline,
            'initial_frozen_families': frozen, 'grid_size': 81,
            'candidates': candidates, 'selected': selected, 'chosen_metrics': chosen_metrics,
            'unique_D_replays': len(cache)}


def validate_b(c, d):
    screening = screen(c, d)
    reasons = []
    if screening['insufficient_families']: reasons.append('B_INSUFFICIENT_SUPPORT')
    if screening['violations']: reasons.append('B_SCREENING_FAILED')
    if d['objective'] > c['objective']: reasons.append('B_OBJECTIVE_WORSE')
    return {'passed': screening['passed'] and not reasons, 'screen': screening, 'reasons': reasons}


def source_provenance():
    root = Path(__file__).resolve().parents[3]
    manifest_path = root / 'docs/agent-reports/magc-r1/postimages.sha256.json'
    manifest_bytes = manifest_path.read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest() != R1_MANIFEST_SHA256:
        raise CalibrationError('accepted R1 manifest changed')
    manifest = json.loads(manifest_bytes)
    if any(not (root / p).is_file() or hashlib.sha256((root / p).read_bytes()).hexdigest() != h
           for p, h in manifest['files'].items()):
        raise CalibrationError('accepted R1 candidate changed')
    paths = sorted((root / 'experiments/magc').rglob('*.py')) + sorted((root / 'src/musicpower').rglob('*.py'))
    return {'r1_manifest_sha256': R1_MANIFEST_SHA256,
            'files': {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}}


@dataclass(frozen=True)
class CalibrationResult:
    offsets: Offsets
    report_bytes: bytes

    @property
    def report(self):
        return json.loads(self.report_bytes)


def calibrate(raw):
    data = validate_dataset(raw)  # validates both splits completely before A replay
    sources = source_provenance()
    a_recordings = tuple(r for r in data.recordings if r.split == 'calibration-A')
    b_recordings = tuple(r for r in data.recordings if r.split == 'calibration-B')
    a = search_a(a_recordings)
    proposed = [0.] * 4 if a['selected'] is None else a['selected']['applied']
    # B is first replayed only after selection. No loop, grid or re-selection on B.
    c_b = evaluate(b_recordings)
    d_b = evaluate(b_recordings, Offsets(*proposed))
    b_check = validate_b(c_b, d_b)
    reasons = []
    if a['initial_frozen_families']: reasons.append('A_INSUFFICIENT_SUPPORT')
    if a['selected'] is None: reasons.append('A_NO_ELIGIBLE_CANDIDATE')
    if a['selected'] and a['selected']['support_resets']: reasons.append('A_CANDIDATE_SUPPORT_FALLBACK')
    reasons.extend(b_check['reasons'])
    global_zero = a['selected'] is None or not b_check['passed']
    applied = [0.] * 4 if global_zero else proposed
    offsets = Offsets(*applied)
    b_counts = {f: sum(ep['family'] == f for r in b_recordings for ep in r.episodes) for f in FAMILIES}
    support = {f: {'n_A': a['episode_counts'][f], 'n_B': b_counts[f], 'rho': a['rho'][f],
                   'correct_C_A': a['baseline_C']['families'][f]['tp'],
                   'correct_D_A': a['chosen_metrics']['families'][f]['tp'],
                   'correct_C_B': c_b['families'][f]['tp'], 'correct_D_B': d_b['families'][f]['tp']}
               for f in FAMILIES}
    config = {'version': 'MAGC-R0-PROPOSAL-1', 'families': list(FAMILIES), 'grid': [-.020, 0., .020],
              'grid_size': 81, 'shrinkage_denominator': 20, 'minimum_episodes_A': 10,
              'minimum_correct_matches_per_family_per_split': 10, 'latency_caps': CAPS,
              'max_p95_increase': .050, 'max_miss_increase': .05, 'match_window': .500,
              'FP_weights': FP_WEIGHTS, 'FN_weights': FN_WEIGHTS,
              'capped_latency_weight': .1, 'population_parameters': PARAMS,
              'calibration_arithmetic': 'shortest decimal tokens; fixed Decimal precision 768; no epsilon',
              'miss_screen_arithmetic': 'exact integer FN/N cross-multiplication against 1/20',
              'tie_preference': [0., .020, -.020], 'quantile': 'inverse empirical CDF'}
    status = 'FALLBACK' if global_zero else 'PARTIAL_SUPPORT' if reasons else 'VALIDATED'
    report = {'schema': 'MAGC_CALIBRATION_RESULT_V1', 'status': status, 'execution': 'VIRTUAL_ONLY',
              'participant_id': data.participant_id, 'seed': data.seed, 'seed_usage': 'NONE_EXHAUSTIVE_GRID',
              'dataset_manifest': data.manifest, 'config': config, 'config_sha256': digest(config),
              'source_hashes': sources, 'source_sha256': digest(sources),
              'proposed_offsets': dict(zip((f.lower() for f in FAMILIES), proposed)),
              'chosen_offsets': dict(zip((f.lower() for f in FAMILIES), applied)),
              'applied_shrinkage': support, 'support': support, 'calibration_A': a,
              'calibration_B': {'baseline_C': c_b, 'selected_D': d_b, 'validation': b_check,
                                'candidate_evaluations': 1, 'baseline_evaluations': 1},
              'fallback': {'global_zero': global_zero, 'reasons': reasons,
                           'per_family_A': a['initial_frozen_families'] if a['selected'] is None else a['selected']['frozen_families']},
              'efficacy_claim': 'UNVERIFIED', 'ready_for_live': False}
    return CalibrationResult(offsets, canonical(report))
