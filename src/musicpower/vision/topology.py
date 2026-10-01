"""Frozen MediaPipe 21-point hand skeleton, in public feature order."""

HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1),
    (0, 5),
    (5, 9),
    (9, 13),
    (13, 17),
    (0, 17),
    (1, 2),
    (2, 3),
    (3, 4),
    (5, 6),
    (6, 7),
    (7, 8),
    (9, 10),
    (10, 11),
    (11, 12),
    (13, 14),
    (14, 15),
    (15, 16),
    (17, 18),
    (18, 19),
    (19, 20),
)

FINGER_TIPS: tuple[int, ...] = (4, 8, 12, 16, 20)
PALM_POINTS: tuple[int, ...] = (0, 5, 9, 13, 17)
