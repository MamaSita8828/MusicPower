"""Experimental envelopes only; immutable snapshots at the common ingress."""
from dataclasses import dataclass, replace

from musicpower.gesture.models import FingerState, FingerStates, GesturePrediction, GestureLabel
from musicpower.music.models import RoutedHands
from musicpower.vision.models import HandFrame
from .policies import effective, finite


@dataclass(frozen=True)
class Observation:
    stream_id: str
    epoch: int  # capture/start generation; safety epoch is independent
    sequence: int
    t: float
    r: float
    prediction: GesturePrediction
    hands: RoutedHands


def integer(value,name):
    if type(value) is not int or value<0: raise ValueError(f'invalid {name}')
    return value


def start_identity(stream_id,epoch):
    if type(stream_id) is not str or not stream_id: raise ValueError('invalid stream_id')
    integer(epoch,'epoch')


def validated_hand(hand,t):
    if hand is None: return None
    if type(hand) is not HandFrame: raise ValueError('invalid hand type')
    if finite(hand.timestamp_s,'hand time') != t: raise ValueError('hand time mismatch')
    copy=HandFrame(t,hand.handedness,hand.raw_landmarks,hand.normalized_landmarks,hand.wrist_position)
    for array in (copy.raw_landmarks,copy.normalized_landmarks,copy.wrist_position):
        array.setflags(write=False)
    return copy


class Ingress:
    def __init__(self,stream_id,epoch):
        start_identity(stream_id,epoch)
        self.identity=(stream_id,epoch)
        self.sequence=-1
        self.last_t=None
        self.last_r=None

    def accept(self,obs):
        if type(obs) is not Observation: raise ValueError('expected Observation')
        start_identity(obs.stream_id,obs.epoch)
        integer(obs.sequence,'sequence')
        if (obs.stream_id,obs.epoch)!=self.identity: return None,'OLD_STREAM_EPOCH'
        # Duplicates cannot replace an accepted endpoint, nor move evidence clocks.
        if obs.sequence<=self.sequence: return None,'OLD_SEQUENCE'
        t,r=finite(obs.t,'t'),finite(obs.r,'r')
        if not 0<=t<=r: raise ValueError('incoherent common clock origin')
        if self.last_t is not None and t<self.last_t: raise ValueError('decreasing t')
        if self.last_r is not None and r<self.last_r: raise ValueError('decreasing r')
        effective(obs.prediction)
        if type(obs.prediction.fingers) is not FingerStates or any(
            type(getattr(obs.prediction.fingers,n)) is not FingerState
            for n in ('index','middle','ring','pinky')
        ): raise ValueError('invalid finger states')
        if type(obs.hands) is not RoutedHands: raise ValueError('invalid RoutedHands')
        self.sequence=obs.sequence
        if r-t>.200: return None,'STALE'
        try:
            hands=RoutedHands(validated_hand(obs.hands.play,t),validated_hand(obs.hands.expression,t))
        except ValueError:
            hands=RoutedHands(None,None)  # observed invalid landmarks = no usable hand
        raw=obs.prediction
        if hands.play is None:
            raw=GesturePrediction(GestureLabel.UNKNOWN,0.,raw.fingers)
        self.last_t,self.last_r=t,r
        return replace(obs,t=t,r=r,prediction=raw,hands=hands),'ACCEPTED'
