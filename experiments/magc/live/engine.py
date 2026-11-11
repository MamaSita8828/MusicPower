"""Single safety/state owner; no camera, backend creation or recorder IO here."""
import time
from ..runtime import Trial
from ..policies import Offsets
from .codec import decode_input, validate_meta
from .recording import RecordingError


class Engine:
    def __init__(self,policy,recorder,*,offsets=Offsets(),executor=None):
        self.trial=Trial(policy,offsets=offsets);self.recorder=recorder
        if executor is not None:self.trial.executor=executor
        self.cursors=[0,0,0];self.failed=False;self.closed=False
        self.stats={'invalid_observations':0,'stale_frames':0,'dropped_sequences':0,'duplicate_sequences':0,'late_after_stop':0}
        self.last_seq=None;self.last_t=None;self.first_t=None;self.intervals=[];self.cpu=[]

    def _write(self,tag,payload):
        try:self.recorder.append(tag,payload);return True
        except (RecordingError,ValueError) as cause:
            self.failed=True;self.recorder.abort(str(cause))
            if hasattr(self.trial.executor,'revoke'):self.trial.executor.revoke()
            self.trial.fail_validation('RECORDER_ERROR')
            if hasattr(self.trial.executor,'close'):self.trial.executor.close(self.trial.r)
            self.closed=True
            return False

    def _outputs(self,start_cpu):
        lists=[self.trial.log,self.trial.safety_log,self.trial.executor.log]
        payload={name:list(rows[self.cursors[i]:]) for i,(name,rows) in enumerate(zip(('policy','safety','dispatch'),lists))}
        self.cursors=[len(rows) for rows in lists]
        payload['actions']=[r['event'] for r in payload['policy'] if r.get('kind')=='POLICY' and r.get('event')]
        elapsed=(time.thread_time_ns()-start_cpu)/1e9;self.cpu.append(elapsed)
        self._write('OUTPUT',payload);self._write('TIMING',{'r':self.trial.r,'engine_thread_cpu_s':elapsed})

    def _input_error(self,reason,cpu):
        self.failed=True
        self._write('INPUT',{'kind':'error','r':self.trial.r,'reason':reason})
        if hasattr(self.trial.executor,'revoke'):self.trial.executor.revoke()
        self.trial.fail_validation(reason)
        if hasattr(self.trial.executor,'close'):self.trial.executor.close(self.trial.r)
        self._outputs(cpu)

    def start(self,stream_id,epoch,r):
        cpu=time.thread_time_ns();row={'kind':'start','stream_id':stream_id,'epoch':epoch,'r':r}
        try:decode_input(row)
        except (ValueError,TypeError,KeyError,OverflowError):
            self._input_error('INVALID_START',cpu);return
        self.trial.start(stream_id,epoch,r)
        if self._write('INPUT',row):self._outputs(cpu)

    def observe(self,row,meta=None):
        if self.closed:
            self.stats['late_after_stop']+=1;return
        cpu=time.thread_time_ns()
        try:
            if type(row) is not dict or row.get('kind')!='observation':raise ValueError('observation required')
            obs=decode_input(row)
            if obs.r<self.trial.r:raise ValueError('arrival decreased')
            if meta is not None:validate_meta(meta,obs.t,obs.r)
        except (ValueError,TypeError,KeyError,OverflowError) as cause:
            self.stats['invalid_observations']+=1
            reason=f'INVALID_OBSERVATION:{type(cause).__name__}'
            self._input_error(reason,cpu);return
        source_gap=None if self.last_t is None else obs.t-self.last_t
        dropped_before=0
        if self.last_seq is not None:
            if obs.sequence<=self.last_seq:self.stats['duplicate_sequences']+=1
            else:
                dropped_before=obs.sequence-self.last_seq-1
                self.stats['dropped_sequences']+=dropped_before
        if self.last_seq is None or obs.sequence>self.last_seq:
            self.last_seq=obs.sequence
            if self.first_t is None:self.first_t=obs.t
            if self.last_t is not None and obs.t>self.last_t:self.intervals.append(obs.t-self.last_t)
            self.last_t=obs.t
        if obs.r-obs.t>.2:self.stats['stale_frames']+=1
        if not self._write('INPUT',row):return
        if not self._write('TIMING',{'sequence':obs.sequence,'frame_age_s':obs.r-obs.t,
                                     'source_gap_s':source_gap,'dropped_before':dropped_before}):return
        if meta is not None and not self._write('TIMING',{'sequence':obs.sequence,'t':obs.t,'r':obs.r,**meta}):return
        self.trial.observe(obs);self._outputs(cpu)

    def tick(self,r):
        if self.closed:return
        cpu=time.thread_time_ns()
        if self.recorder.error:
            self._write('DIAGNOSTIC',{'reason':'RECORDER_IO_ERROR'});return
        row={'kind':'tick','r':r}
        try:decode_input(row)
        except (ValueError,TypeError,KeyError,OverflowError):
            self._input_error('INVALID_TICK',cpu);return
        if self._write('INPUT',row):self.trial.tick(r);self._outputs(cpu)

    def stop(self,r):
        if self.closed:return
        cpu=time.thread_time_ns();row={'kind':'stop','r':r}
        try:decode_input(row)
        except (ValueError,TypeError,KeyError,OverflowError):
            self._input_error('INVALID_STOP',cpu);r=self.trial.r;row={'kind':'stop','r':r}
        if hasattr(self.trial.executor,'revoke'):self.trial.executor.revoke()
        self.trial.stop(r)
        if hasattr(self.trial.executor,'close'):self.trial.executor.close(r)
        if self._write('INPUT',row):self._outputs(cpu)
        self.closed=True

    def quality(self):
        span=0. if self.first_t is None or self.last_t is None else self.last_t-self.first_t
        return {**self.stats,'observed_fps':len(self.intervals)/span if span>0 else None,
                'frame_intervals_s':self.intervals,'engine_thread_cpu_s':self.cpu,
                'safety_interventions':len(self.trial.safety_log),
                'dispatch_failures':sum(r['status'] not in ('VIRTUAL_ACCEPTED','HARDWARE_DISPATCHED') for r in self.trial.executor.log),
                'recorder_accepted_complete':self.recorder.closed and not self.recorder.invalid and not self.recorder.error,
                'hardware_latency':'UNMEASURED'}
