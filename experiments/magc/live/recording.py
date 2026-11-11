"""Nonblocking producer, single IO writer, chained records and explicit completion."""
import hashlib
import json
import os
from pathlib import Path
from queue import Queue, Full
from threading import Thread

from ..replay import canonical
from ..runtime import Trial
from ..policies import Offsets
from ..calibration.data import identifier, load_dataset
from .codec import decode_input


class RecordingError(RuntimeError):pass


def validate_header(h):
    required={'schema','recording_id','participant_id','policy','offsets','source_hashes','config','provenance','raw_media'}
    if type(h) is not dict or set(h)!=required or h['schema']!='MAGC_LIVE_TECHNICAL_V1':raise ValueError('header schema')
    identifier(h['recording_id'])
    if h['participant_id'] is not None:identifier(h['participant_id'])
    if h['policy'] not in 'ABCD' or len(h['policy'])!=1:raise ValueError('policy')
    if h['raw_media'] is not False:raise ValueError('raw media requires separate owner approval and implementation')
    if h['provenance'] not in ('SIMULATED','LIVE_LOCAL'):raise ValueError('provenance')
    Offsets(**h['offsets'])
    if h['config'].get('hand_mode')!='ONE_HAND':raise ValueError('codec only supports ONE_HAND AIR')
    if not h['source_hashes'] or any(type(v) is not str or len(v)!=64 or any(c not in '0123456789abcdef' for c in v) for v in h['source_hashes'].values()):raise ValueError('source hashes')


class Recorder:
    def __init__(self,path,header,*,capacity=4096,before_write=None):
        validate_header(header)
        self.path=Path(path);self.path.mkdir(parents=True,exist_ok=False)
        self.queue=Queue(maxsize=capacity);self.error=None;self.invalid=None;self.closed=False
        self.count=0;self.previous='0'*64;self.before_write=before_write
        self.session=header['config'].get('capture_outputs') is True
        self.thread=Thread(target=self._write,name='MAGC-recorder',daemon=True)
        self.thread.start();self.append('HEADER',header)

    def abort(self,reason):self.invalid=str(reason)

    def append(self,tag,payload):
        if self.closed or self.error or self.invalid:raise RecordingError('recorder unavailable')
        if tag not in ('HEADER','INPUT','OUTPUT','TIMING','DIAGNOSTIC'):raise ValueError('record tag')
        if tag=='INPUT':decode_input(payload)
        try:self.queue.put_nowait((tag,json.loads(canonical(payload))))
        except Full as cause:
            self.abort('RECORDER_BACKPRESSURE');raise RecordingError(self.invalid) from cause

    def _write(self):
        try:
            with (self.path/'events.jsonl').open('xb') as stream:
                while True:
                    item=self.queue.get()
                    if item is None:break
                    if self.before_write:self.before_write()
                    tag,payload=item
                    body={'index':self.count,'previous':self.previous,'tag':tag,'payload':payload}
                    digest=hashlib.sha256(canonical(body)).hexdigest()
                    stream.write(canonical(body|{'sha256':digest}))
                    self.previous=digest;self.count+=1
                stream.flush()
                os.fsync(stream.fileno())
        except Exception as cause:self.error=f'{type(cause).__name__}: {cause}'

    def close(self,timeout=2.,*,quality=None):
        if self.closed:return
        self.closed=True
        if self.thread.is_alive():
            try:self.queue.put(None,timeout=min(timeout,.5))
            except Full:self.abort('RECORDER_CLOSE_BACKPRESSURE')
            self.thread.join(timeout)
        if self.thread.is_alive():self.abort('RECORDER_CLOSE_TIMEOUT')
        path=self.path/'events.jsonl'
        manifest={'schema':'MAGC_RECORDING_MANIFEST_V1','complete':False,'count':self.count,'last':self.previous,
                  'events_sha256':hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None,
                  'error':self.error or self.invalid}
        # Publish an incomplete marker first. The sole completion boundary is the
        # final atomic manifest replacement, after closed/read-back artifacts.
        _publish(self.path/'manifest.json',manifest)
        try:
            complete=not(self.error or self.invalid or self.thread.is_alive())
            if self.session:
                if quality is None:raise RecordingError('session requires quality.json before completion')
                value=quality() if callable(quality) else dict(quality)
                value['recording_complete']=complete
                _publish(self.path/'quality.json',value)
                manifest['auxiliary']={'quality.json':hashlib.sha256((self.path/'quality.json').read_bytes()).hexdigest()}
            if not complete:raise RecordingError(manifest['error'] or 'recorder incomplete')
            final=manifest|{'complete':True,'error':None}
            _load_recording(self.path,final)  # same strict reader, before publication
            _publish(self.path/'manifest.json',final)
        except Exception as cause:
            self.abort(f'FINALIZATION_FAILED: {cause}')
            manifest['error']=self.invalid
            try:_publish(self.path/'manifest.json',manifest)
            except Exception:pass  # retain the already published incomplete marker
            # The previous manifest is already incomplete if publication fails.
            # Do not remove journals, quality files or interrupted pending files.
            raise RecordingError(self.invalid) from cause


def _publish(path,value):
    pending=path.with_name(path.name+'.pending')
    data=canonical(value)
    pending.write_bytes(data)
    with pending.open('r+b') as stream:os.fsync(stream.fileno())
    if pending.read_bytes()!=data:raise RecordingError('artifact read-back mismatch')
    load_dataset(pending.read_text(encoding='utf-8'))
    os.replace(pending,path)


def load_recording(path):
    try:
        path=Path(path);manifest=load_dataset((path/'manifest.json').read_text(encoding='utf-8'))
        return _load_recording(path,manifest)
    except (ValueError,KeyError,TypeError,OSError) as cause:raise RecordingError(str(cause)) from cause


def _load_recording(path,manifest):
    try:
        data=(path/'events.jsonl').read_bytes()
        if manifest.get('schema')!='MAGC_RECORDING_MANIFEST_V1' or manifest.get('complete') is not True:raise ValueError('incomplete recording')
        if manifest.get('error') is not None:raise ValueError('complete recording has error')
        if hashlib.sha256(data).hexdigest()!=manifest['events_sha256']:raise ValueError('journal hash')
        for name,digest in manifest.get('auxiliary',{}).items():
            if name!='quality.json' or hashlib.sha256((path/name).read_bytes()).hexdigest()!=digest:raise ValueError('auxiliary hash')
        records=[];previous='0'*64
        for index,line in enumerate(data.splitlines()):
            row=load_dataset(line.decode('utf-8'))
            if set(row)!={'index','previous','tag','payload','sha256'} or type(row['index']) is not int or row['index']!=index or row['previous']!=previous:raise ValueError('record sequence/chain')
            digest=row.pop('sha256')
            if hashlib.sha256(canonical(row)).hexdigest()!=digest:raise ValueError('record hash')
            if row['tag']=='INPUT':decode_input(row['payload'])
            elif row['tag'] not in ('HEADER','OUTPUT','TIMING','DIAGNOSTIC'):raise ValueError('record tag')
            records.append(row);previous=digest
        if len(records)!=manifest['count'] or previous!=manifest['last'] or not records or records[0]['tag']!='HEADER':raise ValueError('record count/header')
        if sum(r['tag']=='HEADER' for r in records)!=1:raise ValueError('duplicate header')
        validate_header(records[0]['payload'])
        # Legacy standalone journals do not require quality. Runner sessions are
        # identifiable by their hash-chained header, including older recordings.
        if records[0]['payload']['config'].get('capture_outputs') is True:
            if set(manifest.get('auxiliary',{}))!={'quality.json'}:raise ValueError('session requires bound quality.json')
            quality=load_dataset((path/'quality.json').read_text(encoding='utf-8'))
            if type(quality) is not dict or quality.get('recording_complete') is not True:raise ValueError('quality completeness mismatch')
            if quality.get('recorder_accepted_complete') is not True or quality.get('worker_error') is not None or quality.get('producer_done') is not True or quality.get('worker_exitcode')!=0 or quality.get('vision_forced_termination') is not False:raise ValueError('quality producer/recorder completeness mismatch')
            inputs=[r['payload'] for r in records if r['tag']=='INPUT']
            if not inputs or inputs[0]['kind']!='start' or inputs[-1]['kind']!='stop':raise ValueError('incomplete session lifecycle')
        return {'header':records[0]['payload'],'records':records,'manifest':manifest}
    except (ValueError,KeyError,TypeError,OSError) as cause:raise RecordingError(str(cause)) from cause


def replay_recording(path):
    loaded=load_recording(path);results={}
    inputs=[r['payload'] for r in loaded['records'] if r['tag']=='INPUT']
    if not inputs or inputs[0]['kind']!='start' or inputs[-1]['kind']!='stop':raise RecordingError('incomplete input lifecycle')
    for name in 'ABCD':
        offsets=Offsets(**loaded['header']['offsets']) if name=='D' else Offsets()
        trial=Trial(name,offsets=offsets)
        for row in inputs:
            kind=row['kind']
            if kind=='start':trial.start(row['stream_id'],row['epoch'],row['r'])
            elif kind=='observation':trial.observe(decode_input(row))
            elif kind=='tick':trial.tick(row['r'])
            elif kind=='error':trial.fail_validation(row['reason'])
            else:trial.stop(row['r'])
        results[name]=trial.result()
    return results
