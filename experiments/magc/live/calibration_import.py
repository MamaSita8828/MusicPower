"""Fail-closed import of a frozen R2-A result; no optimization or replay here."""
import hashlib
from pathlib import Path
import re

from ..calibration.data import FAMILIES, digest, identifier, integer, keys, load_dataset
from ..calibration.scoring import empirical_p95, objective, screen
from ..calibration.search import compact, grid, select_candidate, validate_b
from ..policies import Offsets, finite
from ..replay import canonical

R2A_MANIFEST = '19659361c62d52177391280bdce512baa20ec80a29a168c20d4bfe555351bb5e'


def require(condition, reason):
    if not condition: raise ValueError('calibration report: '+reason)


def same(actual, expected, reason):
    # JSON equality distinguishes booleans from numbers and never repairs input.
    require(canonical(actual) == canonical(expected), reason)


def hash_value(value):
    require(type(value) is str and re.fullmatch('[0-9a-f]{64}', value), 'invalid SHA256')


def metrics(value, *, full):
    required = ('families', 'n_intended', 'miss_rate', 'safety_ok', 'objective')
    keys(value, required + (('capped_latencies', 'recordings') if full else ('full_metrics_sha256',)))
    integer(value['n_intended'], 'N intended'); require(value['n_intended'] > 0, 'N intended')
    require(type(value['safety_ok']) is bool, 'safety flag')
    keys(value['families'], FAMILIES)
    counts = {}
    for f in FAMILIES:
        v = value['families'][f]
        keys(v, ('tp', 'fp', 'fn', 'p95') + (('latencies',) if full else ()))
        for k in ('tp', 'fp', 'fn'): integer(v[k], k)
        counts[f] = v['tp'] + v['fn']
        if v['tp']:
            require(v['p95'] is not None and 0 <= finite(v['p95'], 'p95') < .5, 'p95')
        else: require(v['p95'] is None, 'unsupported p95')
        if full:
            require(type(v['latencies']) is list and len(v['latencies']) == v['tp'], 'latency support')
            for latency in v['latencies']: require(0 <= finite(latency, 'latency') < .5, 'latency')
            same(v['p95'], empirical_p95(v['latencies']), 'p95 quantile')
    require(sum(counts.values()) == value['n_intended'], 'metric support total')
    same(value['miss_rate'], sum(v['fn'] for v in value['families'].values()) / value['n_intended'], 'miss rate')
    require(finite(value['objective'], 'objective') >= 0, 'objective')
    if full:
        require(type(value['capped_latencies']) is list and len(value['capped_latencies']) == value['n_intended'], 'capped latency count')
        for v in value['capped_latencies']: require(0 <= finite(v, 'capped latency') <= .5, 'capped latency')
        expected = sorted([v for f in FAMILIES for v in value['families'][f]['latencies']] +
                          [.5]*sum(value['families'][f]['fn'] for f in FAMILIES))
        same(sorted(value['capped_latencies']), expected, 'capped latency evidence')
        same(value['objective'], objective(value), 'objective formula')
    else: hash_value(value['full_metrics_sha256'])
    return counts


def manifest_check(manifest, participant):
    keys(manifest, ('participant_id', 'provenance', 'input_sha256', 'recordings'))
    require(manifest['participant_id'] == participant, 'dataset participant')
    require(manifest['provenance'] in ('SYNTHETIC', 'RECORDED_OFFLINE'), 'dataset provenance')
    hash_value(manifest['input_sha256'])
    require(type(manifest['recordings']) is list and len(manifest['recordings']) == 3, 'whole calibration blocks')
    seen, blocks, hashes = set(), set(), {k:set() for k in ('source_sha256','observation_fingerprint','events_sha256')}
    totals = {'calibration-A':0, 'calibration-B':0}; splits=[]
    for row in manifest['recordings']:
        keys(row, ('recording_id','parent_recording_ids','participant_id','session_id','block_id','split',
                   'source_sha256','observation_fingerprint','events_sha256','episodes_sha256','episode_count'))
        require(row['split'] in totals, 'only calibration-A/B sources allowed')
        require(row['participant_id'] == participant, 'source participant identity')
        rid=identifier(row['recording_id']); session=identifier(row['session_id']); block=identifier(row['block_id'])
        parents=row['parent_recording_ids']
        require(type(parents) is list and parents and len(set(parents)) == len(parents), 'parent lineage')
        for p in parents: identifier(p)
        lineage={rid,*parents}
        require(rid not in parents and not lineage & seen and (session,block) not in blocks, 'source identity overlap')
        seen.update(lineage); blocks.add((session,block))
        for k in (*hashes, 'episodes_sha256'):
            hash_value(row[k])
            if k in hashes:
                require(row[k] not in hashes[k], 'duplicate calibration source'); hashes[k].add(row[k])
        integer(row['episode_count'], 'episode count')
        totals[row['split']] += row['episode_count']; splits.append(row['split'])
    require(splits.count('calibration-A') == 2 and splits.count('calibration-B') == 1, 'A/B block counts')
    return totals


def validate_report(report, root):
    # Accepted R2-A artifact supplies the exact frozen config and mandatory source
    # identities. Optional later experimental sources are checked, never trusted
    # as a substitute for these inputs. No raw calibration/test labels are read.
    manifest_bytes=(root/'docs/agent-reports/magc-r2-a/postimages.sha256.json').read_bytes()
    require(hashlib.sha256(manifest_bytes).hexdigest() == R2A_MANIFEST, 'R2-A authority drift')
    authority=load_dataset(manifest_bytes.decode('utf-8'))
    relative='docs/agent-reports/magc-r2-a/synthetic-result/report.json'
    reference_bytes=(root/relative).read_bytes()
    require(hashlib.sha256(reference_bytes).hexdigest() == authority['files'][relative], 'config authority drift')
    reference=load_dataset(reference_bytes.decode('utf-8'))
    keys(report, tuple(reference))
    for field in ('schema','execution','seed_usage','efficacy_claim','ready_for_live'):
        same(report[field], reference[field], field)
    identifier(report['participant_id']); integer(report['seed'], 'seed')
    same(report['config'], reference['config'], 'frozen R0 config')
    same(report['config_sha256'], digest(report['config']), 'config digest')
    sources=report['source_hashes']; keys(sources, ('r1_manifest_sha256','files'))
    same(sources['r1_manifest_sha256'], reference['source_hashes']['r1_manifest_sha256'], 'R1 identity')
    files=sources['files']; required=reference['source_hashes']['files']
    require(type(files) is dict and files and set(required) <= set(files), 'missing mandatory source hashes')
    for name,h in files.items():
        hash_value(h)
        p=Path(name)
        require(not p.is_absolute() and '..' not in p.parts and p.as_posix() == name and
                name.startswith(('experiments/magc/','src/musicpower/')) and p.suffix == '.py', 'source identity')
        require(hashlib.sha256((root/p).read_bytes()).hexdigest() == h, 'source hash mismatch: '+name)
        if name in required: require(h == required[name], 'frozen calibration source mismatch')
    same(report['source_sha256'], digest(sources), 'source digest')
    totals=manifest_check(report['dataset_manifest'], report['participant_id'])
    a=report['calibration_A']; b=report['calibration_B']
    keys(a, ('episode_counts','rho','baseline_C','initial_frozen_families','grid_size','candidates','selected','chosen_metrics','unique_D_replays'))
    keys(b, ('baseline_C','selected_D','validation','candidate_evaluations','baseline_evaluations'))
    counts=metrics(a['baseline_C'],full=True)
    same(a['episode_counts'],counts,'A episode counts')
    require(a['baseline_C']['n_intended'] == totals['calibration-A'], 'A dataset support')
    rho={f:counts[f]/(counts[f]+20) for f in FAMILIES}
    same(a['rho'],rho,'shrinkage rho')
    frozen=[f for f in FAMILIES if counts[f] < 10 or a['baseline_C']['families'][f]['tp'] < 10]
    same(a['initial_frozen_families'],frozen,'initial support fallback')
    require(type(a['grid_size']) is int and a['grid_size'] == 81 and type(a['candidates']) is list and len(a['candidates']) == 81,'81 candidate audit')
    applied_keys=set(); effective_metrics={}
    for index,(raw,c) in enumerate(zip(grid(),a['candidates'])):
        keys(c, ('index','raw_grid','applied','objective','screen','frozen_families','support_resets','metrics'))
        same(c['index'],index,'candidate index'); same(c['raw_grid'],list(raw),'candidate grid')
        candidate_counts=metrics(c['metrics'],full=False); same(candidate_counts,counts,'candidate support')
        disabled=list(c['frozen_families'])
        require(disabled == [f for f in FAMILIES if f in disabled] and set(frozen) <= set(disabled),'frozen families')
        require(type(c['support_resets']) is list,'support reset audit')
        reset=set(frozen)
        for group in c['support_resets']:
            applied_keys.add(tuple(0. if f in reset else rho[f]*raw[i] for i,f in enumerate(FAMILIES)))
            require(type(group) is list and group and group == [f for f in FAMILIES if f in group] and not reset & set(group),'support reset families')
            reset.update(group)
        require(reset == set(disabled),'support reset consistency')
        insufficient={f for f in FAMILIES if min(a['baseline_C']['families'][f]['tp'],c['metrics']['families'][f]['tp']) < 10}
        require(insufficient <= set(disabled),'candidate insufficient support')
        expected=[0. if f in disabled else rho[f]*raw[i] for i,f in enumerate(FAMILIES)]
        same(c['applied'],expected,'applied offsets/shrinkage'); applied_keys.add(tuple(expected))
        same(c['objective'],c['metrics']['objective'],'candidate objective audit')
        same(c['screen'],screen(a['baseline_C'],c['metrics'],frozen_families=disabled),'candidate screening')
        effective=tuple(expected)
        if not any(effective):same(c['metrics'],compact(a['baseline_C']),'zero-offset metrics must equal C')
        if effective in effective_metrics:same(c['metrics'],effective_metrics[effective],'conflicting metrics for identical offsets')
        effective_metrics[effective]=c['metrics']
    chosen=select_candidate(a['candidates'])
    same(a['selected'],chosen,'selection/tie-break audit')
    proposed=[0.]*4 if chosen is None else chosen['applied']
    metrics(a['chosen_metrics'],full=True)
    if chosen is not None: same(compact(a['chosen_metrics']),chosen['metrics'],'selected full metrics')
    else: same(a['chosen_metrics'],a['baseline_C'],'no eligible candidate uses C')
    # search_a always replays chosen (zero when none), possibly one extra cache key.
    applied_keys.add(tuple(proposed))
    same(a['unique_D_replays'],len(applied_keys),'effective replay count')
    same(report['proposed_offsets'],dict(zip((f.lower() for f in FAMILIES),proposed)),'proposed offsets')
    bcounts=metrics(b['baseline_C'],full=True); same(metrics(b['selected_D'],full=True),bcounts,'B support')
    require(b['baseline_C']['n_intended'] == totals['calibration-B'],'B dataset support')
    for split,results in (('calibration-A',(a['baseline_C'],a['chosen_metrics'])),
                          ('calibration-B',(b['baseline_C'],b['selected_D']))):
        recordings={r['recording_id']:r for r in report['dataset_manifest']['recordings'] if r['split']==split}
        for result in results:
            keys(result['recordings'],tuple(recordings))
            for rid,row in recordings.items():
                same(result['recordings'][rid]['n_intended'],row['episode_count'],'recording identity/support')
    same(b['candidate_evaluations'],1,'B single evaluation'); same(b['baseline_evaluations'],1,'B baseline evaluation')
    validation=validate_b(b['baseline_C'],b['selected_D'])
    same(b['validation'],validation,'B validation')
    support={f:{'n_A':counts[f],'n_B':bcounts[f],'rho':rho[f],
               'correct_C_A':a['baseline_C']['families'][f]['tp'],
               'correct_D_A':a['chosen_metrics']['families'][f]['tp'],
               'correct_C_B':b['baseline_C']['families'][f]['tp'],
               'correct_D_B':b['selected_D']['families'][f]['tp']} for f in FAMILIES}
    same(report['support'],support,'support audit'); same(report['applied_shrinkage'],support,'applied shrinkage audit')
    reasons=[]
    if frozen: reasons.append('A_INSUFFICIENT_SUPPORT')
    if chosen is None: reasons.append('A_NO_ELIGIBLE_CANDIDATE')
    if chosen and chosen['support_resets']: reasons.append('A_CANDIDATE_SUPPORT_FALLBACK')
    reasons.extend(validation['reasons'])
    zero=chosen is None or not validation['passed']
    same(report['fallback'],{'global_zero':zero,'reasons':reasons,'per_family_A':frozen if chosen is None else chosen['frozen_families']},'fallback audit')
    same(report['status'],'FALLBACK' if zero else 'PARTIAL_SUPPORT' if reasons else 'VALIDATED','status')
    applied=dict(zip((f.lower() for f in FAMILIES),[0.]*4 if zero else proposed))
    same(report['chosen_offsets'],applied,'chosen offsets contradict selection/fallback')
    return Offsets(**applied)


def import_report(path):
    data=Path(path).read_bytes()
    try:
        report=load_dataset(data.decode('utf-8'))
        offsets=validate_report(report,Path(__file__).resolve().parents[3])
        return offsets, {'report_sha256':hashlib.sha256(data).hexdigest(),
                         'dataset_sha256':digest(report['dataset_manifest']),
                         'source_sha256':report['source_sha256'],'config_sha256':report['config_sha256']}
    except (ValueError,KeyError,TypeError,AttributeError,OverflowError,OSError) as cause:
        raise ValueError('invalid calibration report: '+str(cause)) from cause
