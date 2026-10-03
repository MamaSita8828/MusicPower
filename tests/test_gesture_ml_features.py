"""Pin every included coordinate and prove global/motion fields are excluded."""

from dataclasses import fields, replace

import numpy as np
import pytest

from musicpower.gesture_ml.features import extract_ml_vector
from musicpower.gesture_ml.models import FEATURE_DIM
from musicpower.vision.models import HandFeatures


def features():
    landmarks = np.arange(63, dtype=np.float32).reshape(21, 3) / 100
    landmarks[0] = 0
    landmarks[9] = (0, 1, 0)
    return HandFeatures(
        timestamp_s=4.25, handedness=None, normalized_landmarks=landmarks,
        bone_vectors=np.ones((21, 3), np.float32),
        joint_angles_rad=np.arange(10, dtype=np.float32) + 100,
        finger_distances=np.arange(9, dtype=np.float32) + 200,
        palm_center=np.zeros(3), palm_normal=np.array([0, 0, 1]),
        wrist_position=np.zeros(3), wrist_velocity=np.zeros(3),
        wrist_acceleration=None,
    )


def test_exact_82_dimensional_row_major_schema_and_owning_float32():
    original = features()
    vector = extract_ml_vector(original)
    assert FEATURE_DIM == 82 and vector.shape == (82,)
    assert vector.dtype == np.float32 and np.isfinite(vector).all()
    assert vector.flags.owndata
    for index in range(63):
        assert vector[index] == original.normalized_landmarks[index // 3, index % 3]
    np.testing.assert_array_equal(vector[63:73], np.arange(10, dtype=np.float32) + 100)
    np.testing.assert_array_equal(vector[73:82], np.arange(9, dtype=np.float32) + 200)


def test_determinism_input_preservation_and_no_array_aliases():
    original = features()
    before = {field.name: getattr(original, field.name).copy()
              for field in fields(HandFeatures)
              if isinstance(getattr(original, field.name), np.ndarray)}
    first, second = extract_ml_vector(original), extract_ml_vector(original)
    np.testing.assert_array_equal(first, second)
    assert not np.shares_memory(first, second)
    for name, array in before.items():
        np.testing.assert_array_equal(getattr(original, name), array)
        assert not np.shares_memory(first, getattr(original, name))
    first[:] = -999
    for name, array in before.items():
        np.testing.assert_array_equal(getattr(original, name), array)
    np.testing.assert_array_equal(extract_ml_vector(original), second)


def test_all_excluded_fields_can_change_without_affecting_vector():
    original = features()
    different = replace(
        original, timestamp_s=999, handedness="Right",
        bone_vectors=np.full((21, 3), 1e20), palm_center=np.full(3, -1e20),
        palm_normal=np.array([1, 0, 0]), wrist_position=np.full(3, 1e20),
        wrist_velocity=np.full(3, -1e20), wrist_acceleration=np.full(3, 1e20),
    )
    np.testing.assert_array_equal(extract_ml_vector(original), extract_ml_vector(different))


@pytest.mark.parametrize("name", ["normalized_landmarks", "joint_angles_rad", "finger_distances"])
@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf])
def test_mutated_nonfinite_included_array_is_rejected(name, value):
    original = features()
    getattr(original, name).flat[-1] = value
    with pytest.raises(ValueError, match="finite"):
        extract_ml_vector(original)


@pytest.mark.parametrize("name", ["normalized_landmarks", "joint_angles_rad", "finger_distances"])
def test_mutated_included_array_shape_is_rejected(name):
    original = features()
    getattr(original, name).resize((2,), refcheck=False)
    with pytest.raises(ValueError, match="shape"):
        extract_ml_vector(original)
