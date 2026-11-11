"""Exhaustive search, support guards and one-shot validation on synthetic data only."""
import copy
import json

import pytest

from experiments.magc.calibration.data import validate_dataset, CalibrationError
from experiments.magc.calibration.search import calibrate, search_a, grid, select_candidate, validate_b
from experiments.magc.calibration.scoring import evaluate
from experiments.magc.policies import Offsets
from experiments.magc.replay import canonical, run_all
from test_magc_calibration_data import dataset, recording


def test_grid_is_exact_81_cartesian_points():
    points=grid()
    assert len(points)==len(set(points))==81
    assert all(set(p)<={-.02,0.,.02} for p in points)


def test_selection_objective_precedes_l1_and_tie_family_order():
    def c(j,raw,applied): return dict(objective=j,raw_grid=raw,applied=applied,screen={'eligible':True})
    candidates=[c(1,(-.02,0,0,0),(-.01,0,0,0)), c(1,(.02,0,0,0),(.01,0,0,0)),
                c(1,(0,0,0,0),(0,0,0,0)),c(.5,(0,.02,0,0),(0,.01,0,0))]
    assert select_candidate(candidates) is candidates[3]
    assert select_candidate(candidates[:3]) is candidates[2]
    assert select_candidate(candidates[:2]) is candidates[1]
    for cnd in candidates: cnd['screen']['eligible']=False
    assert select_candidate(candidates) is None


def test_low_support_records_all_81_candidates_and_explicit_fallback():
    result=calibrate(dataset())
    report=result.report
    assert len(report['calibration_A']['candidates'])==81
    assert report['calibration_A']['unique_D_replays']==1
    assert result.offsets==Offsets()
    assert report['fallback']['global_zero']
    assert 'B_INSUFFICIENT_SUPPORT' in report['fallback']['reasons']
    assert report['calibration_B']['candidate_evaluations']==1
    assert report['status']=='FALLBACK'
    assert all(s['n_A']==2 and s['rho']==pytest.approx(2/22) for s in report['support'].values())


def test_episode_shrinkage_not_frame_count_and_nonzero_offsets_apply_to_replay():
    data=validate_dataset(dataset(count=5))  # A: 2*5 episodes/family, B: 5 (low support).
    a=search_a(tuple(r for r in data.recordings if r.split=='calibration-A'))
    assert all(v==10 for v in a['episode_counts'].values())
    assert all(v==pytest.approx(1/3) for v in a['rho'].values())
    assert len(a['candidates'])==81
    assert a['unique_D_replays']==81
    assert any(any(v!=0 for v in row['applied']) for row in a['candidates'])
    for row in a['candidates']:
        assert all(abs(v)<=.02/3 for v in row['applied'])
    assert a['selected']['objective']<=a['baseline_C']['objective']
    selected=Offsets(*a['selected']['applied'])
    rows=data.recordings[0].events
    c=run_all(rows)['C']; d=run_all(rows,offsets=selected)['D']
    assert d['notes']==[] and c['notes']==[]


def test_b_validation_requires_support_caps_miss_safety_and_not_worse_j():
    def metrics(j=0,p95=.1,tp=10,miss=0,safe=True):
        return dict(objective=j,miss_rate=miss,safety_ok=safe,
                    families={f:dict(tp=tp,p95=p95) for f in ('PLAY','STOP','INSTRUMENT','MODE')})
    c=metrics()
    assert validate_b(c,metrics())['passed']
    assert 'B_OBJECTIVE_WORSE' in validate_b(c,metrics(j=.01))['reasons']
    assert 'B_INSUFFICIENT_SUPPORT' in validate_b(c,metrics(tp=9))['reasons']
    assert 'B_SCREENING_FAILED' in validate_b(c,metrics(p95=.16))['reasons']
    assert not validate_b(c,metrics(miss=.051))['passed']
    assert not validate_b(c,metrics(safe=False))['passed']


def test_changing_b_cannot_change_a_search_or_trigger_a_reselection():
    raw=dataset(); first=calibrate(raw)
    raw2=copy.deepcopy(raw)
    raw2['recordings'][2]['episodes'][0]['destination']=None
    # Change only B intended action to induce wrong-family matching.
    raw2['recordings'][2]['episodes'][0]['family']='STOP'
    second=calibrate(raw2)
    assert canonical(first.report['calibration_A'])==canonical(second.report['calibration_A'])
    assert second.report['calibration_B']['candidate_evaluations']==1
    assert first.offsets==second.offsets==Offsets()


def test_invalid_b_rejects_whole_calibration_without_partial_a_report():
    raw=dataset();raw['recordings'][2]['events'][2]['score']=float('nan')
    with pytest.raises(CalibrationError): calibrate(raw)


def test_result_report_and_original_input_are_immutable_snapshots():
    raw=dataset();before=canonical(raw); result=calibrate(raw)
    assert canonical(raw)==before
    report=result.report; report['chosen_offsets']['play']=.02
    assert result.report['chosen_offsets']['play']==0
    assert result.offsets==Offsets()
    assert len(result.report['source_hashes']['files'])>0
    assert result.report['config_sha256']


def test_recording_order_and_repeated_calibration_have_identical_selection_audit():
    raw=dataset(); a=calibrate(raw); b=calibrate(copy.deepcopy(raw))
    assert a.report_bytes==b.report_bytes
    assert a.offsets==b.offsets


def test_insufficient_a_family_is_zeroed_without_hiding_it_as_pass():
    raw=dataset(); data=validate_dataset(raw)
    a=search_a(tuple(r for r in data.recordings if r.split=='calibration-A'))
    assert set(a['initial_frozen_families'])=={'PLAY','STOP','INSTRUMENT','MODE'}
    assert all(row['applied']==[0.,0.,0.,0.] for row in a['candidates'])
    assert all(not row['screen']['passed'] for row in a['candidates'])
