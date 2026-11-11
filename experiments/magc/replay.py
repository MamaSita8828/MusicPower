"""Replay synthetic JSON fixtures through the same Observation ingress. No devices."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from musicpower.gesture.models import GestureLabel, GesturePrediction, FingerStates, FingerState
from musicpower.music.models import RoutedHands
from musicpower.vision.models import HandFrame, normalize_landmarks
from .contracts import Observation
from .policies import Offsets, finite
from .runtime import Trial


def canonical(value):
    return (json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode('utf-8')


def load_fixture(path):
    document=json.loads(Path(path).read_text(encoding='utf-8'))
    if document['schema']!='MAGC_SYNTHETIC_V1' or type(document['events']) is not list:
        raise ValueError('unsupported fixture schema')
    return document['events']


def decode(row):
    allowed={'kind','stream_id','epoch','sequence','t','r','label','score','play_y','fingers'}
    if set(row)-allowed: raise ValueError('unrecognized observation field')
    t=finite(row['t'],'observation time')
    y=row['play_y']
    hand=None
    if y is not None:
        y=finite(y,'synthetic palm_y')
        if not 0<=y<=1: raise ValueError('palm_y outside image')
        raw=np.zeros((21,3),dtype=np.float32)
        raw[:,1]=y
        raw[9,0]=.1
        hand=HandFrame(t,'Right',raw,normalize_landmarks(raw),raw[0])
    fingers=FingerStates(*(FingerState(v) for v in row.get('fingers',['AMBIGUOUS']*4)))
    return Observation(row['stream_id'],row['epoch'],row['sequence'],t,row['r'],
                       GesturePrediction(GestureLabel(row['label']),row['score'],fingers),
                       RoutedHands(hand,None))


def run_all(rows,*,offsets=Offsets()):
    rows=tuple(rows)
    results={}
    for name in 'ABCD':
        trial=Trial(name,offsets=offsets if name=='D' else Offsets())
        for row in rows:
            try:
                kind=row['kind']
                if kind=='start': trial.start(row['stream_id'],row['epoch'],row['r'])
                elif kind=='observation': trial.observe(decode(row))
                elif kind=='tick': trial.tick(row['r'])
                elif kind=='stop': trial.stop(row['r'])
                elif kind in ('mode','profile'): trial.stop(row['r'],reason=kind.upper()+'_CHANGE')
                else: raise ValueError('unknown replay row kind')
            except (ValueError,TypeError,KeyError,OverflowError) as cause:
                trial.fail_validation(cause)
        if not trial.terminal:
            # Explicit end-of-replay cleanup, not extrapolated gesture evidence.
            trial.stop(trial.r,reason='END_OF_REPLAY')
        results[name]=trial.result()
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fixture',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    rows=load_fixture(args.fixture)
    results=run_all(rows)
    args.output.mkdir(parents=True,exist_ok=True)
    summary={'schema':'MAGC_REPLAY_RESULT_V1','input_sha256':hashlib.sha256(args.fixture.read_bytes()).hexdigest(),
             'execution':'VIRTUAL_ONLY','policies':{}}
    for name,result in results.items():
        data=canonical(result)
        (args.output/f'{name}.json').write_bytes(data)
        summary['policies'][name]={'sha256':hashlib.sha256(data).hexdigest(),
            'events':sum(r['kind']=='POLICY' and r['event'] is not None for r in result['events']),
            'safety_interventions':len(result['safety']),
            'unresolved_notes':len(result['notes']),'indeterminate':result['indeterminate']}
    (args.output/'summary.json').write_bytes(canonical(summary))
    print(json.dumps(summary,sort_keys=True))
    return 2 if any(r['errors'] or any(s['reason'] in ('VALIDATION_ERROR','RUNTIME_ERROR','DISPATCH_ERROR')
                                     or s['dispatch_budget_exceeded'] or not s['cleanup_accepted']
                                     for s in r['safety']) for r in results.values()) else 0


if __name__=='__main__':
    raise SystemExit(main())
