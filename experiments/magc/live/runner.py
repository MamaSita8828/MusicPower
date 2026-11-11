"""No-audio orchestration: independent supervisor loop and spawned vision process."""
from .no_audio import install,prepare_spawn
install()
import hashlib
import json
import multiprocessing as mp
from pathlib import Path
from queue import Empty
import time
import platform
from uuid import uuid4
from importlib.metadata import version,PackageNotFoundError

from ..policies import Offsets, finite
from ..replay import canonical
from .engine import Engine
from .recording import Recorder,RecordingError,replay_recording
from .vision import worker
from .shutdown import WorkerShutdown
from .metadata import hardware_status


def make_header(recording_id,policy,source,offsets=Offsets()):
    if recording_id is None:recording_id='local-'+uuid4().hex
    root=Path(__file__).resolve().parents[3];hashes={}
    expected={'magc-r1':'4cc2bf1ba1bb1af469ea526abe7ecd190b8995bf679deb554acda2b31f90b2df',
              'magc-r2-a':'19659361c62d52177391280bdce512baa20ec80a29a168c20d4bfe555351bb5e'}
    for name,digest in expected.items():
        p=root/'docs/agent-reports'/name/'postimages.sha256.json'
        if hashlib.sha256(p.read_bytes()).hexdigest()!=digest:raise ValueError('candidate manifest drift')
        hashes[p.relative_to(root).as_posix()]=digest
        for relative,h in json.loads(p.read_text())['files'].items():
            if hashlib.sha256((root/relative).read_bytes()).hexdigest()!=h:raise ValueError(f'candidate drift: {relative}')
            hashes[relative]=h
    for p in sorted((root/'experiments/magc/live').rglob('*.py')):
        hashes[p.relative_to(root).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
    for p in sorted((root/'src/musicpower').rglob('*.py')):
        hashes[p.relative_to(root).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
    versions={'python':platform.python_version()}
    for package in ('numpy','mediapipe','opencv-contrib-python'):
        try:versions[package]=version(package)
        except PackageNotFoundError:versions[package]='NOT_INSTALLED'
    return {'schema':'MAGC_LIVE_TECHNICAL_V1','recording_id':recording_id,'participant_id':None,
            'policy':policy,'offsets':dict(zip(('play','stop','instrument','mode'),(offsets.play,offsets.stop,offsets.instrument,offsets.mode))),
            'source_hashes':hashes,'config':{'hand_mode':'ONE_HAND','audio':False,'target_tick_s':.010,
            'session_id':recording_id,'stream_namespace':'session_id/stream_id',
            'capture_outputs':True,'participant_study_enabled':False,
            'runtime_versions':versions,
            'clock':'shared monotonic seconds relative to parent origin','recognizer':'frozen production defaults',
            'capture_timestamp':'after camera read, exposure time unmeasured'},
            'provenance':'LIVE_LOCAL' if source=='camera' else 'SIMULATED','raw_media':False}


def run_session(path,*,policy='C',source='simulated',duration=2.,recording_id=None,
                offsets=Offsets(),model_path=None,camera_index=0,calibration_binding=None):
    duration=finite(duration,'duration')
    if duration<=0:raise ValueError('positive duration required')
    if source not in ('simulated','blocked','camera'):raise ValueError('source')
    parent_guard=install();prepare_spawn()
    origin=time.monotonic()
    header=make_header(recording_id,policy,source,offsets)
    header['config']['clock_origin_monotonic']=origin
    header['config']['camera_index']=camera_index if source=='camera' else None
    header['config']['worker_protocol']='MAGC_WORKER_V2'
    header['config']['no_audio_guard']=parent_guard
    if calibration_binding is not None:header['config']['calibration_report']=calibration_binding
    if source=='camera':
        model_path=Path(model_path)
        if not model_path.is_file() or model_path.suffix!='.task':raise ValueError('local .task model required')
        header['config']['model_sha256']=hashlib.sha256(model_path.read_bytes()).hexdigest()
    rec=Recorder(path,header);engine=Engine(policy,rec,offsets=offsets)
    context=mp.get_context('spawn');messages=context.Queue(maxsize=256);control=context.Queue(maxsize=256);stop=context.Event()
    now=lambda:time.monotonic()-origin
    process=context.Process(target=worker,args=(source,messages,stop,origin,'s',model_path,camera_index,control),daemon=True)
    supervisor=WorkerShutdown(process,messages,control,stop)
    ready=None;error=None;observation_count=0
    engine.start('s',0,0.)
    try:
        process.start()
        while not engine.failed:
            r=now();engine.tick(r)
            for message in supervisor.messages(control):
                supervisor.classify(message)
                engine._write('DIAGNOSTIC',{'kind':'WORKER_CONTROL','message':message})
            if supervisor.errors:raise RuntimeError('; '.join(supervisor.errors))
            if ready is not None and r>=ready+duration:break
            if ready is None and r>10.:raise RuntimeError('VISION_STARTUP_TIMEOUT')
            try:message=messages.get_nowait()
            except Empty:
                if not process.is_alive():raise RuntimeError('VISION_PROCESS_EXIT')
            else:
                supervisor.classify(message)
                kind=message['kind']
                if kind=='READY':ready=now()
                elif kind=='OBSERVATION':
                    row=message['row'];row['r']=now();engine.observe(row,message['meta']);observation_count+=1
                elif kind=='INVALID_LANDMARKS':
                    engine.stats['invalid_observations']+=1
                    engine._write('DIAGNOSTIC',message)
                elif kind=='ERROR':raise RuntimeError(message['reason'])
                elif kind=='DONE':raise RuntimeError('VISION_FINISHED_EARLY')
                else:raise RuntimeError('UNKNOWN_VISION_MESSAGE')
            stop.wait(.010)
    except (Exception,KeyboardInterrupt) as cause:
        error=f'{type(cause).__name__}: {cause}'
        engine._write('INPUT',{'kind':'error','r':engine.trial.r,'reason':error})
        engine.trial.fail_validation(error);engine.failed=True
    finally:
        engine.stop(now())
        def audit(message):
            try:rec.append('DIAGNOSTIC',{'kind':'POST_STOP_MESSAGE','message':message});return True
            except (RecordingError,ValueError):return False
        shutdown=supervisor.finish(audit)
        if shutdown['outcome']!='NORMAL_DONE':
            error=error or '; '.join(shutdown['errors']) or shutdown['outcome']+': '+str(shutdown['timeout_phase'] or shutdown['last_phase'])
        try:rec.append('DIAGNOSTIC',{'kind':'WORKER_SHUTDOWN','summary':shutdown})
        except (RecordingError,ValueError):error=error or 'RECORDER_SHUTDOWN_APPEND_FAILED'
        if error:rec.abort(error)
        for queue in (messages,control):queue.close();queue.cancel_join_thread()
    def quality_metadata():
        hardware=hardware_status(source,shutdown,observation_count,parent_guard)
        return engine.quality()|{'vision_forced_termination':shutdown['forced_termination'],
        'post_stop_worker_messages':shutdown['post_stop_messages'],'worker_error':error,
        'hardware':'CAMERA_HARDWARE_'+hardware['CAMERA_HARDWARE']['status'] if source=='camera' else 'NOT_RUN',
        'quality_schema':'MAGC_LIVE_QUALITY_V2','hardware_status':hardware,'shutdown':shutdown,
        'worker_exitcode':shutdown['exitcode'],'producer_done':shutdown['producer_done'],
        'source':source,'physical_latency':'UNMEASURED','ready_for_participant_study':False}
    try:rec.close(quality=quality_metadata)
    except RecordingError:
        # Expected producer failures return diagnostic incomplete quality; an IO
        # failure without a published quality artifact remains an explicit error.
        if not (Path(path)/'quality.json').is_file():raise
    quality=json.loads((Path(path)/'quality.json').read_text())
    if rec.invalid:quality['recording_complete']=False
    return {'quality':quality,'result':engine.trial.result()}
