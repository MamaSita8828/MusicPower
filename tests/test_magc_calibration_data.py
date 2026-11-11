"""Negative data boundaries, independently constructed complete recordings."""
import copy
import hashlib

import pytest

from experiments.magc.replay import canonical
from experiments.magc.calibration.data import validate_dataset, CalibrationError


def recording(name, split, *, y=.5, count=1):
    rows=[]; episodes=[]
    labels={'PLAY':'OPEN_PALM','STOP':'FIST','INSTRUMENT':'VICTORY','MODE':'INDEX_UP'}
    for i in range(count*4):
        family=list(labels)[i%4]; start=i*.5
        rows.append(dict(kind='start',stream_id=f'{name}-{i}',epoch=0,r=start))
        for j in range(25):
            t=round(start+j*.01,8)
            rows.append(dict(kind='observation',stream_id=f'{name}-{i}',epoch=0,sequence=j,
                             t=t,r=t,label=labels[family],score=1.,play_y=y))
        rows.append(dict(kind='stop',r=start+.25))
        episodes.append(dict(episode_id=f'{name}-e{i}',family=family,onset=start,epoch=i,
                             destination='VIOLIN' if family=='INSTRUMENT' else
                             'CONTINUOUS' if family=='MODE' else None))
    return dict(recording_id=name,parent_recording_ids=[f'root-{name}'],participant_id='p1',
                session_id='calibration-visit',block_id=name,split=split,
                source_sha256=hashlib.sha256(name.encode()).hexdigest(),events=rows,episodes=episodes)


def dataset(count=1):
    return dict(schema='MAGC_CALIBRATION_V1',participant_id='p1',seed=20261101,
                provenance='SYNTHETIC',recordings=[recording('a1','calibration-A',y=.45,count=count),
                recording('a2','calibration-A',y=.5,count=count),recording('b1','calibration-B',y=.55,count=count)])


def test_valid_independent_blocks_snapshot_cannot_be_changed_by_caller():
    raw=dataset(); validated=validate_dataset(raw)
    before=validated.recordings[0].events
    raw['recordings'][0]['events'][1]['score']=0
    assert validated.recordings[0].events==before
    assert len(validated.manifest['recordings'])==3


@pytest.mark.parametrize('field,value',[
    ('participant_id','p2'),('split','test-T1'),('split','test-T2'),
    ('split','development'),('source_sha256','wrong'),('recording_id',''),
])
def test_conflicting_recording_metadata_rejected(field,value):
    raw=dataset(); raw['recordings'][2][field]=value
    with pytest.raises(CalibrationError): validate_dataset(raw)


@pytest.mark.parametrize('change',['id','block','parent','source','content','renamed-shifted-content'])
def test_duplicate_and_parent_overlap_rejected(change):
    raw=dataset(); a,b=raw['recordings'][0],raw['recordings'][2]
    if change=='id': b['recording_id']=a['recording_id']
    elif change=='block': b['block_id']=a['block_id']
    elif change=='parent': b['parent_recording_ids']=a['parent_recording_ids']
    elif change=='source': b['source_sha256']=a['source_sha256']
    else:
        b['events']=copy.deepcopy(a['events'])
        if change=='renamed-shifted-content':
            for row in b['events']:
                row['r']+=10
                if 't' in row: row['t']+=10
                if 'stream_id' in row: row['stream_id']='renamed-'+row['stream_id']
            for ep in b['episodes']: ep['onset']+=10
    with pytest.raises(CalibrationError): validate_dataset(raw)


@pytest.mark.parametrize('field,value',[('t',float('nan')),('r',float('inf')),('t',10**1000),
    ('sequence',True),('score',True),('label','WRONG'),('play_y',2),('t',-.1)])
def test_corrupt_observation_never_silently_skipped(field,value):
    raw=dataset();raw['recordings'][2]['events'][1][field]=value
    with pytest.raises(CalibrationError): validate_dataset(raw)


@pytest.mark.parametrize('change',['family','destination','time','epoch','id','backward','late-corrupt'])
def test_invalid_annotation_or_clock_rejected(change):
    raw=dataset(); r=raw['recordings'][0]
    if change=='family': r['episodes'][0]['family']='NONE'
    elif change=='destination': r['episodes'][2]['destination']='DRUM'
    elif change=='time': r['episodes'][0]['onset']=float('nan')
    elif change=='epoch': r['episodes'][0]['epoch']=True
    elif change=='id': r['episodes'][1]['episode_id']=r['episodes'][0]['episode_id']
    elif change=='backward': r['events'][3]['r']=0
    else: r['events'].append(dict(kind='observation',r=r['events'][-1]['r']+.01,label='WRONG'))
    with pytest.raises(CalibrationError): validate_dataset(raw)


def test_test_split_is_rejected_without_reading_its_payload():
    raw=dataset();raw['recordings'][2]['split']='test-T1';raw['recordings'][2]['events']=object()
    with pytest.raises(CalibrationError,match='split'): validate_dataset(raw)


def test_entire_recording_partition_and_known_keys_required():
    for change in ('missing-block','unknown-field','duplicate-json-key'):
        raw=dataset()
        if change=='missing-block': raw['recordings'].pop(0)
        elif change=='unknown-field': raw['test_outcomes']={}
        else:
            from experiments.magc.calibration.data import load_dataset
            with pytest.raises(CalibrationError): load_dataset('{"schema":1,"schema":2}')
            continue
        with pytest.raises(CalibrationError): validate_dataset(raw)
