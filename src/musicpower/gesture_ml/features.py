"""Raw schema-1 static ML input; no scaler, geometry recomputation or training."""

from __future__ import annotations

import numpy as np

from musicpower.vision.models import HandFeatures
from .models import FEATURE_DIM


def extract_ml_vector(features: HandFeatures) -> np.ndarray:
    """Copy 63 row-major landmarks, then 10 angles, then 9 distances."""
    for name, shape in (("normalized_landmarks", (21, 3)),
                        ("joint_angles_rad", (10,)), ("finger_distances", (9,))):
        if getattr(features, name).shape != shape:
            raise ValueError(f"{name} must have shape {shape}")
    vector = np.concatenate((
        features.normalized_landmarks.reshape(-1),
        features.joint_angles_rad,
        features.finger_distances,
    ), dtype=np.float32)
    if vector.shape != (FEATURE_DIM,) or not np.isfinite(vector).all():
        raise ValueError("ML vector must contain 82 finite float32 values")
    return vector
