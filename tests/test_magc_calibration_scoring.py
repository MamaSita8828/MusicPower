import pytest
from experiments.magc.calibration.scoring import score_actions, objective, screen, empirical_p95, tie_key


def ep(family,onset=0,destination=None,epoch=0,episode_id='e'):
    return dict(episode_id=episode_id,family=family,onset=onset,destination=destination,epoch=epoch)


def action(family,r,destination=None,epoch=0):
    return dict(family=family,r=r,destination=destination,epoch=epoch)


def test_early_late_wrong_destination_epoch_and_repeats_are_fp_not_matches():
    episodes=[ep('INSTRUMENT',destination='VIOLIN')]
    outputs=[action('INSTRUMENT',-.01,'VIOLIN'),action('INSTRUMENT',.1,'FLUTE'),
             action('INSTRUMENT',.2,'VIOLIN',1),action('INSTRUMENT',.3,'VIOLIN'),
             action('INSTRUMENT',.4,'VIOLIN'),action('INSTRUMENT',.5,'VIOLIN')]
    result=score_actions(episodes,outputs)
    assert result['families']['INSTRUMENT']['tp']==1
    assert result['families']['INSTRUMENT']['fp']==5
    assert result['capped_latencies']==[.3]
    assert result['matches'][0]['output_index']==3


def test_matching_window_is_truncated_by_next_intent_and_upper_end_exclusive():
    result=score_actions([ep('PLAY'),ep('STOP',.2,episode_id='e2')],
                         [action('PLAY',.2),action('STOP',.7)])
    assert result['miss_rate']==1
    assert result['capped_latencies']==[.5,.5]


def test_objective_exact_weights_and_missing_latency_penalty():
    # PLAY miss (2), STOP miss (4), wrong extra INSTRUMENT FP (4): cost=10/N=5.
    result=score_actions([ep('PLAY'),ep('STOP',1,episode_id='e2')],[action('INSTRUMENT',.1,'VIOLIN')])
    assert objective(result)==pytest.approx(5.1)
    matched=score_actions([ep('PLAY')],[action('PLAY',.1)])
    assert objective(matched)==pytest.approx(.02)


def test_empirical_p95_is_inverse_cdf_not_interpolated():
    assert empirical_p95([0]*19+[.2])==0
    assert empirical_p95([0]*18+[.1,.2])==.1


def metrics(latency=.1,miss=0,tp=10,safe=True):
    return dict(miss_rate=miss,safety_ok=safe,families={f:dict(tp=tp,p95=latency) for f in ('PLAY','STOP','INSTRUMENT','MODE')})


def test_latency_miss_and_safety_screening_inclusive_boundaries():
    c=metrics(.1);d=metrics(.15,.05)
    assert screen(c,d)['passed']
    d['families']['STOP']['p95']=.1500001
    assert not screen(c,d)['passed']
    assert not screen(c,metrics(.1,.050001))['passed']
    assert not screen(c,metrics(.1,safe=False))['passed']


def test_insufficient_support_is_explicit_not_a_calibration_pass():
    result=screen(metrics(tp=9),metrics(tp=9))
    assert result['insufficient_families']==['PLAY','STOP','INSTRUMENT','MODE']
    assert not result['passed']


def test_tie_prefers_l1_then_zero_positive_negative_in_family_order():
    z=(0.,0.,0.,0.);p=(.01,0.,0.,0.);n=(-.01,0.,0.,0.)
    assert tie_key(1,z,z)<tie_key(1,p,(.02,0.,0.,0.))<tie_key(1,n,(-.02,0.,0.,0.))
    assert tie_key(0,n,(-.02,0.,0.,0.))<tie_key(1,z,z)


@pytest.mark.parametrize('origin',[0,100])
def test_translated_decimal_clock_boundaries_are_inclusive(origin):
    episodes=[];c=[];d=[]
    families=('PLAY','STOP','INSTRUMENT','MODE')
    for i in range(10):
        for k,f in enumerate(families):
            t=origin+i*4+k
            destination='VIOLIN' if f=='INSTRUMENT' else 'CONTINUOUS' if f=='MODE' else None
            episodes.append(ep(f,t,destination,episode_id=f'{i}-{f}'))
            c.append(action(f,t+.1,destination));d.append(action(f,t+.15,destination))
    result=screen(score_actions(episodes,c),score_actions(episodes,d))
    assert result['passed'],result


def test_decimal_relative_boundary_and_true_nextafter_excess():
    from math import nextafter,inf
    c=metrics(.12);d=metrics(.17)
    c['families']['STOP']['p95']=.1;d['families']['STOP']['p95']=.15
    assert screen(c,d)['passed']
    d['families']['STOP']['p95']=nextafter(.15,inf)
    assert not screen(c,d)['passed']


def test_exact_five_percentage_point_miss_increase_with_repeating_fractions():
    c=metrics(.1,tp=20);d=metrics(.1,tp=18)
    c.update(n_intended=120,miss_rate=40/120)
    d.update(n_intended=120,miss_rate=46/120)
    for f in c['families']: c['families'][f]['fn']=10
    for f,fn in zip(d['families'],[12,12,11,11]): d['families'][f]['fn']=fn
    assert screen(c,d)['passed']
    d['families']['PLAY']['fn']+=1;d['miss_rate']=47/120
    assert not screen(c,d)['passed']
