import json
import hashlib
import pytest
from musicpower.music.hand_control import global_palm_y
from experiments.magc.live.codec import encode_observation, decode_input, validate_meta
from experiments.magc.live.recording import Recorder, load_recording, RecordingError, replay_recording
from experiments.magc.policies import Offsets
from test_magc_runtime import observation


def header():
    return dict(schema='MAGC_LIVE_TECHNICAL_V1',recording_id='local-1',participant_id=None,
                policy='C',offsets=dict(play=0.,stop=0.,instrument=0.,mode=0.),
                source_hashes={'test':'0'*64},config={'hand_mode':'ONE_HAND','audio':False},
                provenance='SIMULATED',raw_media=False)


def test_codec_preserves_exact_air_palm_inputs_without_raw_images():
    obs=observation(.08)
    for i,p in enumerate((0,5,9,13,17)): obs.hands.play.raw_landmarks[p,1]=.1+i*.12345
    row=encode_observation(obs)
    decoded=decode_input(row)
    assert global_palm_y(decoded.hands.play)==global_palm_y(obs.hands.play)
    assert decoded.prediction==obs.prediction
    assert set(row)=={'kind','stream_id','epoch','sequence','t','r','label','score','fingers','palm_y_samples'}
    assert decode_input(encode_observation(observation(.1,present=False))).hands.play is None


@pytest.mark.parametrize('change',['nan','overflow','clock','extra','palm','label'])
def test_codec_rejects_corrupt_records(change):
    row=encode_observation(observation(.1))
    if change=='nan':row['t']=float('nan')
    elif change=='overflow':row['r']=10**1000
    elif change=='clock':row['r']=.09
    elif change=='extra':row['video']='secret'
    elif change=='palm':row['palm_y_samples']=[.1]
    else:row['label']='WRONG'
    with pytest.raises(ValueError):decode_input(row)


def test_recognizer_timing_schema_is_ordered_and_finite():
    validate_meta(dict(recognizer_start=.1,recognizer_end=.12,available=.13,cpu_s=.01),.09,.14)
    with pytest.raises(ValueError):validate_meta(dict(recognizer_start=.1,recognizer_end=.12,available=.13,cpu_s=.01),.11,.14)


def test_recorder_round_trip_all_policies_and_no_invented_unknown(tmp_path):
    rec=Recorder(tmp_path/'r',header())
    rec.append('INPUT',{'kind':'start','stream_id':'s','epoch':0,'r':0})
    for t in [0,.04,.08,.12]:rec.append('INPUT',encode_observation(observation(t)))
    rec.append('INPUT',{'kind':'tick','r':.32})
    rec.append('INPUT',{'kind':'stop','r':.33})
    rec.close()
    loaded=load_recording(tmp_path/'r')
    assert len([r for r in loaded['records'] if r['tag']=='INPUT' and r['payload']['kind']=='observation'])==4
    results=replay_recording(tmp_path/'r')
    assert set(results)==set('ABCD')
    assert not any(r['notes'] for r in results.values())
    c,d=dict(results['C']),dict(results['D']);c.pop('policy');d.pop('policy');assert c==d


@pytest.mark.parametrize('fault',['truncate','reorder','hidden','manifest','crash'])
def test_tampered_or_incomplete_recording_is_rejected(tmp_path,fault):
    folder=tmp_path/'r';rec=Recorder(folder,header());rec.append('INPUT',{'kind':'start','stream_id':'s','epoch':0,'r':0});rec.append('INPUT',{'kind':'stop','r':.1});rec.close()
    p=folder/'events.jsonl';lines=p.read_bytes().splitlines(keepends=True)
    if fault=='truncate':p.write_bytes(b''.join(lines[:-1]))
    elif fault=='reorder':p.write_bytes(b''.join(reversed(lines)))
    elif fault=='hidden':p.write_bytes(b''.join(lines[1:]))
    elif fault=='manifest':
        m=json.loads((folder/'manifest.json').read_text());m['count']+=1;(folder/'manifest.json').write_text(json.dumps(m))
    else:(folder/'manifest.json').unlink()
    with pytest.raises(RecordingError):load_recording(folder)


def test_no_overwrite_and_media_are_explicitly_blocked(tmp_path):
    h=header();h['raw_media']=True
    with pytest.raises(ValueError):Recorder(tmp_path/'media',h)
    rec=Recorder(tmp_path/'r',header());rec.close()
    with pytest.raises(FileExistsError):Recorder(tmp_path/'r',header())


def test_auxiliary_hash_is_validated(tmp_path):
    rec=Recorder(tmp_path/'r',header());rec.close();p=tmp_path/'r'
    m=json.loads((p/'manifest.json').read_text());m['auxiliary']={'quality.json':'0'*64}
    (p/'quality.json').write_text('{}');(p/'manifest.json').write_text(json.dumps(m))
    with pytest.raises(RecordingError):load_recording(p)
