"""Minimal lossless input projection for cached prediction + ONE_HAND AIR replay."""
import numpy as np
from musicpower.gesture.models import GesturePrediction, GestureLabel, FingerStates, FingerState
from musicpower.music.models import RoutedHands
from musicpower.vision.models import HandFrame, normalize_landmarks
from musicpower.vision.topology import PALM_POINTS
from ..contracts import Observation, integer, start_identity
from ..policies import finite, effective


def encode_observation(obs):
    row={'kind':'observation','stream_id':obs.stream_id,'epoch':obs.epoch,'sequence':obs.sequence,
         't':obs.t,'r':obs.r,'label':obs.prediction.label.value,'score':obs.prediction.score,
         'fingers':[getattr(obs.prediction.fingers,k).value for k in ('index','middle','ring','pinky')],
         'palm_y_samples':None if obs.hands.play is None else
             [float(obs.hands.play.raw_landmarks[i,1]) for i in PALM_POINTS]}
    decode_input(row)
    return row


def decode_input(row):
    if type(row) is not dict:raise ValueError('input must be object')
    kind=row.get('kind')
    expected={'start':{'kind','stream_id','epoch','r'},'tick':{'kind','r'},
              'stop':{'kind','r'},'error':{'kind','r','reason'},
              'observation':{'kind','stream_id','epoch','sequence','t','r','label','score','fingers','palm_y_samples'}}
    if kind not in expected or set(row)!=expected[kind]:raise ValueError('invalid input fields')
    r=finite(row['r'],'arrival')
    if r<0:raise ValueError('negative arrival')
    if kind in ('start','observation'):start_identity(row['stream_id'],row['epoch'])
    if kind=='error' and (type(row['reason']) is not str or not row['reason']):raise ValueError('invalid error')
    if kind!='observation':return row
    t=finite(row['t'],'observation')
    if not 0<=t<=r:raise ValueError('incoherent clocks')
    integer(row['sequence'],'sequence')
    if type(row['fingers']) is not list or len(row['fingers'])!=4:raise ValueError('invalid fingers')
    prediction=GesturePrediction(GestureLabel(row['label']),row['score'],FingerStates(*(FingerState(v) for v in row['fingers'])))
    effective(prediction)
    samples=row['palm_y_samples'];hand=None
    if samples is not None:
        if type(samples) is not list or len(samples)!=5:raise ValueError('five palm samples required')
        raw=np.zeros((21,3),dtype=np.float32);raw[9,0]=.1
        for index,value in zip(PALM_POINTS,samples):
            value=finite(value,'palm sample')
            if abs(value)>np.finfo(np.float32).max:raise ValueError('sample outside float32')
            raw[index,1]=value
        hand=HandFrame(t,'Right',raw,normalize_landmarks(raw),raw[0])
    return Observation(row['stream_id'],row['epoch'],row['sequence'],t,r,prediction,RoutedHands(hand,None))


def validate_meta(meta,t,r):
    if type(meta) is not dict or set(meta)!={'recognizer_start','recognizer_end','available','cpu_s'}:
        raise ValueError('invalid recognizer timing fields')
    start,end,available,cpu=(finite(meta[k],k) for k in ('recognizer_start','recognizer_end','available','cpu_s'))
    if not t<=start<=end<=available<=r or cpu<0:raise ValueError('incoherent recognizer timing')
