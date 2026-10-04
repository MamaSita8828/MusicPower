"""Deterministic routing and observation-time smoothing using real HandFrames."""

import copy
import math

import numpy as np
import pytest

from musicpower.music.hand_control import (
    HandRoleRouter, TimeSmoother, global_palm_y, vertical_position,
)
from musicpower.music.models import HandMode, HandRoles
from musicpower.vision.models import HandFrame, normalize_landmarks


def hand(handedness="Right", x=0.25, y=0.5):
    raw = np.zeros((21, 3), dtype=np.float32)
    raw[:, 0] = x
    raw[:, 1] = y
    raw[9, 0] += 0.1
    return HandFrame(0.0, handedness, raw, normalize_landmarks(raw), raw[0])


def test_global_palm_y_uses_only_five_raw_image_points():
    original = hand(y=0.8)
    raw = original.raw_landmarks.copy()
    raw[:, 1] = 0.99
    raw[[0, 5, 9, 13, 17], 1] = [0.1, 0.2, 0.3, 0.4, 0.5]
    frame = HandFrame(0, "Right", raw, normalize_landmarks(raw), raw[0])
    assert global_palm_y(frame) == pytest.approx(0.3, abs=1e-7)
    assert global_palm_y(hand(y=0.8)) == pytest.approx(0.8)


@pytest.mark.parametrize("y, expected", [
    (-1, 1.0), (0.15, 1.0), (0.325, 0.75), (0.5, 0.5),
    (0.675, 0.25), (0.85, 0.0), (2, 0.0),
])
def test_vertical_mapping_and_clamp(y, expected):
    assert vertical_position(y) == pytest.approx(expected)


def test_vertical_mapping_custom_zone():
    assert vertical_position(0.25, 0, 1) == 0.75


@pytest.mark.parametrize("y, top, bottom", [
    (float("nan"), 0.15, 0.85), (float("inf"), 0.15, 0.85),
    (0.5, -0.01, 0.85), (0.5, 0.15, 1.01),
    (0.5, 0.5, 0.5), (0.5, 0.85, 0.15),
    (0.5, float("nan"), 0.85), (0.5, 0.15, float("inf")),
    ("0.5", 0.15, 0.85),
])
def test_vertical_mapping_rejects_invalid_values(y, top, bottom):
    with pytest.raises(ValueError):
        vertical_position(y, top, bottom)


def test_smoother_first_value_elapsed_formula_equal_time_and_reset():
    smoother = TimeSmoother()
    assert smoother.update(0, -5) == 0
    assert smoother.update(1, -5) == 0
    assert smoother.update(1, -4.88) == pytest.approx(1 - math.exp(-1))
    smoother.reset()
    assert smoother.update(0.25, -100) == 0.25


def test_smoothing_depends_on_time_not_number_of_observations():
    coarse, dense = TimeSmoother(), TimeSmoother()
    coarse.update(0, 0)
    dense.update(0, 0)
    for timestamp in [0.03, 0.06, 0.09]:
        dense.update(1, timestamp)
    assert dense.update(1, 0.12) == pytest.approx(coarse.update(1, 0.12))


@pytest.mark.parametrize("target, timestamp", [
    (1, 0.9), (1, float("nan")), (1, float("inf")),
    (1, float("-inf")), (float("nan"), 2), (float("inf"), 2),
    ("1", 2), (1, "2"),
])
def test_smoother_invalid_call_does_not_mutate(target, timestamp):
    smoother = TimeSmoother()
    smoother.update(0.2, 1)
    before = copy.deepcopy(vars(smoother))
    with pytest.raises(ValueError):
        smoother.update(target, timestamp)
    assert vars(smoother) == before
    assert smoother.update(0.2, 1) == 0.2


@pytest.mark.parametrize("tau", [0, -0.1, float("nan"), float("inf"), "0.12", True])
def test_smoother_rejects_invalid_tau(tau):
    with pytest.raises(ValueError):
        TimeSmoother(tau)


@pytest.mark.parametrize("roles", [HandRoles.NORMAL, HandRoles.SWAPPED])
@pytest.mark.parametrize("reverse", [False, True])
def test_unique_handedness_wins_independent_of_list_order(roles, reverse):
    right, left = hand("Right", 0.25), hand("Left", 0.75)
    result = HandRoleRouter().route([left, right] if reverse else [right, left],
                                    HandMode.TWO_HAND, roles)
    assert result.play is (right if roles is HandRoles.NORMAL else left)
    assert result.expression is (left if roles is HandRoles.NORMAL else right)


@pytest.mark.parametrize("roles, label, play_present", [
    (HandRoles.NORMAL, "Right", True), (HandRoles.NORMAL, "Left", False),
    (HandRoles.SWAPPED, "Left", True), (HandRoles.SWAPPED, "Right", False),
])
@pytest.mark.parametrize("mode", [HandMode.ONE_HAND, HandMode.TWO_HAND])
def test_single_hand_does_not_reassign_other_role(roles, label, play_present, mode):
    frame = hand(label)
    result = HandRoleRouter().route([frame], mode, roles)
    assert result.play is (frame if play_present else None)
    assert result.expression is (frame if not play_present and mode is HandMode.TWO_HAND
                                 else None)


@pytest.mark.parametrize("labels", [(None,), ("Right", "Right"), ("Left", "Left")])
def test_ambiguous_hands_without_history_remain_unassigned(labels):
    result = HandRoleRouter().route([hand(label, i * 0.1) for i, label in enumerate(labels)],
                                    HandMode.TWO_HAND, HandRoles.NORMAL)
    assert result.play is None
    assert result.expression is None


@pytest.mark.parametrize("labels", [(None, None), ("Right", "Right"), ("Left", "Left")])
@pytest.mark.parametrize("reverse", [False, True])
def test_ambiguous_labels_use_unique_nearby_continuity(labels, reverse):
    router = HandRoleRouter()
    router.route([hand("Right", 0.25), hand("Left", 0.75)],
                 HandMode.TWO_HAND, HandRoles.NORMAL)
    play, expression = hand(labels[0], 0.26), hand(labels[1], 0.74)
    result = router.route([expression, play] if reverse else [play, expression],
                          HandMode.TWO_HAND, HandRoles.NORMAL)
    assert result.play is play
    assert result.expression is expression


def test_equidistant_hand_cannot_fill_two_roles():
    router = HandRoleRouter()
    router.route([hand("Right", 0.25), hand("Left", 0.75)],
                 HandMode.TWO_HAND, HandRoles.NORMAL)
    result = router.route([hand(None, 0.5)], HandMode.TWO_HAND, HandRoles.NORMAL)
    assert result.play is None and result.expression is None


def test_two_equally_near_hands_for_one_role_are_not_chosen_by_order():
    router = HandRoleRouter()
    router.route([hand("Right", 0.5)], HandMode.ONE_HAND, HandRoles.NORMAL)
    result = router.route([hand(None, 0.25), hand(None, 0.75)],
                          HandMode.ONE_HAND, HandRoles.NORMAL)
    assert result.play is None and result.expression is None


def test_continuity_threshold_disappearance_and_reset():
    router = HandRoleRouter()
    router.route([hand("Right", 0.25)], HandMode.ONE_HAND, HandRoles.NORMAL)
    assert router.route([], HandMode.ONE_HAND, HandRoles.NORMAL).play is None
    too_far = hand(None, 0.51)
    assert router.route([too_far], HandMode.ONE_HAND, HandRoles.NORMAL).play is None
    boundary = hand(None, 0.5)
    assert router.route([boundary], HandMode.ONE_HAND, HandRoles.NORMAL).play is boundary
    router.reset()
    assert router.route([boundary], HandMode.ONE_HAND, HandRoles.NORMAL).play is None


def test_continuity_uses_xy_distance_and_copies_previous_position():
    router = HandRoleRouter()
    original = hand("Right", 0.25, 0.25)
    router.route([original], HandMode.ONE_HAND, HandRoles.NORMAL)
    original.wrist_position[:2] = 1
    # Each component is under 0.25, but the Euclidean displacement exceeds it.
    diagonal = hand(None, 0.45, 0.45)
    assert router.route([diagonal], HandMode.ONE_HAND, HandRoles.NORMAL).play is None
    nearby = hand(None, 0.25, 0.25)
    assert router.route([nearby], HandMode.ONE_HAND, HandRoles.NORMAL).play is nearby


def test_unique_expected_label_overrides_far_continuity_and_hand_is_never_reused():
    router = HandRoleRouter()
    router.route([hand("Right", 0.25), hand("Left", 0.75)],
                 HandMode.TWO_HAND, HandRoles.NORMAL)
    right = hand("Right", 0.75)
    result = router.route([right], HandMode.TWO_HAND, HandRoles.NORMAL)
    assert result.play is right and result.expression is None


@pytest.mark.parametrize("reverse", [False, True])
def test_role_reconfiguration_remaps_continuity_without_reversing_hand_identity(reverse):
    router = HandRoleRouter()
    router.route([hand("Right", 0.25), hand("Left", 0.75)],
                 HandMode.TWO_HAND, HandRoles.NORMAL)
    right, left = hand(None, 0.25), hand(None, 0.75)
    observations = [left, right] if reverse else [right, left]
    swapped = router.route(observations, HandMode.TWO_HAND, HandRoles.SWAPPED)
    assert swapped.play is left and swapped.expression is right
    normal = router.route(observations, HandMode.TWO_HAND, HandRoles.NORMAL)
    assert normal.play is right and normal.expression is left


def test_one_hand_role_reconfiguration_does_not_reuse_opposite_hand_history():
    router = HandRoleRouter()
    router.route([hand("Right", 0.25)], HandMode.ONE_HAND, HandRoles.NORMAL)
    right = hand(None, 0.25)
    swapped = router.route([right], HandMode.ONE_HAND, HandRoles.SWAPPED)
    assert swapped.play is None and swapped.expression is None
    assert router.route([right], HandMode.ONE_HAND, HandRoles.NORMAL).play is right


@pytest.mark.parametrize("distance", [-0.1, float("nan"), float("inf"), "0.25", True])
def test_router_rejects_invalid_continuity_limit(distance):
    with pytest.raises(ValueError):
        HandRoleRouter(distance)
