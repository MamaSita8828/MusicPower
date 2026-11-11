"""Safety boundaries and actual AIR commands under deterministic virtual dispatch."""
from dataclasses import replace
from math import inf, nextafter

import numpy as np
import pytest

from musicpower.gesture.models import FingerState, FingerStates, GestureLabel as L, GesturePrediction
from musicpower.music.models import MusicCommand as Cmd, MusicCommandType as K, RoutedHands
from musicpower.vision.models import HandFrame, normalize_landmarks
from experiments.magc.contracts import Observation, Ingress
from experiments.magc.executor import VirtualExecutor
from experiments.magc.runtime import Trial


def observation(t, label=L.OPEN_PALM, *, r=None, sequence=None, present=True, stream='s', epoch=0, score=1.):
    raw=np.zeros((21,3),dtype=np.float32)
    raw[:,1]=.5
    raw[9,0]=.1
    hand=HandFrame(t,'Right',raw,normalize_landmarks(raw),raw[0]) if present else None
    return Observation(stream,epoch,int(round(t*100000))+1 if sequence is None else sequence,
                       t,t if r is None else r,
                       GesturePrediction(label,score,FingerStates(*(FingerState.AMBIGUOUS,)*4)),
                       RoutedHands(hand,None))


def running(name='C', **kwargs):
    trial=Trial(name,**kwargs)
    trial.start('s',0,0)
    return trial


def play(trial):
    for i,t in enumerate([0,.04,.08,.12,.16]): trial.observe(observation(t,sequence=i+1))
    # Fixed palm y=.5 maps to G4 (67) in the accepted C-major controller.
    assert trial.executor.notes == {(0,67)}


def accepted_commands(trial):
    return [c for row in trial.executor.log if row['status']=='VIRTUAL_ACCEPTED' for c in row['commands']]


@pytest.mark.parametrize('name',['A','B','C','D'])
def test_sensor_timeout_exact_deadline_and_common_cleanup(name):
    tr=running(name)
    play(tr)
    tr.tick(nextafter(.36,-inf))
    assert tr.executor.notes
    tr.tick(.36)
    assert not tr.executor.notes
    assert tr.safety_log[-1]['reason']=='SENSOR_TIMEOUT'
    assert tr.safety_log[-1]['deadline']==.36
    assert [c['type'] for c in accepted_commands(tr)[-3:]]==['NOTE_OFF','ALL_NOTES_OFF','PITCH_BEND']
    count=len(tr.executor.log)
    tr.tick(.4)
    assert len(tr.executor.log)==count


@pytest.mark.parametrize('name',['A','B','C','D'])
def test_hand_loss_deadline_uses_arrival_and_no_frames_needed(name):
    tr=running(name)
    play(tr)
    tr.observe(observation(.18,present=False,sequence=6))
    tr.observe(observation(.24,present=False,sequence=7))
    tr.tick(.36)
    assert not tr.executor.notes
    assert tr.safety_log[-1]['reason']=='HAND_LOSS_TIMEOUT'


def test_valid_hand_cancels_hand_loss_but_unknown_is_not_missing_hand():
    tr=running()
    play(tr)
    tr.observe(observation(.18,present=False,sequence=6))
    for i,t in enumerate([.22,.28,.34,.40],7):
        tr.observe(observation(t,L.UNKNOWN,sequence=i))
    assert not tr.safety_log


@pytest.mark.parametrize('name',['A','B','C','D'])
def test_terminal_stop_rejects_late_note_on_and_repeated_stop_is_idempotent(name):
    tr=running(name)
    play(tr)
    old=tr.epoch
    tr.stop(.17)
    count=len(tr.executor.log)
    tr.stop(.18)
    for i,t in enumerate([.2,.24,.28,.32],20): tr.observe(observation(t,sequence=i))
    assert len(tr.executor.log)==count
    assert not tr.executor.notes
    assert tr.dispatch((Cmd(K.NOTE_ON,60,100),),old,.33,'delayed') is False
    assert not tr.executor.notes


def test_timeout_frame_cannot_inherit_dwell_and_recovery_requires_new_enter():
    tr=running('B')
    tr.observe(observation(0))
    tr.observe(observation(.2))
    assert not tr.executor.notes
    assert tr.safety_log[-1]['reason']=='SENSOR_TIMEOUT'
    tr.observe(observation(.26))
    tr.observe(observation(.32))
    assert tr.executor.notes


def test_frozen_t_and_duplicate_sequences_never_keep_watchdog_alive():
    tr=running()
    play(tr)
    for r in [.20,.24,.28,.32]:
        tr.observe(observation(.16,r=r,sequence=int(r*1000)))
    tr.observe(observation(.16,r=.35,sequence=1))
    tr.tick(.36)
    assert tr.safety_log[-1]['reason']=='SENSOR_TIMEOUT'
    assert not tr.executor.notes


def test_stale_age_strict_boundary_and_old_epoch_dropped():
    ingress=Ingress('s',0)
    assert ingress.accept(observation(0,r=.2))[1]=='ACCEPTED'
    ingress=Ingress('s',0)
    assert ingress.accept(observation(0,r=nextafter(.2,inf)))[1]=='STALE'
    assert ingress.accept(observation(.1,r=.3,epoch=1))[1]=='OLD_STREAM_EPOCH'


@pytest.mark.parametrize('field,value',[
    ('t',float('nan')),('r',float('inf')),('t',-.1),('t',True),
    ('sequence',True),('sequence',-1),('epoch',False),('stream_id',''),
])
def test_invalid_envelope_fails_closed_after_active_note(field,value):
    tr=running()
    play(tr)
    tr.observe(replace(observation(.18,sequence=6),**{field:value}))
    assert tr.terminal
    assert not tr.executor.notes
    assert tr.safety_log[-1]['reason']=='VALIDATION_ERROR'


def test_decreasing_observation_and_arrival_clocks_fail_closed():
    for obs in [observation(.15,r=.18,sequence=6),observation(.18,r=.15,sequence=6)]:
        tr=running()
        play(tr)
        tr.observe(obs)
        assert tr.terminal and not tr.executor.notes


@pytest.mark.parametrize('fault',['reject','partial'])
def test_dispatch_fault_stops_trial_with_cleanup_and_honest_ledger(fault):
    tr=running('A')
    play(tr)
    tr.executor.fail_next=fault
    tr.observe(observation(.18,L.VICTORY,sequence=6))
    assert tr.terminal
    assert tr.safety_log[-1]['reason']=='DISPATCH_ERROR'
    assert tr.executor.indeterminate == (fault=='partial')
    assert not tr.executor.notes
    assert any(row['status']==('VIRTUAL_PARTIAL' if fault=='partial' else 'VIRTUAL_REJECTED')
               for row in tr.executor.log)


def test_atomic_validation_rejects_entire_batch_and_epoch_before_any_mutation():
    ex=VirtualExecutor()
    good=Cmd(K.NOTE_ON,60,100)
    assert ex.execute((good,object()),0,0,'bad') is False
    assert not ex.notes
    assert ex.execute((good,),1,0,'wrong-epoch') is False
    assert not ex.notes
    assert ex.execute((good,),0,0,'ok') is True
    assert ex.notes=={(0,60)}
    assert ex.execute((Cmd(K.PROGRAM_CHANGE,40),),0,.1,'switch-under-note') is False
    assert ex.programs=={}


def test_executor_identity_dedup_and_channel_validation():
    ex=VirtualExecutor()
    cmd=Cmd(K.NOTE_ON,60,100)
    assert ex.execute((cmd,),0,0,'id')
    assert not ex.execute((cmd,),0,.01,'id')
    assert ex.notes=={(0,60)}
    foreign=Cmd(K.NOTE_ON,61,100,channel=1)
    assert not ex.execute((foreign,),0,.02,'foreign-channel')
    assert ex.notes=={(0,60)}


def test_timeout_preserves_instrument_and_pitch_mode_and_clears_gate():
    tr=running('A')
    tr.observe(observation(0,L.VICTORY))
    tr.observe(observation(.04,L.INDEX_UP))
    state=tr.state
    tr.observe(observation(.08))
    tr.tick(.28)
    assert tr.state.instrument==state.instrument
    assert tr.state.pitch_mode==state.pitch_mode
    assert not tr.state.is_playing
    tr.observe(observation(.30))
    assert tr.state.is_playing


@pytest.mark.parametrize('label',[L.VICTORY,L.INDEX_UP])
def test_ten_second_held_switch_is_one_event_no_epoch_reset(label):
    tr=running()
    for i in range(301): tr.observe(observation(i/30,label,sequence=i))
    events=[r for r in tr.log if r['kind']=='POLICY' and r['event']]
    assert len(events)==1
    assert not tr.safety_log
    assert tr.epoch==0


def test_gesture_stop_is_not_terminal_and_play_can_resume():
    tr=running('A')
    play(tr)
    tr.observe(observation(.18,L.FIST,sequence=6))
    assert not tr.executor.notes and not tr.terminal and tr.epoch==0
    tr.observe(observation(.20,sequence=7))
    assert tr.executor.notes


def test_mutable_landmarks_revalidated_as_missing_hand_not_reused():
    tr=running()
    play(tr)
    obs=observation(.18,sequence=6)
    obs.hands.play.raw_landmarks[:]=float('nan')
    tr.observe(obs)
    for seq,t in [(7,.24),(8,.30)]: tr.observe(observation(t,present=False,sequence=seq))
    tr.tick(.36)
    assert tr.safety_log[-1]['reason']=='HAND_LOSS_TIMEOUT'


def test_new_start_is_explicit_and_old_stream_packet_cannot_restart():
    tr=running('A')
    play(tr)
    tr.stop(.18)
    tr.start('new',1,.2)
    tr.observe(observation(.21,sequence=100))
    assert not tr.executor.notes
    tr.observe(observation(.22,stream='new',epoch=1))
    assert tr.executor.notes


def test_executor_clock_validation_and_mode_change_ordering():
    from musicpower.music.models import PitchMode
    ex=VirtualExecutor()
    assert not ex.execute((),0,-1,'negative-time')
    assert ex.execute((Cmd(K.NOTE_ON,60,100),),0,.2,'active')
    assert not ex.execute((),0,.3,'mode-under-note',mode=PitchMode.CONTINUOUS)
    assert not ex.execute((),0,.1,'backward')
    assert ex.notes=={(0,60)} and ex.mode is PitchMode.SCALE


@pytest.mark.parametrize('field',['t','r'])
def test_numeric_overflow_observation_fails_closed(field):
    tr=running('A'); play(tr)
    tr.observe(replace(observation(.18,sequence=6),**{field:10**1000}))
    assert tr.terminal and not tr.executor.notes
    assert tr.safety_log[-1]['reason']=='VALIDATION_ERROR'


def test_numeric_overflow_tick_fails_closed():
    tr=running('A'); play(tr)
    tr.tick(10**1000)
    assert tr.terminal and not tr.executor.notes


@pytest.mark.parametrize('value',[10**1000,float('nan'),float('inf')],ids=['overflow','nan','inf'])
def test_rejected_executor_clock_is_serializable_and_does_not_mutate(value):
    from experiments.magc.replay import canonical
    ex=VirtualExecutor()
    assert not ex.execute((Cmd(K.NOTE_ON,60,100),),0,value,'bad-clock')
    assert not ex.notes
    canonical(ex.log)
