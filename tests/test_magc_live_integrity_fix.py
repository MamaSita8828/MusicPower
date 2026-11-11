"""R2-B-FIX-01: fail-closed session publication and frozen calibration import."""
import copy
import hashlib
import json
from pathlib import Path
import sys

import pytest

from experiments.magc.live import __main__ as cli
from experiments.magc.live.recording import Recorder, RecordingError, load_recording, replay_recording
from experiments.magc.live.runner import run_session
from experiments.magc.replay import canonical
from test_magc_live_recording import header

ROOT = Path(__file__).resolve().parents[1]


def archived(name='synthetic-result'):
    return json.loads((ROOT / 'docs/agent-reports/magc-r2-a' / name / 'report.json').read_bytes())


def invoke_report(tmp_path, monkeypatch, report):
    path = tmp_path / 'report.json'
    path.write_bytes(canonical(report))
    calls = []

    def session(*args, **kwargs):
        calls.append(kwargs)
        return {'quality': {'recording_complete': True, 'worker_error': None}}

    monkeypatch.setattr(cli, 'run_session', session)
    monkeypatch.setattr(sys, 'argv', ['magc', '--output', str(tmp_path/'run'), '--policy', 'D',
                                    '--calibration-report', str(path)])
    return cli.main(), calls, path


@pytest.mark.parametrize('name', ['synthetic-result', 'synthetic-fallback-result'])
def test_valid_archived_calibration_import_is_deterministic(tmp_path, monkeypatch, name):
    report = archived(name)
    code, calls, path = invoke_report(tmp_path, monkeypatch, report)
    assert code == 0
    assert calls[0]['offsets'].stop == report['chosen_offsets']['stop']
    first = calls[0]
    code, calls, _ = invoke_report(tmp_path, monkeypatch, report)
    assert code == 0 and calls[0] == first
    assert first['calibration_binding']['report_sha256'] == hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize('fault', [
    'empty_sources', 'missing_source', 'malformed_hash', 'source_identity', 'source_digest',
    'chosen_offsets', 'proposed_offsets', 'rho', 'support', 'applied_shrinkage',
    'fallback', 'fallback_reasons', 'selection', 'grid', 'candidate_applied',
    'candidate_screen', 'candidate_objective', 'config', 'dataset_source', 'test_split',
    'participant', 'recording_identity', 'b_validation', 'b_evaluations', 'nan', 'boolean_offset',
])
def test_calibration_tampering_rejected_before_session(tmp_path, monkeypatch, capsys, fault):
    r = archived()
    if fault == 'empty_sources': r['source_hashes']['files'] = {}
    elif fault == 'missing_source': r['source_hashes']['files'].pop(next(iter(r['source_hashes']['files'])))
    elif fault == 'malformed_hash': r['source_hashes']['files'][next(iter(r['source_hashes']['files']))] = 'x'*64
    elif fault == 'source_identity':
        key = next(iter(r['source_hashes']['files']))
        r['source_hashes']['files']['../'+key] = r['source_hashes']['files'].pop(key)
    elif fault == 'source_digest': r['source_sha256'] = '0'*64
    elif fault == 'chosen_offsets': r['chosen_offsets'] = dict.fromkeys(r['chosen_offsets'], .020)
    elif fault == 'proposed_offsets': r['proposed_offsets']['play'] = .020
    elif fault == 'rho': r['calibration_A']['rho']['STOP'] = .5
    elif fault == 'support': r['support']['STOP']['n_A'] = 11
    elif fault == 'applied_shrinkage': r['applied_shrinkage']['STOP']['rho'] = .5
    elif fault == 'fallback': r['fallback']['global_zero'] = True
    elif fault == 'fallback_reasons': r['fallback']['reasons'] = ['B_SCREENING_FAILED']
    elif fault == 'selection': r['calibration_A']['selected'] = copy.deepcopy(r['calibration_A']['candidates'][40])
    elif fault == 'grid': r['calibration_A']['candidates'].pop()
    elif fault == 'candidate_applied': r['calibration_A']['candidates'][0]['applied'][0] = .02
    elif fault == 'candidate_screen': r['calibration_A']['candidates'][0]['screen']['eligible'] = False
    elif fault == 'candidate_objective': r['calibration_A']['candidates'][0]['objective'] += .1
    elif fault == 'config': r['config']['shrinkage_denominator'] = 19
    elif fault == 'dataset_source': r['dataset_manifest']['recordings'][0]['source_sha256'] = 'bad'
    elif fault == 'test_split': r['dataset_manifest']['recordings'][0]['split'] = 'T1'
    elif fault == 'participant': r['dataset_manifest']['recordings'][0]['participant_id'] = 'other'
    elif fault == 'recording_identity': r['dataset_manifest']['recordings'][0]['recording_id'] = 'renamed-source'
    elif fault == 'b_validation': r['calibration_B']['validation']['passed'] = False
    elif fault == 'b_evaluations': r['calibration_B']['candidate_evaluations'] = 2
    elif fault == 'boolean_offset': r['chosen_offsets']['play'] = False
    else:
        # Bypass canonical encoder only to exercise the strict report decoder.
        r['seed'] = float('nan')
    if fault == 'nan':
        # json.dumps permits NaN, importer must not.
        monkeypatch.setitem(invoke_report.__globals__, 'canonical', lambda value: json.dumps(value).encode())
    code, calls, _ = invoke_report(tmp_path, monkeypatch, r)
    assert code == 2
    assert calls == []
    assert 'EXPERIMENT_REJECTED:' in capsys.readouterr().err


def session_recorder(path):
    h = header(); h['config']['capture_outputs'] = True
    rec = Recorder(path, h)
    rec.append('INPUT', {'kind':'start', 'stream_id':'s', 'epoch':0, 'r':0.})
    rec.append('INPUT', {'kind':'stop', 'r':.1})
    return rec


def test_quality_write_failure_never_publishes_complete(tmp_path, monkeypatch):
    original = Path.write_bytes

    def fail_quality(path, data):
        if path.name.startswith('quality.json'): raise OSError('INJECTED_QUALITY_WRITE')
        return original(path, data)

    monkeypatch.setattr(Path, 'write_bytes', fail_quality)
    with pytest.raises((OSError, RecordingError), match='INJECTED_QUALITY_WRITE'):
        run_session(tmp_path/'run', source='simulated', duration=.01)
    manifest = json.loads((tmp_path/'run/manifest.json').read_bytes())
    assert manifest['complete'] is False
    assert 'INJECTED_QUALITY_WRITE' in manifest['error']
    with pytest.raises(RecordingError): load_recording(tmp_path/'run')


@pytest.mark.parametrize('fault', ['missing', 'corrupt', 'hash', 'unbound', 'inconsistent', 'incomplete'])
def test_session_loader_requires_quality_and_consistent_manifest(tmp_path, fault):
    # An intact legacy session is retained verbatim and must remain readable.
    source = ROOT/'docs/agent-reports/magc-r2-b/final-simulated-run'
    folder = tmp_path/'run'; folder.mkdir()
    for name in ('events.jsonl', 'manifest.json', 'quality.json'):
        (folder/name).write_bytes((source/name).read_bytes())
    assert load_recording(folder)['manifest']['complete']
    manifest = json.loads((folder/'manifest.json').read_bytes())
    if fault == 'missing': (folder/'quality.json').unlink()
    elif fault == 'corrupt': (folder/'quality.json').write_bytes(b'{broken')
    elif fault == 'hash': manifest['auxiliary']['quality.json'] = '0'*64
    elif fault == 'unbound': manifest.pop('auxiliary')
    elif fault == 'incomplete': manifest['complete'] = False
    else:
        quality = json.loads((folder/'quality.json').read_bytes()); quality['recording_complete'] = False
        (folder/'quality.json').write_bytes(canonical(quality))
        manifest['auxiliary']['quality.json'] = hashlib.sha256((folder/'quality.json').read_bytes()).hexdigest()
    (folder/'manifest.json').write_bytes(canonical(manifest))
    with pytest.raises(RecordingError): load_recording(folder)


def test_interruption_before_session_finalization_is_rejected(tmp_path):
    rec = session_recorder(tmp_path/'run')
    # close without required session quality must never promote a journal to a session.
    with pytest.raises(RecordingError): rec.close()
    with pytest.raises(RecordingError): load_recording(tmp_path/'run')


def test_successful_session_replay_remains_deterministic(tmp_path):
    result = run_session(tmp_path/'run', source='simulated', duration=.05)
    loaded = load_recording(tmp_path/'run')
    assert loaded['manifest']['complete'] and result['quality']['recording_complete']
    first = replay_recording(tmp_path/'run')
    assert canonical(first) == canonical(replay_recording(tmp_path/'run'))
    assert first['C'] == result['result']
    c, d = dict(first['C']), dict(first['D']); c.pop('policy'); d.pop('policy')
    assert c == d


def complete_quality():
    return {'recording_complete': True, 'recorder_accepted_complete': True,
            'worker_error': None, 'producer_done': True, 'worker_exitcode': 0,
            'vision_forced_termination': False}


@pytest.mark.parametrize('fault', ['quality_replace', 'final_manifest_replace', 'crash', 'quality_readback'])
def test_interrupted_atomic_publication_is_never_accepted(tmp_path, monkeypatch, fault):
    import os
    folder=tmp_path/'run'; rec=session_recorder(folder)
    replace=os.replace

    def interrupt(src, dst):
        src, dst=Path(src), Path(dst)
        final=dst.name == 'manifest.json' and json.loads(src.read_bytes())['complete']
        if (fault == 'quality_replace' and dst.name == 'quality.json') or (fault == 'final_manifest_replace' and final):
            raise OSError('INJECTED_PUBLICATION_FAILURE')
        if fault == 'crash' and final: raise KeyboardInterrupt('INJECTED_INTERRUPTION')
        replace(src,dst)
        if fault == 'quality_readback' and dst.name == 'quality.json': dst.write_bytes(b'broken')

    monkeypatch.setattr(os, 'replace', interrupt)
    with pytest.raises((RecordingError, KeyboardInterrupt)):
        rec.close(quality=complete_quality)
    assert json.loads((folder/'manifest.json').read_bytes())['complete'] is False
    assert (folder/'events.jsonl').is_file()
    with pytest.raises(RecordingError): load_recording(folder)


def test_completion_is_published_after_verified_quality(tmp_path, monkeypatch):
    import os
    folder=tmp_path/'run'; rec=session_recorder(folder)
    replace=os.replace; states=[]

    def observe_publication(src,dst):
        src,dst=Path(src),Path(dst)
        if dst.name == 'manifest.json' and json.loads(src.read_bytes())['complete']:
            # The visible manifest must still reject the dataset at this boundary.
            with pytest.raises(RecordingError): load_recording(folder)
            q=(folder/'quality.json').read_bytes()
            assert hashlib.sha256(q).hexdigest() == json.loads(src.read_bytes())['auxiliary']['quality.json']
            assert json.loads(q)['recording_complete'] is True
            states.append('quality verified before completion')
        replace(src,dst)

    monkeypatch.setattr(os,'replace',observe_publication)
    rec.close(quality=complete_quality)
    assert states == ['quality verified before completion']
    assert load_recording(folder)['manifest']['complete'] is True


@pytest.mark.parametrize('fault', ['minimal_report','duplicate_json','missing_source_rehashed','extra_identity_rehashed', 'fallback_nonzero'])
def test_additional_import_boundaries(tmp_path,monkeypatch,capsys,fault):
    r=archived('synthetic-fallback-result' if fault == 'fallback_nonzero' else 'synthetic-result')
    if fault == 'minimal_report':
        r={'schema':'MAGC_CALIBRATION_RESULT_V1','source_hashes':{'files':{}},'chosen_offsets':dict.fromkeys(r['chosen_offsets'],.020)}
    elif fault == 'duplicate_json':
        encoder=canonical
        monkeypatch.setitem(invoke_report.__globals__,'canonical',lambda value: b'{"schema":"MAGC_CALIBRATION_RESULT_V1",'+encoder(value)[1:])
    elif fault == 'missing_source_rehashed':
        r['source_hashes']['files'].pop(next(iter(r['source_hashes']['files'])))
        r['source_sha256']=hashlib.sha256(canonical(r['source_hashes'])).hexdigest()
    elif fault == 'extra_identity_rehashed':
        r['source_hashes']['files']['../outside.py']='0'*64
        r['source_sha256']=hashlib.sha256(canonical(r['source_hashes'])).hexdigest()
    else:r['chosen_offsets']['stop']=.01
    code,calls,_=invoke_report(tmp_path,monkeypatch,r)
    assert code == 2 and not calls
    assert 'EXPERIMENT_REJECTED:' in capsys.readouterr().err


def test_fresh_valid_report_with_current_sources_stays_compatible(tmp_path,monkeypatch):
    from experiments.magc.calibration.search import calibrate
    data=json.loads((ROOT/'docs/agent-reports/magc-r2-a/synthetic-low-support-input.json').read_bytes())
    report=calibrate(data).report
    code,calls,_=invoke_report(tmp_path,monkeypatch,report)
    assert code == 0
    assert calls[0]['offsets'].stop == 0.


@pytest.mark.parametrize('name,index', [('synthetic-result',40),('synthetic-fallback-result',0)])
def test_equal_effective_offsets_cannot_have_conflicting_audit_metrics(tmp_path,monkeypatch,name,index):
    r=archived(name);c=r['calibration_A']['candidates'][index]
    c['objective']+=1.;c['metrics']['objective']+=1.
    code,calls,_=invoke_report(tmp_path,monkeypatch,r)
    assert code == 2 and not calls
