import pytest
from musicpower.music.models import MusicCommand as C,MusicCommandType as K
from experiments.magc.live.audio import HardwareExecutor, BlockedForLive, require_audio_authority


class Backend:
    def __init__(self,fail=None):self.calls=[];self.fail=fail
    def __getattr__(self,name):
        def call(*args,**kwargs):
            self.calls.append((name,args,kwargs))
            if name==self.fail:raise RuntimeError('injected backend failure')
        return call


def test_actual_ledger_acceptance_order_epoch_and_terminal_revoke():
    b=Backend();e=HardwareExecutor(b)
    assert e.execute((C(K.NOTE_ON,60,100),),0,0,'on')
    assert e.notes=={(0,60)}
    assert not e.execute((C(K.PROGRAM_CHANGE,40),),0,.1,'unsafe')
    assert len(b.calls)==1
    assert e.execute((C(K.NOTE_OFF,60),C(K.PROGRAM_CHANGE,40)),0,.2,'switch')
    assert [x[0] for x in b.calls]==['note_on','note_off','program_change']
    e.revoke()
    assert not e.execute((C(K.NOTE_ON,60,100),),0,.3,'late')
    e.epoch=1
    assert not e.execute((C(K.NOTE_ON,60,100),),0,.4,'old')
    assert not e.notes


@pytest.mark.parametrize('failure',['note_on','program_change','note_off'])
def test_partial_backend_failure_indeterminate_and_cleanup(failure):
    b=Backend();e=HardwareExecutor(b)
    assert e.execute((C(K.NOTE_ON,60,100),),0,0,'initial')
    b.fail=failure
    commands=(C(K.NOTE_OFF,60),C(K.PROGRAM_CHANGE,40),C(K.NOTE_ON,64,100))
    assert not e.execute(commands,0,.1,'fault')
    assert e.indeterminate
    b.fail=None
    e.close(.2)
    assert not e.notes
    assert any(c[0]=='all_notes_off' for c in b.calls)
    assert any(c[0]=='close' for c in b.calls)
    assert e.indeterminate  # no false acoustic guarantee after successful cleanup


def test_invalid_batch_has_no_partial_backend_effects():
    b=Backend();e=HardwareExecutor(b)
    assert not e.execute((C(K.NOTE_ON,60,100),object()),0,0,'invalid')
    assert not b.calls and not e.notes


def test_audio_has_no_implicit_or_operator_flag_bypass():
    with pytest.raises(BlockedForLive):require_audio_authority()


def test_cleanup_attempts_all_safety_calls_even_when_note_off_fails():
    b=Backend();e=HardwareExecutor(b)
    e.execute((C(K.NOTE_ON,60,100),),0,0,'on');b.fail='note_off'
    e.close(.1)
    assert any(call[0]=='all_notes_off' for call in b.calls)
    assert any(call[0]=='pitch_bend' for call in b.calls)
    assert e.indeterminate
