"""Literal R0 examples and independent temporal calculations; no hardware."""
from math import inf, nextafter
import random

import pytest

from musicpower.gesture.models import (
    FingerState, FingerStates, GestureLabel as L, GesturePrediction,
)
from musicpower.gesture.stabilizer import GestureStabilizer
from experiments.magc.policies import Policy, Offsets, threshold


def pred(label=L.OPEN_PALM, score=1.):
    return GesturePrediction(label, score, FingerStates(*(FingerState.AMBIGUOUS,)*4))


def test_play_literal_three_points_and_hold():
    p = Policy('C')
    assert p.update(pred(), 0).event is None
    assert p.update(pred(), .04).event is None
    u = p.update(pred(), .08)
    assert (u.event.type.value, u.event.timestamp_s, u.stable_label) == ('ENTER', .08, L.OPEN_PALM)
    assert p.audit['S'] == p.audit['Q'] == 1
    assert p.audit['tau_s'] == .08
    assert p.update(pred(), .12).event is None


def test_stop_literal_and_sampling_cost():
    for times, expected in [([0,.02,.04], .04), ([0,1/30,2/30], 2/30)]:
        p=Policy('C')
        for t in times[:-1]:
            assert p.update(pred(L.FIST),t).event is None
        assert p.update(pred(L.FIST),times[-1]).event.timestamp_s == expected


@pytest.mark.parametrize('label',[L.VICTORY,L.INDEX_UP])
@pytest.mark.parametrize('playing,expected',[(False,.16),(True,.20)])
def test_switch_context_penalty(label,playing,expected):
    p=Policy('C')
    events=[p.update(pred(label), i*.04, playing=playing).event for i in range(7)]
    assert [e.timestamp_s for e in events if e] == [expected]


def test_score_cutoff_and_quality_do_not_remove_point_guard():
    p=Policy('C')
    for t in [0,.04,.08]:
        assert p.update(pred(score=nextafter(.5,-inf)),t).stable_label is L.UNKNOWN
    p=Policy('C')
    assert p.update(pred(score=.5),0).event is None
    assert p.update(pred(score=.5),.1).event is None
    assert p.update(pred(score=.5),.15).event is not None
    p=Policy('C')
    p.update(pred(),0)
    assert p.update(pred(),.08).event is None


def test_time_weighted_agreement_and_conservative_quality():
    p=Policy('C')
    p.update(pred(L.UNKNOWN,0),0)
    p.update(pred(score=.75),.04)
    p.update(pred(score=1),.08)
    p.update(pred(score=.75),.12)
    # .08/.12 history agrees; both .04 intervals use min(.5,1)=.5.
    assert p.audit['S'] == pytest.approx(2/3)
    assert p.audit['Q'] == pytest.approx(.5)
    assert p.audit['tau_s'] == pytest.approx(.08+.04/3+.03)


def test_equal_times_replace_endpoint_without_duration_or_rewriting():
    p=Policy('C')
    p.update(pred(score=.75),0)
    p.update(pred(score=1),.04)
    p.update(pred(score=.5),.04)
    p.update(pred(score=1),.08)
    assert p.audit['distinct_times'] == 3
    assert p.audit['Q'] == pytest.approx(.25)
    assert p.update(pred(L.FIST),.08).event is None
    assert p.audit['distinct_times'] == 1
    assert p.update(pred(L.FIST),.08).event is None
    assert p.audit['distinct_times'] == 1


@pytest.mark.parametrize('gap,confirmed',[(.1,True),(nextafter(.1,inf),False)])
def test_gap_boundary(gap,confirmed):
    p=Policy('C')
    p.update(pred(),0)
    p.update(pred(),.02)
    # Exact gap evaluated from zero avoids subtraction ambiguity.
    p=Policy('C')
    p.update(pred(),-.02)
    p.update(pred(),0)
    u=p.update(pred(),gap)
    assert (u.event is not None) == confirmed


def test_interleaving_cannot_borrow_candidate_time():
    p=Policy('C')
    for label,t in [(L.VICTORY,0),(L.VICTORY,.08),(L.INDEX_UP,.12),
                    (L.UNKNOWN,.16),(L.VICTORY,.20),(L.VICTORY,.28)]:
        assert p.update(pred(label),t).event is None
    assert p.update(pred(L.VICTORY),.36).event is None  # S=.8, tau=.17 > run=.16
    assert p.update(pred(L.VICTORY),.40).event is not None


def test_unknown_release_inclusive_cancel_and_tick_free_core():
    p=Policy('C')
    for t in [0,.04,.08]: p.update(pred(),t)
    p.update(pred(L.UNKNOWN,0),.1)
    p.update(pred(L.UNKNOWN,0),.18)
    assert p.update(pred(),.19).event is None
    for t in [.20,.28,.36,nextafter(.38,-inf)]:
        assert p.update(pred(L.UNKNOWN,0),t).event is None
    assert p.update(pred(L.UNKNOWN,0),.38).event.type.value == 'EXIT'


@pytest.mark.parametrize('family,base,low,high',[
    ('PLAY',.08,.06,.18),('STOP',.04,.03,.08),
    ('INSTRUMENT',.16,.12,.30),('MODE',.16,.12,.30),('NONE',.12,.08,.22)])
def test_threshold_family_and_bounds(family,base,low,high):
    assert threshold(family,1,1,False,0) == base
    assert low <= threshold(family,0,0,True,.02) <= high


def test_action_family_follows_binding_not_label():
    p=Policy('C', families={L.OPEN_PALM:'STOP'})
    for t in [0,.02]: assert p.update(pred(),t).event is None
    assert p.update(pred(),.04).event is not None


@pytest.mark.parametrize('bad',[.020001,-.020001,float('nan'),True,'0'])
def test_offsets_are_bounded_finite(bad):
    with pytest.raises(ValueError): Offsets(play=bad)


def test_personal_offset_shifts_only_known_dwell_and_zero_equals_c():
    c,d=Policy('C'),Policy('D',offsets=Offsets())
    rng=random.Random(20261101)
    t=0
    for _ in range(1000):
        t+=rng.choice([0,.01,.04,.08,.11])
        raw=pred(rng.choice(list(L)),rng.choice([.49,.5,.75,1]))
        assert c.update(raw,t)==d.update(raw,t)
        assert c.audit==d.audit
    d=Policy('D',offsets=Offsets(play=.02))
    for t in [0,.04,.08]: assert d.update(pred(),t).event is None
    assert d.update(pred(),.10).event is not None


def test_b_direct_frozen_core_equivalence_with_equal_t_and_sparse_gaps():
    p,core=Policy('B'),GestureStabilizer()
    rng=random.Random(71)
    t=-5.
    for _ in range(2000):
        t+=rng.choice([0,.01,.04,.2,2.])
        raw=pred(rng.choice(list(L)),rng.choice([.49,.5,.8,1]))
        assert p.update(raw,t)==core.update(raw,t)


def test_raw_is_transition_only_with_same_score_cutoff():
    p=Policy('A')
    assert p.update(pred(),0).event.type.value=='ENTER'
    assert p.update(pred(),0).event is None
    assert p.update(pred(L.FIST),0).event.type.value=='CHANGE'
    assert p.update(pred(score=.49),0).event.type.value=='EXIT'


@pytest.mark.parametrize('name',['A','B','C','D'])
def test_reset_starts_new_candidate_without_event_and_backward_time_rejected(name):
    p=Policy(name)
    p.update(pred(),1)
    with pytest.raises(ValueError): p.update(pred(),.5)
    p.reset()
    u=p.update(pred(),0)
    assert (u.event is not None)==(name=='A')
