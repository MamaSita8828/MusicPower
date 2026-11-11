"""Causal confirmation only. Observation time is never replaced by replay CPU time."""
from dataclasses import dataclass
from math import isfinite
from numbers import Real

from musicpower.gesture.models import (
    GestureLabel as L, GesturePrediction, GestureUpdate, GestureEvent,
    GestureEventType as E,
)
from musicpower.gesture.stabilizer import GestureStabilizer

FAMILIES = {L.OPEN_PALM:'PLAY', L.FIST:'STOP', L.VICTORY:'INSTRUMENT', L.INDEX_UP:'MODE'}
PARAMS = {
    'PLAY':(.080,.040,.060,0.,.060,.180),
    'STOP':(.040,.020,.020,0.,.030,.080),
    'INSTRUMENT':(.160,.050,.060,.030,.120,.300),
    'MODE':(.160,.050,.060,.030,.120,.300),
    'NONE':(.120,.040,.040,0.,.080,.220),
}


def finite(value, name):
    if isinstance(value,bool) or not isinstance(value,Real):
        raise ValueError(f'{name} must be finite real')
    try:
        result=float(value)
        if not isfinite(result): raise ValueError('nonfinite')
    except (OverflowError,ValueError,TypeError) as cause:
        raise ValueError(f'{name} must be finite real') from cause
    return result


def effective(raw):
    if type(raw) is not GesturePrediction or type(raw.label) is not L:
        raise ValueError('invalid prediction/label')
    score=finite(raw.score,'score')
    if not 0 <= score <= 1: raise ValueError('score out of range')
    return raw.label if raw.score >= .50 else L.UNKNOWN


@dataclass(frozen=True)
class Offsets:
    """Pre-frozen calibration output, never learned from replay/test inputs."""
    play: float=0.
    stop: float=0.
    instrument: float=0.
    mode: float=0.

    def __post_init__(self):
        for name in ('play','stop','instrument','mode'):
            if abs(finite(getattr(self,name),name)) > .020:
                raise ValueError('personal offset exceeds .020 seconds')

    def get(self, family):
        return 0. if family=='NONE' else getattr(self,family.lower())


def threshold(family,S,Q,playing,offset):
    b,a,beta,g,low,high=PARAMS[family]
    return min(high,max(low,b+offset+a*(1-S)+beta*(1-Q)+g*bool(playing)))


def transition(previous,current,t):
    if previous is current: return None
    kind=E.ENTER if previous is L.UNKNOWN else E.EXIT if current is L.UNKNOWN else E.CHANGE
    return GestureEvent(kind,t,previous,current)


class Policy:
    def __init__(self,name,*,offsets=Offsets(),families=None):
        if name not in ('A','B','C','D'): raise ValueError('unknown policy')
        if type(offsets) is not Offsets: raise ValueError('expected frozen Offsets')
        if name!='D' and offsets!=Offsets(): raise ValueError('offsets require D')
        self.name=name
        self.offsets=offsets
        self.families=dict(FAMILIES if families is None else families)
        if any(type(k) is not L or v not in PARAMS for k,v in self.families.items()):
            raise ValueError('invalid action family mapping')
        self.core=GestureStabilizer() if name=='B' else None
        self.reset()

    def reset(self):
        if self.core is not None: self.core.reset()
        self.stable=L.UNKNOWN
        self.last_t=None
        self.last_g=L.UNKNOWN
        self.last_q=0.
        self.history=[]
        self.candidate=None
        self.start=None
        self.count=0
        self.integral=0.
        self.audit={}

    def update(self,raw,t,*,playing=False):
        t=finite(t,'observation time')
        g=effective(raw)
        if self.last_t is not None and t < self.last_t:
            raise ValueError('observation time decreased')
        if self.core is not None:
            result=self.core.update(raw,t)
            self.stable=result.stable_label
            self.last_t=t
            self.audit={'decision_reason':'FROZEN_CORE'}
            return result
        before=self.stable
        q=max(0.,min(1.,2*raw.score-1)) if g is not L.UNKNOWN else 0.
        if self.name=='A':
            self.stable=g
            self.last_t=t
            self.audit={'decision_reason':'RAW'}
            return GestureUpdate(t,raw,g,transition(before,g,t))
        dt=0. if self.last_t is None else t-self.last_t
        gap=dt > .100
        if gap:
            self.history=[]
            self.candidate=None
            self.start=None
            self.count=0
            self.integral=0.
        elif dt>0:
            self.history.append((self.last_t,t,self.last_g))
        self.history=[(max(a,t-.200),b,label) for a,b,label in self.history if b>t-.200]
        S=Q=0.
        tau=None
        family=self.families.get(g,'NONE')
        offset=self.offsets.get(family) if self.name=='D' else 0.
        reason='HOLD'
        event=None
        if g is self.stable:
            self.candidate=None
            self.start=None
            self.count=0
            self.integral=0.
        else:
            changed=g is not self.candidate
            if changed:
                self.candidate=g
                self.start=t
                self.count=1
                self.integral=0.
            elif dt>0:
                self.count+=1
                self.integral+=dt*min(self.last_q,q)
            duration=t-self.start
            Q=q if duration==0 else self.integral/duration
            total=sum(b-a for a,b,_ in self.history)
            S=0. if total==0 else sum(b-a for a,b,label in self.history if label is g)/total
            # Clamp tiny accumulated rounding error; never add deadline tolerance.
            S=max(0.,min(1.,S))
            Q=max(0.,min(1.,Q))
            tau=.180 if g is L.UNKNOWN else threshold(family,S,Q,playing,offset)
            ready=(not changed and t>self.start and
                   (t>=self.start+.180 if g is L.UNKNOWN else
                    self.count>=3 and duration>=tau))
            reason='CONFIRMED' if ready else 'GAP_RESET' if gap else 'PENDING'
            # Capture pre-clear candidate state so a decision can be recomputed.
            self.audit={'candidate':g.value,'candidate_start':self.start,
                        'distinct_times':self.count,'S':S,'Q':Q,'tau_s':tau,
                        'action_family':family,'personal_offset':offset,
                        'context_penalty':PARAMS[family][3]*bool(playing),
                        'decision_reason':reason}
            if ready:
                self.stable=g
                event=transition(before,g,t)
                self.candidate=None
                self.start=None
                self.count=0
                self.integral=0.
        if reason=='HOLD':
            self.audit={'candidate':None,'candidate_start':None,'distinct_times':0,
                        'S':0.,'Q':0.,'tau_s':None,'action_family':family,
                        'personal_offset':offset,'context_penalty':0.,'decision_reason':'HOLD'}
        self.last_t,self.last_g,self.last_q=t,g,q
        return GestureUpdate(t,raw,self.stable,event)
