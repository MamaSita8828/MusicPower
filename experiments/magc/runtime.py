"""AIR-only replay trial, common safety shell and unchanged production renderer."""
from musicpower.gesture.models import GestureLabel as L, GestureEvent, GestureEventType as E, GestureUpdate
from musicpower.music.controller import AirInstrumentController
from musicpower.music.models import (
    MusicControllerConfig, HandMode, RoutedHands, MusicCommand as Cmd, MusicCommandType as K,
)
from .contracts import Ingress, start_identity
from .executor import VirtualExecutor, command_dict
from .policies import Policy, Offsets, finite


class Safety:
    """Arrival-clock watchdog. No camera calls, no fabricated gesture observations."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.heartbeat=None
        self.progress=None
        self.missing=None

    def frame(self,obs):
        if self.progress is None or obs.t>self.progress:
            self.progress,self.heartbeat=obs.t,obs.r
        if obs.hands.play is not None: self.missing=None
        elif self.missing is None: self.missing=obs.r

    def due(self,r):
        deadlines=[]
        if self.heartbeat is not None: deadlines.append((self.heartbeat+.200,'SENSOR_TIMEOUT'))
        if self.missing is not None: deadlines.append((self.missing+.180,'HAND_LOSS_TIMEOUT'))
        if not deadlines: return None
        deadline,reason=min(deadlines)
        return (reason,deadline) if r>=deadline else None


class Trial:
    def __init__(self,name,*,offsets=Offsets()):
        self.policy=Policy(name,offsets=offsets)
        self.executor=VirtualExecutor()
        self.safety=Safety()
        self.epoch=0
        self.terminal=True
        self.ingress=None
        self.controller=None
        self.state=None
        self.r=0.
        self.log=[]
        self.safety_log=[]
        self.starts=set()
        self.serial=0
        self.last_raw=None
        self.errors=[]

    def _identity(self,prefix):
        self.serial+=1
        return f'{prefix}:{self.epoch}:{self.serial}'

    def start(self,stream_id,epoch,r):
        start_identity(stream_id,epoch)
        r=finite(r,'start arrival')
        if r<self.r or r<0: raise ValueError('start clock decreased')
        if (stream_id,epoch) in self.starts: raise ValueError('start generation reused')
        if self.controller is not None and not self.terminal: self.stop(r)
        self.starts.add((stream_id,epoch))
        self.ingress=Ingress(stream_id,epoch)
        self.safety.reset()
        self.policy.reset()
        self.controller=AirInstrumentController(MusicControllerConfig(hand_mode=HandMode.ONE_HAND))
        bootstrap=self.controller.bootstrap()
        self.state=bootstrap.state
        self.terminal=False
        self.r=r
        self.dispatch(bootstrap.commands,self.epoch,r,self._identity('bootstrap'),mode=self.state.pitch_mode)
        self.log.append({'kind':'START','stream_id':stream_id,'capture_epoch':epoch,'r':r,'epoch':self.epoch})

    def tick(self,r):
        try:
            r=finite(r,'tick arrival')
            if r<self.r: raise ValueError('arrival clock decreased')
        except ValueError as cause:
            self._trip('VALIDATION_ERROR',self.r,terminal=True,error=str(cause))
            return
        self.r=r
        if not self.terminal:
            due=self.safety.due(r)
            if due: self._trip(due[0],r,deadline=due[1])

    def observe(self,obs):
        try:
            arrival=finite(obs.r,'arrival')
            if arrival<0: raise ValueError('negative arrival')
        except (ValueError,AttributeError) as cause:
            self._trip('VALIDATION_ERROR',self.r,terminal=True,error=str(cause))
            return
        self.tick(arrival)  # deadline always precedes a frame at the same r
        if self.terminal: return
        try:
            obs,reason=self.ingress.accept(obs)
        except (ValueError,TypeError,AttributeError) as cause:
            self._trip('VALIDATION_ERROR',self.r,terminal=True,error=str(cause))
            return
        if obs is None:
            self.log.append({'kind':'INGRESS_DROP','r':self.r,'reason':reason,'epoch':self.epoch})
            return
        self.safety.frame(obs)
        self.last_raw=obs.prediction
        try:
            before=self.policy.stable
            update=self.policy.update(obs.prediction,obs.t,playing=self.state.is_playing)
            planned=self.controller.update(timestamp_s=obs.t,hands=obs.hands,gesture=update)
            self.log.append({'kind':'POLICY','policy_version':'MAGC-R0-PROPOSAL-1',
                'stream_id':obs.stream_id,'sequence':obs.sequence,'capture_epoch':obs.epoch,
                'epoch':self.epoch,'t':obs.t,'r':obs.r,'s_before':before.value,
                'raw_label':obs.prediction.label.value,'score':obs.prediction.score,
                'play_present':obs.hands.play is not None,
                'context_before':{'is_playing':self.state.is_playing,
                    'active_note':self.state.active_note,'instrument':self.state.instrument.value,
                    'pitch_mode':self.state.pitch_mode.value},
                's_after':update.stable_label.value,'event':None if update.event is None else {
                    'type':update.event.type.value,'timestamp_s':update.event.timestamp_s,
                    'previous':update.event.previous.value,'current':update.event.current.value},
                'audit':dict(self.policy.audit)})
            ok=self.dispatch(planned.commands,self.epoch,obs.r,self._identity(f'frame-{obs.sequence}'),
                             mode=planned.state.pitch_mode,allow_on=obs.hands.play is not None)
            if ok: self.state=planned.state
        except (ValueError,RuntimeError) as cause:
            self._trip('RUNTIME_ERROR',self.r,terminal=True,error=str(cause))

    def dispatch(self,commands,epoch,r,identity,*,mode=None,allow_on=True):
        """Arbiter boundary: even queued old batches cannot bypass terminal/epoch guards."""
        if not self.terminal: self.tick(r)
        if self.terminal or type(epoch) is not int or epoch!=self.epoch:
            self.log.append({'kind':'SUPPRESSED','epoch':epoch,'r':self.r,'reason':'TERMINAL_OR_OLD_EPOCH',
                             'commands':[command_dict(c) for c in commands if type(c) is Cmd]})
            return False
        if not self.executor.execute(commands,epoch,r,identity,mode=mode,allow_on=allow_on):
            self._trip('DISPATCH_ERROR',self.r,terminal=True)
            return False
        return True

    def _trip(self,reason,r,*,deadline=None,terminal=False,error=None):
        if self.terminal: return
        self.terminal=True  # revoke before any cleanup dispatch
        commands=[Cmd(K.NOTE_OFF,n,channel=ch) for ch,n in sorted(self.executor.notes)]
        commands.extend((Cmd(K.ALL_NOTES_OFF),Cmd(K.PITCH_BEND,8192)))
        ok=self.executor.execute(tuple(commands),self.epoch,r,self._identity('cleanup'),allow_on=False)
        self.safety_log.append({'reason':reason,'r':r,'deadline':deadline,'epoch':self.epoch,
            'cleanup_accepted':ok,'indeterminate':self.executor.indeterminate or not ok,
            'dispatch_budget_exceeded':deadline is not None and r>deadline+.030,'error':error})
        old_state=self.state
        last_t=self.ingress.last_t
        self.state=self.controller.shutdown().state  # clears mapper, note, smoothers
        self.policy.reset()
        self.safety.reset()
        self.epoch+=1
        self.executor.epoch=self.epoch
        if terminal or not ok: return
        # Rebuild through public controller APIs, retaining persistent musical context.
        # A silent priming toggle followed by UNKNOWN closes the mapper gate; it
        # never enters the virtual execution log as an intended user action.
        self.controller=AirInstrumentController(MusicControllerConfig(
            hand_mode=HandMode.ONE_HAND,initial_instrument=old_state.instrument))
        initial=self.controller.bootstrap()
        self.state=initial.state
        if self.state.pitch_mode is not old_state.pitch_mode:
            t=0. if last_t is None else last_t
            raw=self.last_raw
            toggle=GestureUpdate(t,raw,L.INDEX_UP,GestureEvent(E.ENTER,t,L.UNKNOWN,L.INDEX_UP))
            self.controller.update(timestamp_s=t,hands=RoutedHands(None,None),gesture=toggle)
            release=GestureUpdate(t,raw,L.UNKNOWN,GestureEvent(E.EXIT,t,L.INDEX_UP,L.UNKNOWN))
            self.state=self.controller.update(timestamp_s=t,hands=RoutedHands(None,None),gesture=release).state
        self.terminal=False

    def fail_validation(self,error):
        self.errors.append({'r':self.r,'reason':str(error)})
        self._trip('VALIDATION_ERROR',self.r,terminal=True,error=str(error))

    def stop(self,r,*,reason='MANUAL_SESSION_STOP'):
        if self.terminal: return
        self.tick(r)
        if not self.terminal: self._trip(reason,self.r,terminal=True)

    def result(self):
        return {'policy':self.policy.name,'events':self.log,'safety':self.safety_log,
                'dispatch':self.executor.log,'terminal':self.terminal,
                'errors':self.errors,
                'notes':[list(n) for n in sorted(self.executor.notes)],
                'indeterminate':self.executor.indeterminate}
