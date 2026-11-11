import json
import subprocess
import sys
import pytest
from experiments.magc.live.runner import run_session, make_header
from experiments.magc.live.recording import replay_recording,load_recording


def test_simulated_faults_independent_timer_and_round_trip(tmp_path):
    result=run_session(tmp_path/'run',policy='C',source='simulated',duration=.65,recording_id='sim-1')
    assert result['quality']['safety_interventions']>=1
    assert result['quality']['hardware']=='NOT_RUN'
    assert result['quality']['recording_complete']
    replay=replay_recording(tmp_path/'run')
    assert result['result']==replay['C']
    assert not replay['C']['notes']
    assert not list((tmp_path/'run').glob('*.mp4'))


def test_blocked_vision_process_does_not_block_note_off(tmp_path):
    result=run_session(tmp_path/'run',policy='A',source='blocked',duration=.7,recording_id='block-1')
    safety=result['result']['safety']
    timeout=next(r for r in safety if r['reason']=='SENSOR_TIMEOUT')
    assert timeout['cleanup_accepted']
    assert not result['result']['notes']
    assert timeout['r']-timeout['deadline']<.12  # observed test scheduling, not hardware bound
    assert result['quality']['vision_forced_termination']
    assert not result['quality']['recording_complete']


def test_cli_audio_and_media_fail_before_camera_or_backend_creation(tmp_path):
    for flag in ['--audio','--record-video']:
        p=subprocess.run([sys.executable,'-B','-m','experiments.magc.live','--output',str(tmp_path/flag),flag],capture_output=True,text=True)
        assert p.returncode==2
        assert 'BLOCKED' in p.stderr
        assert not (tmp_path/flag).exists()


def test_source_and_configuration_hashes_cover_prior_candidates():
    h=make_header('local-1','C','simulated')
    assert h['source_hashes']
    assert h['config']['audio'] is False and h['raw_media'] is False


def test_automatic_session_ids_are_unique_and_runtime_versions_recorded():
    a=make_header(None,'C','simulated');b=make_header(None,'C','simulated')
    assert a['recording_id']!=b['recording_id']
    assert a['config']['session_id']==a['recording_id']
    assert a['config']['runtime_versions']['python']
    assert a['config']['runtime_versions']['numpy']


def test_real_processor_uses_frozen_recognizer_without_camera(monkeypatch):
    from experiments.magc.live.vision import VisionProcessor
    from musicpower.music.models import RoutedHands
    from test_magc_runtime import observation
    from musicpower.gesture.models import GestureLabel
    p=VisionProcessor('s',0)
    obs,meta=p.process_hands((observation(0).hands.play,),0,0,now=lambda:.01)
    assert obs.sequence==0 and obs.prediction.label in list(GestureLabel)
    assert meta['recognizer_start']<=meta['recognizer_end']
    lost,_=p.process_hands((),1,.02,now=lambda:.03)
    assert lost.hands.play is None and lost.prediction.label is GestureLabel.UNKNOWN


def test_post_stop_cleanup_error_is_preserved_and_marks_incomplete(tmp_path,monkeypatch):
    from queue import Queue
    from threading import Event
    class Q(Queue):
        def close(self):pass
        def cancel_join_thread(self):pass
    class Process:
        pid=12345;exitcode=0
        def __init__(self,target,args,daemon):self.q=args[1];self.alive=False
        def start(self):self.alive=True;self.q.put({'kind':'READY'})
        def is_alive(self):return self.alive
        def join(self,timeout):
            self.alive=False
            self.q.put({'kind':'ERROR','reason':'VISION_CLOSE:RuntimeError'})
            self.q.put({'kind':'DONE'})
    class Context:
        def Queue(self,maxsize):return Q(maxsize)
        def Event(self):return Event()
    Context.Process=Process
    monkeypatch.setattr('experiments.magc.live.runner.mp.get_context',lambda _:Context())
    result=run_session(tmp_path/'r',source='simulated',duration=.01)
    assert not result['quality']['recording_complete']
    assert 'VISION_CLOSE' in result['quality']['worker_error']
    assert result['quality']['producer_done']
    assert 'VISION_CLOSE' in (tmp_path/'r/events.jsonl').read_text()
