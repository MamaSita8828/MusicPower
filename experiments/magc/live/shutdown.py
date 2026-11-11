"""Bounded worker supervision: classify terminal messages before recorder writes."""
from queue import Empty
import time

# Covers the owning camera adapter's .5+2.0 bounded waits plus 1.5 s for
# current work/tracker/IPC exit. Native calls themselves have no safe cancel API.
SHUTDOWN_BUDGET_S=4.0
DRAIN_GRACE_S=.1
REAP_BUDGET_S=1.0


class WorkerShutdown:
    def __init__(self,process,data,control,stop,*,clock=time.monotonic):
        self.process=process;self.data=data;self.control=control;self.stop=stop;self.clock=clock
        self.requested=False;self.done=False;self.errors=[];self.terminal_events=[]
        self.last_phase='STARTUP';self.phases=set();self.guard=None
        self.timed_out=False;self.forced=False;self.force_requested=False;self.audit_failed=False;self.queue_errors=[]
        self.post_stop_messages=0;self.timeout_phase=None;self._result=None

    def classify(self,message):
        if type(message) is not dict:
            self.errors.append('INVALID_WORKER_MESSAGE');return
        kind=message.get('kind')
        if kind=='STAGE':
            phase=message.get('phase')
            if type(phase) is not str or len(phase)>128:self.errors.append('INVALID_WORKER_PHASE');return
            self.last_phase=phase;self.phases.add(phase)
        elif kind=='NO_AUDIO':self.guard=message.get('receipt')
        elif kind=='DONE':
            if self.done:self.errors.append('DUPLICATE_DONE')
            self.done=True;self.last_phase='IPC_FLUSH_OR_PROCESS_EXIT'
            self.terminal_events.append(dict(message))
            if message.get('outcome','NORMAL_DONE')!='NORMAL_DONE':self.errors.append('DONE_REPORTS_WORKER_ERROR')
        elif kind=='ERROR':
            self.errors.append(str(message.get('reason','WORKER_ERROR')))
            self.terminal_events.append(dict(message))
        elif kind not in ('READY','OBSERVATION','INVALID_LANDMARKS'):
            self.errors.append('UNKNOWN_WORKER_MESSAGE')

    def messages(self,queue,limit=64):
        for _ in range(limit):
            try:message=queue.get_nowait()
            except Empty:return
            except (EOFError,OSError,ValueError) as cause:
                self.queue_errors.append(type(cause).__name__);return
            yield message

    def request_stop(self):
        if not self.requested:
            self.requested=True;self.stop.set()

    def drain(self,audit):
        count=0
        for queue in (self.control,self.data):
            for message in self.messages(queue):
                self.classify(message)  # independent of recorder state/result
                count+=1;self.post_stop_messages+=1
                try:
                    if audit(message) is False:self.audit_failed=True
                except Exception:self.audit_failed=True
        return count

    def finish(self,audit):
        if self._result is not None:return self._result
        self.request_stop();start=self.clock();deadline=start+SHUTDOWN_BUDGET_S
        exited_at=None
        while True:
            self.drain(audit)
            alive=self.process.is_alive() if self.process.pid is not None else False
            now=self.clock()
            if not alive:
                if exited_at is None:exited_at=now
                # Allow feeder visibility/exit races; one immediate Empty is not EOF.
                if now-exited_at>=DRAIN_GRACE_S:
                    if not self.done and not self.errors and self.process.exitcode==0:
                        self.timed_out=True;self.timeout_phase='WAITING_FOR_TERMINAL_EVENT'
                    break
                time.sleep(.001)
                continue
            if now>=deadline:
                self.timed_out=True;self.timeout_phase=self.last_phase
                break
            if alive:self.process.join(min(.01,max(0.,deadline-now)))
            else:time.sleep(.001)
        if self.process.pid is not None and self.process.is_alive():
            self.force_requested=True
            self.drain(audit)  # queued DONE/ERROR before termination remain visible
            try:self.process.terminate();self.forced=True
            except OSError as cause:self.errors.append('TERMINATE_FAILED: '+str(cause))
            end=self.clock()+REAP_BUDGET_S
            while self.process.is_alive() and self.clock()<end:
                self.drain(audit);self.process.join(.01)
            if self.process.is_alive() and hasattr(self.process,'kill'):
                try:self.process.kill();self.forced=True;self.process.join(.2)
                except OSError as cause:self.errors.append('KILL_FAILED: '+str(cause))
        # Bounded post-exit visibility window, also on forced path. Never abort the
        # recorder before classification, and never stop draining on append error.
        end=self.clock()+DRAIN_GRACE_S
        while self.clock()<end:
            self.drain(audit);time.sleep(.002)
        self.drain(audit)
        alive=self.process.is_alive() if self.process.pid is not None else False
        exitcode=self.process.exitcode if self.process.pid is not None else None
        if self.forced:outcome='FORCED_TERMINATION'
        elif self.timed_out:outcome='SHUTDOWN_TIMEOUT'
        elif self.errors or self.queue_errors or self.audit_failed or exitcode!=0 or not self.done:outcome='WORKER_ERROR'
        else:outcome='NORMAL_DONE'
        self._result={'schema':'MAGC_WORKER_SHUTDOWN_V2','outcome':outcome,
            'stop_requested':self.requested,'producer_done':self.done,'errors':list(self.errors),
            'terminal_events':list(self.terminal_events),'last_phase':self.last_phase,
            'phases_seen':sorted(self.phases),'timed_out':self.timed_out,'timeout_phase':self.timeout_phase,
            'forced_termination':self.forced,'force_requested':self.force_requested,'unreaped':alive,'exitcode':exitcode,
            'queue_errors':list(self.queue_errors),'audit_failed':self.audit_failed,
            'post_stop_messages':self.post_stop_messages,'elapsed_s':self.clock()-start,
            'budget_s':SHUTDOWN_BUDGET_S,'worker_no_audio':self.guard,
            'drain_grace_s':DRAIN_GRACE_S,
            'transitions':['STOP_REQUESTED']+(['SHUTDOWN_TIMEOUT'] if self.timed_out else [])+
                (['FORCED_TERMINATION'] if self.forced else [])+[outcome]}
        return self._result
