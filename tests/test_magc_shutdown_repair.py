"""HW-01 shutdown repair: terminal classification precedes recorder availability."""
import json
from queue import Queue
from threading import Event

import pytest

from experiments.magc.live.runner import run_session
from experiments.magc.live.recording import load_recording,RecordingError


def fake_context(monkeypatch, *, forced=False, error=False, missing=False):
    monkeypatch.setattr('experiments.magc.live.shutdown.SHUTDOWN_BUDGET_S',.1)
    class Q(Queue):
        def close(self):pass
        def cancel_join_thread(self):pass
    class Process:
        pid=123;exitcode=None
        def __init__(self,target,args,daemon):self.q=args[1];self.alive=False;self.killed=False
        def start(self):self.alive=True;self.q.put({'kind':'READY'})
        def is_alive(self):return self.alive
        def join(self,timeout):
            if self.alive and (not forced or self.killed):
                if error:self.q.put({'kind':'ERROR','reason':'FAKE_CLOSE_ERROR'})
                if not missing:self.q.put({'kind':'DONE'})
                self.alive=False;self.exitcode=-15 if self.killed else 0
        def terminate(self):self.killed=True
    class Context:
        def Queue(self,maxsize):return Q(maxsize)
        def Event(self):return Event()
    Context.Process=Process
    monkeypatch.setattr('experiments.magc.live.runner.mp.get_context',lambda _:Context())


def test_forced_drain_keeps_queued_done_and_error(tmp_path,monkeypatch):
    fake_context(monkeypatch,forced=True,error=True)
    result=run_session(tmp_path/'r',duration=.001)
    q=result['quality']
    assert q['producer_done'] is True
    assert 'FAKE_CLOSE_ERROR' in q['worker_error']
    assert q['shutdown']['outcome']=='FORCED_TERMINATION'
    assert q['shutdown']['timed_out'] is True
    assert not q['recording_complete']
    text=(tmp_path/'r/events.jsonl').read_text()
    assert 'FAKE_CLOSE_ERROR' in text and 'DONE' in text
    with pytest.raises(RecordingError):load_recording(tmp_path/'r')


@pytest.mark.parametrize('error,expected',[(False,'NORMAL_DONE'),(True,'WORKER_ERROR')])
def test_done_and_error_have_distinct_outcomes(tmp_path,monkeypatch,error,expected):
    fake_context(monkeypatch,error=error)
    result=run_session(tmp_path/'r',duration=.001)
    assert result['quality']['shutdown']['outcome']==expected
    assert result['quality']['recording_complete'] is (not error)
    if error:
        assert result['quality']['producer_done']
        with pytest.raises(RecordingError):load_recording(tmp_path/'r')
    else:assert load_recording(tmp_path/'r')['manifest']['complete']


def test_exit_without_done_is_not_normal(tmp_path,monkeypatch):
    fake_context(monkeypatch,missing=True)
    result=run_session(tmp_path/'r',duration=.001)
    assert result['quality']['shutdown']['outcome']=='SHUTDOWN_TIMEOUT'
    assert not result['quality']['recording_complete']


def run_fake_camera(tmp_path,monkeypatch,target,*,budget=2.):
    monkeypatch.setattr('experiments.magc.live.runner.worker',target)
    monkeypatch.setattr('experiments.magc.live.shutdown.SHUTDOWN_BUDGET_S',budget)
    model=tmp_path/'fake.task';model.write_bytes(b'FAKE_NOT_A_MEDIAPIPE_MODEL')
    return run_session(tmp_path/'r',source='camera',model_path=model,duration=.08)


def test_slow_valid_close_gets_stage_acks_and_normal_exit(tmp_path,monkeypatch):
    from magc_worker_fakes import slow_worker
    r=run_fake_camera(tmp_path,monkeypatch,slow_worker)
    s=r['quality']['shutdown']
    assert s['outcome']=='NORMAL_DONE' and s['elapsed_s']>=.65
    assert {'STOP_RECEIVED','CAMERA_CLOSE_ENTER','CAMERA_CLOSE_EXIT','TRACKER_CLOSE_EXIT','DATA_FLUSH_EXIT'}<=set(s['phases_seen'])
    assert not s['forced_termination'] and s['exitcode']==0
    assert load_recording(tmp_path/'r')['manifest']['complete']
    assert r['quality']['hardware_status']['CAMERA_HARDWARE']['status']=='RUN'
    assert r['quality']['hardware_status']['NATIVE_AUDIO']=='NOT_RUN'


def test_close_exception_is_error_even_with_done(tmp_path,monkeypatch):
    from magc_worker_fakes import error_worker
    r=run_fake_camera(tmp_path,monkeypatch,error_worker)
    s=r['quality']['shutdown']
    assert s['outcome']=='WORKER_ERROR' and s['producer_done']
    assert any('FAKE_CAMERA_CLOSE_ERROR' in e for e in s['errors'])
    assert 'TRACKER_CLOSE_EXIT' in s['phases_seen']
    assert not r['quality']['recording_complete']
    with pytest.raises(RecordingError):load_recording(tmp_path/'r')


@pytest.mark.parametrize('target,phase',[
    ('block_camera_worker','CAMERA_CLOSE_ENTER'),('block_tracker_worker','TRACKER_CLOSE_ENTER'),
    ('block_inference_worker','INFERENCE_ENTER')])
def test_blocked_fake_native_call_is_bounded_and_phase_is_preserved(tmp_path,monkeypatch,target,phase):
    import magc_worker_fakes
    r=run_fake_camera(tmp_path,monkeypatch,getattr(magc_worker_fakes,target),budget=.15)
    s=r['quality']['shutdown']
    assert s['outcome']=='FORCED_TERMINATION' and s['timed_out']
    assert s['timeout_phase']==phase and not s['unreaped']
    assert not r['quality']['recording_complete'] and not r['result']['notes']
    with pytest.raises(RecordingError):load_recording(tmp_path/'r')


def test_parent_drains_data_feeder_during_join(tmp_path,monkeypatch):
    from magc_worker_fakes import feeder_worker
    monkeypatch.setattr('experiments.magc.live.runner.worker',feeder_worker)
    r=run_session(tmp_path/'r',duration=.01)
    assert r['quality']['shutdown']['outcome']=='NORMAL_DONE'
    assert r['quality']['post_stop_worker_messages']>=401
    assert r['quality']['recording_complete']


def test_repeated_shutdown_finalization_is_idempotent():
    from experiments.magc.live.shutdown import WorkerShutdown
    class Process:
        pid=1;exitcode=0
        def is_alive(self):return False
    stop=Event();data=Queue();control=Queue();control.put({'kind':'DONE'})
    s=WorkerShutdown(Process(),data,control,stop)
    records=[];s.request_stop();s.request_stop()
    first=s.finish(lambda msg:records.append(msg))
    assert first['outcome']=='NORMAL_DONE'
    assert s.finish(lambda msg:pytest.fail('double drain')) is first
    assert len(records)==1 and stop.is_set()


def test_exit_visibility_race_waits_for_late_terminal_event():
    import time
    from threading import Thread
    from experiments.magc.live.shutdown import WorkerShutdown
    class Process:
        pid=1;exitcode=0
        def is_alive(self):return False
    data=Queue();control=Queue()
    def publish():time.sleep(.03);control.put({'kind':'DONE'})
    thread=Thread(target=publish);thread.start()
    s=WorkerShutdown(Process(),data,control,Event())
    assert s.finish(lambda _:True)['outcome']=='NORMAL_DONE'
    thread.join()


def test_terminal_classification_survives_recorder_append_failure(monkeypatch):
    from experiments.magc.live.shutdown import WorkerShutdown
    class Process:
        pid=1;exitcode=0
        def is_alive(self):return False
    data=Queue();control=Queue()
    control.put({'kind':'ERROR','reason':'EXACT_WORKER_ERROR'});control.put({'kind':'DONE'})
    s=WorkerShutdown(Process(),data,control,Event())
    outcome=s.finish(lambda _:False)
    assert outcome['producer_done'] and outcome['errors']==['EXACT_WORKER_ERROR']
    assert len(outcome['terminal_events'])==2 and outcome['audit_failed']


def test_recorder_finalization_failure_never_complete(tmp_path,monkeypatch):
    from pathlib import Path
    fake_context(monkeypatch)
    original=Path.write_bytes
    def fail_quality(path,data):
        if path.name.startswith('quality.json'):raise OSError('FAKE_QUALITY_FAILURE')
        return original(path,data)
    monkeypatch.setattr(Path,'write_bytes',fail_quality)
    with pytest.raises(RecordingError,match='FAKE_QUALITY_FAILURE'):run_session(tmp_path/'r',duration=.001)
    assert not json.loads((tmp_path/'r/manifest.json').read_bytes())['complete']
    with pytest.raises(RecordingError):load_recording(tmp_path/'r')


def test_legacy_hardware_metadata_is_read_without_rewriting():
    from pathlib import Path
    from experiments.magc.live.metadata import parse_hardware_status
    p=Path(__file__).resolve().parent/'fixtures/magc/legacy-hardware-quality.json'
    before=p.read_bytes();old=json.loads(before)
    parsed=parse_hardware_status(old)
    assert parsed['CAMERA_HARDWARE']=='PARTIAL' and parsed['NO_AUDIO_MODE']=='LEGACY_UNVERIFIED'
    assert parsed['original_hardware_literal']=='NOT_RUN' and p.read_bytes()==before


def test_camera_request_without_initialization_is_not_hardware_run(tmp_path,monkeypatch):
    fake_context(monkeypatch,error=True)
    model=tmp_path/'fake.task';model.write_bytes(b'FAKE')
    r=run_session(tmp_path/'r',source='camera',model_path=model,duration=.001)
    assert r['quality']['hardware_status']['CAMERA_HARDWARE']['status']=='NOT_RUN'
    assert r['quality']['hardware_status']['MEDIAPIPE_RUNTIME']['status']=='NOT_RUN'


def test_done_near_deadline_and_concurrent_stop_exit(monkeypatch):
    from experiments.magc.live.shutdown import WorkerShutdown
    monkeypatch.setattr('experiments.magc.live.shutdown.SHUTDOWN_BUDGET_S',.15)
    class Clock:
        value=0.
        def __call__(self):self.value+=.001;return self.value
    clock=Clock();data=Queue();control=Queue()
    class Process:
        pid=1;exitcode=None;alive=True
        def is_alive(self):return self.alive
        def join(self,timeout):
            clock.value+=timeout
            if clock.value>=.13:
                control.put({'kind':'DONE'});self.alive=False;self.exitcode=0
        def terminate(self):pytest.fail('near-deadline DONE was terminated')
    s=WorkerShutdown(Process(),data,control,Event(),clock=clock)
    # Stop may already be requested when child exits; repeated request is harmless.
    s.request_stop();outcome=s.finish(lambda _:True)
    assert outcome['outcome']=='NORMAL_DONE' and not outcome['timed_out']


def test_hardware_metadata_v2_round_trip(tmp_path,monkeypatch):
    from experiments.magc.live.metadata import parse_hardware_status
    fake_context(monkeypatch)
    r=run_session(tmp_path/'r',duration=.001)
    h=parse_hardware_status(r['quality'])
    assert h['schema']=='MAGC_HARDWARE_STATUS_V2'
    assert h['CAMERA_HARDWARE']['status']=='NOT_RUN'
    assert h['MEDIAPIPE_RUNTIME']['status']=='NOT_RUN'
    assert h['NO_AUDIO_MODE']['enabled'] and h['NATIVE_AUDIO']=='NOT_RUN'
    assert h['PHYSICAL_AUDIO_LATENCY']=='UNMEASURED'


def test_child_exit_racing_terminate_preserves_terminal_outcome(monkeypatch):
    import time
    from experiments.magc.live.shutdown import WorkerShutdown
    monkeypatch.setattr('experiments.magc.live.shutdown.SHUTDOWN_BUDGET_S',.01)
    data=Queue();control=Queue()
    class Process:
        pid=1;exitcode=None;alive=True
        def is_alive(self):return self.alive
        def join(self,timeout):time.sleep(min(timeout,.001))
        def terminate(self):
            self.alive=False;self.exitcode=0;control.put({'kind':'DONE'})
            raise OSError('child exited during terminate')
    s=WorkerShutdown(Process(),data,control,Event())
    result=s.finish(lambda _:True)
    assert result['outcome']=='SHUTDOWN_TIMEOUT'
    assert result['producer_done'] and not result['unreaped']
    assert any('TERMINATE_FAILED' in e for e in result['errors'])
