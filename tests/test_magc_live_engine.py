import threading
import time
import pytest
from experiments.magc.live.engine import Engine
from experiments.magc.live.recording import Recorder,load_recording,replay_recording
from test_magc_live_recording import header
from experiments.magc.live.codec import encode_observation
from test_magc_runtime import observation


@pytest.mark.parametrize('policy',list('ABCD'))
def test_no_frame_hand_loss_terminal_epoch_and_round_trip(tmp_path,policy):
    h=header();h['policy']=policy
    rec=Recorder(tmp_path/'r',h);engine=Engine(policy,rec)
    engine.start('s',0,0)
    for t in [0,.04,.08,.12,.16]:engine.observe(encode_observation(observation(t)))
    assert engine.trial.executor.notes
    engine.tick(.36)
    assert not engine.trial.executor.notes
    assert engine.trial.safety_log[-1]['reason']=='SENSOR_TIMEOUT'
    engine.stop(.37)
    engine.observe(encode_observation(observation(.4)))
    assert not engine.trial.executor.notes
    rec.close()
    replay=replay_recording(tmp_path/'r')[policy]
    assert replay==engine.trial.result()


def test_invalid_observation_stops_and_is_not_hidden(tmp_path):
    rec=Recorder(tmp_path/'r',header());engine=Engine('C',rec);engine.start('s',0,0)
    for t in [0,.04,.08]:engine.observe(encode_observation(observation(t)))
    bad=encode_observation(observation(.1));bad['score']=float('nan')
    engine.observe(bad)
    assert engine.trial.terminal and not engine.trial.executor.notes
    engine.stop(.12);rec.close()
    assert engine.quality()['invalid_observations']==1


def test_slow_recorder_io_does_not_own_safety_deadline(tmp_path):
    gate=threading.Event()
    def block():gate.wait(2)
    rec=Recorder(tmp_path/'r',header(),before_write=block,capacity=100)
    engine=Engine('A',rec);engine.start('s',0,0)
    engine.observe(encode_observation(observation(0)))
    before=time.monotonic();engine.tick(.2)
    assert time.monotonic()-before<.2
    assert not engine.trial.executor.notes
    engine.stop(.21);gate.set();rec.close()


def test_recorder_backpressure_and_write_failure_fail_closed(tmp_path):
    gate=threading.Event()
    rec=Recorder(tmp_path/'r',header(),before_write=lambda:gate.wait(2),capacity=1)
    engine=Engine('A',rec);engine.start('s',0,0)
    engine.observe(encode_observation(observation(0)))
    engine.tick(.01)
    assert engine.trial.terminal
    gate.set()
    with pytest.raises(Exception):rec.close()
    assert engine.failed


def test_hand_loss_and_sequence_gaps_are_reported(tmp_path):
    rec=Recorder(tmp_path/'r',header());e=Engine('C',rec);e.start('s',0,0)
    for i,t in enumerate([0,.04,.08,.12,.16]):e.observe(encode_observation(observation(t,sequence=i)))
    for seq,t in [(7,.18),(8,.24),(9,.30)]:e.observe(encode_observation(observation(t,sequence=seq,present=False)))
    e.tick(.36);e.stop(.37);rec.close()
    assert e.trial.safety_log[-2]['reason']=='HAND_LOSS_TIMEOUT'
    assert e.quality()['dropped_sequences']==2


def test_terminal_engine_revokes_and_closes_actual_backend(tmp_path):
    from experiments.magc.live.audio import HardwareExecutor
    from test_magc_live_audio import Backend
    b=Backend();ex=HardwareExecutor(b);rec=Recorder(tmp_path/'r',header())
    e=Engine('A',rec,executor=ex);e.start('s',0,0);e.observe(encode_observation(observation(0)))
    e.stop(.1);rec.close()
    assert ex.revoked and ex.closed and not ex.notes


def test_disk_writer_failure_causes_terminal_cleanup(tmp_path):
    fail=threading.Event()
    def writer():
        if fail.is_set():raise OSError('disk fault')
    rec=Recorder(tmp_path/'r',header(),before_write=writer);e=Engine('A',rec)
    e.start('s',0,0);e.observe(encode_observation(observation(0)))
    fail.set();e.tick(.01)
    deadline=time.monotonic()+1
    while not rec.error and time.monotonic()<deadline:time.sleep(.005)
    e.tick(.02)
    assert e.trial.terminal and not e.trial.executor.notes
    with pytest.raises(Exception):rec.close()


@pytest.mark.parametrize('bad',[{'kind':'tick','r':.01},None,[]])
def test_wrong_observation_kind_is_fail_closed(tmp_path,bad):
    rec=Recorder(tmp_path/'r',header());e=Engine('A',rec);e.start('s',0,0)
    e.observe(encode_observation(observation(0)));assert e.trial.executor.notes
    e.observe(bad)
    assert e.trial.terminal and not e.trial.executor.notes and e.failed
    e.stop(.1);rec.close()


def test_invalid_tick_and_stop_clocks_are_fail_closed(tmp_path):
    for kind in ('tick','stop'):
        rec=Recorder(tmp_path/kind,header());e=Engine('A',rec);e.start('s',0,0)
        e.observe(encode_observation(observation(0)))
        getattr(e,kind)(float('nan'))
        assert e.trial.terminal and not e.trial.executor.notes and e.failed
        e.stop(.1);rec.close()
