import math

"""Editable, normalized layout and motion controls for Selels.

All positions and animation offsets are measured in source-canvas pixels
(1239 x 1269 of Seles.png). They are scaled together with the portrait, so
changing board/window size does not change the relative face geometry.
"""

SELELS_BODY_LAYOUT = {
    "offset": (0, 0),
    "zoom": 1.0,
}

# Base layer placement. Edit pos / width / zoom / angle independently.
SELELS_LAYER_LAYOUT = {
    "left_brow":       {"pos": (630, 385), "width": 113, "zoom": 1.00, "angle": -10.0},
    "right_brow":      {"pos": (760, 405), "width": 113, "zoom": 1.00, "angle": -10.0},
    "left_eye":        {"pos": (630, 415), "width": 119, "zoom": 1.10, "angle": -10.0},
    "right_eye":       {"pos": (760, 435), "width": 119, "zoom": 1.00, "angle": -10.0},
    # The pupil's pos is its home/neutral anchor; motion below is relative to it.
    # Pupils inherit the corresponding eye's rotation. Their pos remains an
    # independently editable anchor in source-canvas coordinates.
    "left_pupil":      {"pos": (635, 417), "width": 45, "zoom": 0.90, "angle": 0.0, "eye": "left_eye"},
    "right_pupil":     {"pos": (745, 442), "width": 45, "zoom": 0.90, "angle": 0.0, "eye": "right_eye"},
    "mouth_angry":     {"pos": (680, 548), "width": 62, "zoom": 1.00, "angle": -10.0},
    "mouth_neutral":   {"pos": (680, 548), "width": 62, "zoom": 1.00, "angle": -10.0},
    "mouth_playful":   {"pos": (680, 548), "width": 62, "zoom": 1.00, "angle": -10.0},
    "mouth_sad":       {"pos": (680, 548), "width": 62, "zoom": 1.00, "angle": -10.0},
    "mouth_smile_1":   {"pos": (680, 548), "width": 62, "zoom": 1.00, "angle": -10.0},
    "mouth_smile_2":   {"pos": (680, 548), "width": 62, "zoom": 1.00, "angle": -10.0},
    "mouth_talking_1": {"pos": (680, 548), "width": 62, "zoom": 1.00, "angle": -10.0},
    "mouth_talking_2": {"pos": (680, 548), "width": 62, "zoom": 1.00, "angle": -10.0},
}

# ALL animation offsets are independent per layer/pupil and in source-canvas px.
# Keep max_offset conservative: it clamps every animation so the pupils stay
# inside their eye sprites even when an action's amplitude is edited too far.
SELELS_ANIMATION_LAYOUT = {
    "blink": {
        "period_ms": 4700,
        "first_window": (0.905, 0.965),
        "second_window": (0.975, 0.995),
        "second_strength": 0.65,
        "eye_close_strength": 0.88,
        "hide_pupils_at": 0.72,
    },
    "pupils": {
        "left_pupil": {
            "idle_offset": (0.0, 0.0),
            "max_offset": (14.0, 10.0),
            # Motion is defined in each eye's local (tilted) coordinate frame.
            "roll_up": {"x": 3.4, "y": -7.2},
            "side_to_side": {"x": 5.4, "y": 2.4},
            "eyes_shift": {"x": 4.5, "y": -2.0},
        },
        "right_pupil": {
            "idle_offset": (0.0, 0.0),
            "max_offset": (14.0, 10.0),
            "roll_up": {"x": 2.8, "y": -6.8},
            "side_to_side": {"x": 4.9, "y": 2.0},
            "eyes_shift": {"x": 4.0, "y": -1.7},
        },
    },
    "brows": {
        "brows_up": {
            "left_brow": (0.0, -5.0),
            "right_brow": (0.0, -5.0),
        },
        "brows_down": {
            "left_brow": (0.0, 3.5),
            "right_brow": (0.0, 3.5),
        },
        "brows_asym": {
            "left_up": {"left_brow": (0.0, -4.0), "right_brow": (0.0, 2.0)},
            "right_up": {"left_brow": (0.0, 2.0), "right_brow": (0.0, -4.0)},
        },
    },
}


def rotate_eye_vector(dx, dy, angle_degrees):
    """Rotate a local eye-space vector using pygame's screen-coordinate angle convention."""
    radians = math.radians(float(angle_degrees or 0.0))
    cosine = math.cos(radians)
    sine = math.sin(radians)
    return (cosine * float(dx) + sine * float(dy),
            -sine * float(dx) + cosine * float(dy))
