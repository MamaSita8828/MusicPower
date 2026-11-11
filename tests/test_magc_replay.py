"""Independently enumerated expected fixture events and byte determinism."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from experiments.magc.replay import run_all, canonical, load_fixture
from experiments.magc.runtime import Trial, Safety
from experiments.magc.executor import VirtualExecutor
from musicpower.music.models import MusicCommand as Cmd, MusicCommandType as K
from experiments.magc.contracts import Observation
from experiments.magc.policies import Offsets
from test_magc_runtime import observation, running, play

FIXTURES=Path(__file__).resolve().parents[1]/'experiments/magc/fixtures'


def test_nominal_hand_calculated_events_and_zero_offset_equivalence():
    rows=load_fixture(FIXTURES/'nominal.json')
    results=run_all(rows)
    expected={'A':[('ENTER',0.),('CHANGE',.24),('CHANGE',.48),('CHANGE',.80)],
              'B':[('ENTER',.12),('CHANGE',.36),('CHANGE',.60),('CHANGE',.92)],
              'C':[('ENTER',.08),('CHANGE',.32),('CHANGE',.68),('CHANGE',1.0)]}
    for name in 'ABC':
        got=[(r['event']['type'],r['t']) for r in results[name]['events'] if r['kind']=='POLICY' and r['event']]
        assert got==expected[name]
    c,d=dict(results['C']),dict(results['D'])
    c.pop('policy'); d.pop('policy')
    assert canonical(c)==canonical(d)
    assert all(result['notes']==[] and result['terminal'] for result in results.values())


@pytest.mark.parametrize('fixture',['nominal.json','faults.json','low_fps.json'])
def test_replay_bytes_repeat_in_fresh_independent_states(fixture):
    rows=load_fixture(FIXTURES/fixture)
    first=canonical(run_all(rows))
    assert first==canonical(run_all(rows))
    assert all(not result['notes'] for result in run_all(rows).values())


def test_common_forced_active_note_safety_equivalence():
    # Separate synthetic active-note opportunities: bypass all confirmation
    # differences and force exactly the same accepted note/heartbeat ledger.
    logs=[]
    for name in 'ABCD':
        tr=running(name)
        obs=observation(0)
        tr.safety.frame(obs)
        assert tr.dispatch((Cmd(K.NOTE_ON,60,100),),0,0,'forced-active')
        tr.tick(.199)
        assert tr.executor.notes=={(0,60)}
        tr.tick(.2)
        assert tr.safety_log[-1]['reason']=='SENSOR_TIMEOUT'
        assert not tr.executor.notes
        logs.append(canonical({'safety':tr.safety_log,'dispatch':tr.executor.log}))
    assert len(set(logs))==1


def test_late_current_epoch_batch_is_checked_against_deadline():
    tr=running('A'); play(tr)
    epoch=tr.epoch
    assert not tr.dispatch((Cmd(K.NOTE_ON,60,100),),epoch,.4,'late-current')
    assert tr.safety_log[-1]['reason']=='SENSOR_TIMEOUT'
    assert not tr.executor.notes


def test_low_fps_does_not_force_acceptance_at_upper_bound():
    results=run_all(load_fixture(FIXTURES/'low_fps.json'))
    assert not [r for r in results['C']['events'] if r['kind']=='POLICY' and r['event']]
    assert any(r['kind']=='POLICY' and r['event'] for r in results['B']['events'])


def test_mode_change_and_profile_change_end_air_epoch():
    for kind in ['mode','profile']:
        result=run_all([{'kind':'start','stream_id':'s','epoch':0,'r':0},
                        {'kind':kind,'r':.01}])
        assert all(r['terminal'] and r['safety'][-1]['reason']==kind.upper()+'_CHANGE'
                   for r in result.values())


def test_invalid_row_after_note_is_fail_closed_not_parser_crash():
    rows=[{'kind':'start','stream_id':'s','epoch':0,'r':0}]
    rows += [{'kind':'observation','stream_id':'s','epoch':0,'sequence':i,'t':t,'r':t,
              'label':'OPEN_PALM','score':1,'play_y':.5} for i,t in enumerate([0,.04,.08,.12])]
    rows.append({'kind':'observation','r':.16,'label':'WRONG'})
    results=run_all(rows)
    assert all(r['terminal'] and not r['notes'] and r['safety'][-1]['reason']=='VALIDATION_ERROR'
               for r in results.values())


def test_cli_writes_separate_policy_logs_and_recomputed_summary(tmp_path):
    result=subprocess.run([sys.executable,'-B','-m','experiments.magc.replay',
                           str(FIXTURES/'nominal.json'),'--output',str(tmp_path)],
                          capture_output=True,text=True)
    assert result.returncode==0,result.stderr
    summary=json.loads((tmp_path/'summary.json').read_text())
    assert set(summary['policies'])==set('ABCD')
    for name in 'ABCD':
        assert (tmp_path/f'{name}.json').is_file()
        assert summary['policies'][name]['unresolved_notes']==0


def test_malformed_start_is_recorded_as_error_instead_of_silent_success():
    result=run_all([{'kind':'start','stream_id':'s','epoch':True,'r':0}])
    assert all(r['errors'] and r['terminal'] for r in result.values())


def test_replay_decoder_numeric_overflow_after_note_fails_closed():
    rows=[{'kind':'start','stream_id':'s','epoch':0,'r':0}]
    rows += [{'kind':'observation','stream_id':'s','epoch':0,'sequence':i,'t':t,'r':t,
              'label':'OPEN_PALM','score':1,'play_y':.5} for i,t in enumerate([0,.04,.08,.12])]
    rows.append({'kind':'observation','stream_id':'s','epoch':0,'sequence':10,'t':10**1000,
                 'r':.16,'label':'OPEN_PALM','score':1,'play_y':.5})
    result=run_all(rows)
    assert all(r['terminal'] and not r['notes'] and r['errors'] for r in result.values())
