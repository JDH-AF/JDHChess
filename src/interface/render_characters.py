"""Отрисовка персонажей и их эффектов."""
import math
import random
import pygame
from src.core import game_state as gs
from src.core.settings import *
from src.audio.assets import get_glyph_surface, GASTER_EMOJI_BASE_FONT
from src.characters.selels_layout import (
    SELELS_BODY_LAYOUT, SELELS_LAYER_LAYOUT, SELELS_ANIMATION_LAYOUT,
    rotate_eye_vector,
)
def spawn_and_draw_gaster_emojis(cx, cy):

    if random.random() < 0.06 and len(gs.gaster_emoji_particles) < 96:
        x = cx + random.randint(-90, 90)
        y = cy + 150
        vx = random.uniform(-0.2, 0.2)
        vy = random.uniform(-0.9, -0.4)
        size = 25 + random.randint(-6, 6)
        alpha = random.randint(70, 150)
        char = random.choice(GASTER_EMOJI_CHARS)
        gs.gaster_emoji_particles.append([x, y, vx, vy, size, alpha, char])

    for p in gs.gaster_emoji_particles[:]:
        p[0] += p[2]
        p[1] += p[3]
        if p[1] < cy - 260:
            gs.gaster_emoji_particles.remove(p)
            continue

        base_surf = GASTER_EMOJI_BASE_FONT.render(p[6], True, (100, 95, 110))
        bh = base_surf.get_height() or 1
        scale = p[4] / bh
        w = max(1, int(base_surf.get_width() * scale))
        h = max(1, int(base_surf.get_height() * scale))
        glyph = pygame.transform.smoothscale(base_surf, (w, h))
        glyph.set_alpha(p[5])
        gs.screen.blit(glyph, (int(p[0] - glyph.get_width() / 2), int(p[1] - glyph.get_height() / 2)))#type: ignore

def draw_gaster_behind_board():
    if gs.selected_bot == 1:
        spawn_and_draw_gaster_emojis(BOARD_X + BOARD_WIDTH // 2, BOARD_Y - 45)

        ticks = pygame.time.get_ticks()
        bob_body = math.sin(ticks * 0.002) * 1.5
        bob_face = math.cos(ticks * 0.0035) * 2.5
        bob_handL = math.sin(ticks * 0.0015) * 2.0  
        bob_handR = math.cos(ticks * 0.0017) * 2.0  

        cx = BOARD_X + BOARD_WIDTH // 2
        cy = BOARD_Y - 45
        
        if "body" in gs.GASTER_IMAGES:
            img = gs.GASTER_IMAGES["body"]
            gs.screen.blit(img, (cx - img.get_width()//2, cy - img.get_height()//2 + bob_body))#type: ignore
            
        if gs.gaster_true_form_active and "head1" in gs.GASTER_IMAGES:
            img = gs.GASTER_IMAGES["head1"]
            gs.screen.blit(img, (cx - img.get_width()//2, cy - img.get_height()//2 + bob_face))#type: ignore
        elif "face" in gs.GASTER_IMAGES:
            img = gs.GASTER_IMAGES["face"]
            gs.screen.blit(img, (cx - img.get_width()//2, cy - img.get_height()//2 + bob_face))#type: ignore
            
        if "handL" in gs.GASTER_IMAGES and not (gs.gaster_animating and gs.gaster_anim_hand == "handL"):
            img = gs.GASTER_IMAGES["handL"]
            offset_x = 60
            gs.screen.blit(img, (cx - img.get_width()//2 - offset_x, cy - img.get_height()//2 + bob_handL))#type: ignore

        if "handR" in gs.GASTER_IMAGES and not (gs.gaster_animating and gs.gaster_anim_hand == "handR"):
            img = gs.GASTER_IMAGES["handR"]
            offset_x = 60
            gs.screen.blit(img, (cx - img.get_width()//2 + offset_x, cy - img.get_height()//2 + bob_handR))#type: ignore

def draw_jdh_behind_board():
    if gs.selected_bot != 2:
        return

    ticks = pygame.time.get_ticks()
    bob_body = math.sin(ticks * 0.0022) * 0
    bob_eyes = math.sin(ticks * 0.0016 + 1.1) * 0.5
    bob_brows = math.sin(ticks * 0.000026 + 1.1) * 0

    cx = BOARD_X + BOARD_WIDTH // 2 - 30
    cy = BOARD_Y - 45 - 80

    body_part = "body"
    if gs.current_speaker == "jdh" and gs.is_typing:
        if gs.jdh_talk_frame == 1 and "body_talking1" in gs.JDH_IMAGES:
            body_part = "body_talking1"
        

    if body_part in gs.JDH_IMAGES:
        img = gs.JDH_IMAGES[body_part]
        ox, oy = JDH_PART_POS_OFFSET.get(body_part, (0, 0))
        gs.screen.blit(img, (cx - img.get_width() // 2 + ox, cy - img.get_height() // 2 + oy + bob_body))#type: ignore

    # --- смещения от текущей "игры лица" ---
    left_brow_react_dy = 0.0
    right_brow_react_dy = 0.0
    eyes_react_dx = 0.0
    if gs.jdh_reaction and (ticks - gs.jdh_reaction_start) <= JDH_REACTION_DURATION:
        progress = (ticks - gs.jdh_reaction_start) / JDH_REACTION_DURATION
        bump = math.sin(progress * math.pi)   # 0 -> 1 -> 0 : поднялось и вернулось обратно
        if gs.jdh_reaction == "brows_up_down":
            left_brow_react_dy = right_brow_react_dy = -7 * bump
        elif gs.jdh_reaction == "brows_asym":
            up_dy, down_dy = -6 * bump, 3 * bump
            if gs.jdh_reaction_dir >= 0:
                left_brow_react_dy, right_brow_react_dy = up_dy, down_dy
            else:
                left_brow_react_dy, right_brow_react_dy = down_dy, up_dy
        elif gs.jdh_reaction == "eyes_shift":
            eyes_react_dx = gs.jdh_reaction_dir * 3 * bump

    for part in ("left_eye", "right_eye"):
        if part in gs.JDH_IMAGES:
            img = gs.JDH_IMAGES[part]
            ox, oy = JDH_PART_POS_OFFSET.get(part, (0, 0))
            gs.screen.blit(img, (cx - img.get_width() // 2 + ox + eyes_react_dx, cy - img.get_height() // 2 + oy + bob_eyes))#type: ignore

    for part, react_dy in (("left_brow", left_brow_react_dy), ("right_brow", right_brow_react_dy)):
        if part in gs.JDH_IMAGES:
            img = gs.JDH_IMAGES[part]
            ox, oy = JDH_PART_POS_OFFSET.get(part, (0, 0))
            gs.screen.blit(img, (cx - img.get_width() // 2 + ox, cy - img.get_height() // 2 + oy + bob_brows + react_dy))#type: ignore

_jevil_scaled_cache = {}


def _jevil_scaled(key, size):
    cache_key = (key, size)
    if cache_key not in _jevil_scaled_cache and key in gs.JEVIL_IMAGES:
        _jevil_scaled_cache[cache_key] = pygame.transform.scale(gs.JEVIL_IMAGES[key], size)
    return _jevil_scaled_cache.get(cache_key)


def draw_jevil_behind_board():
    """Draw Jevil's enlarged head and body bobbing together behind the board."""
    if gs.selected_bot != 4 or "body" not in gs.JEVIL_IMAGES:
        return

    ticks = pygame.time.get_ticks()
    bob = math.sin(ticks * 0.00175) * 7.0
    board_top = BOARD_Y
    body_size = (270, 143)
    body = _jevil_scaled("body", body_size)
    if body is None:
        return

    # Lower Jevil by 30 px; the chessboard is drawn afterwards and masks the lower body.
    body_bottom = board_top + 55
    body_x = BOARD_X + BOARD_WIDTH // 2 - body.get_width() // 2 - 28
    body_y = int(body_bottom - body.get_height() + bob)
    body_rect = pygame.Rect(body_x, body_y, body.get_width(), body.get_height())
    gs.screen.blit(body, body_rect.topleft)  # drawn before the board: background layer

    # During the 1.5-second laugh animation, flip the expression four times:
    # ordinary -> laugh -> ordinary -> laugh.
    laugh_start = getattr(gs, "jevil_laugh_sequence_start", -10000)
    laugh_elapsed = ticks - laugh_start
    if 0 <= laugh_elapsed < JEVIL_FACE_LAUGH_MS:
        face_is_laughing = (250 <= laugh_elapsed < 650) or laugh_elapsed >= 900
    else:
        face_is_laughing = False
    face_key = "face_laugh" if face_is_laughing else "face"
    if face_key not in gs.JEVIL_IMAGES:
        return
    face_src = gs.JEVIL_IMAGES[face_key]
    # Match the head/body proportions used by the separate Jevil appearance
    # during the first battle attack. The face export is 79 px wide while the
    # body export is 138 px wide; scale both from that source-art ratio rather
    # than using an arbitrary smaller face width.
    face_w = max(1, int(round(body.get_width() * 79 / 138 * 1.04)))
    face_h = max(1, int(round(face_w * face_src.get_height() / max(1, face_src.get_width()))))
    face = _jevil_scaled(face_key, (face_w, face_h))
    if face is None:
        return
    # The face's natural horizontal anchor is the middle of the hat/torso.
    face_x = body_rect.centerx - face_w // 2
    # Lift the enlarged head clear of the torso so Jevil reads better above
    # the chessboard; both parts keep the same bob animation. The board is drawn
    # afterwards and still masks the lower body.
    face_y = max(2, body_rect.y - 112)
    gs.screen.blit(face, (face_x, face_y))  # type: ignore[arg-type]


def draw_ai_behind_board():
    if gs.selected_bot != 3:
        return
    if "body" not in gs.AI_IMAGES:
        return

    ticks = pygame.time.get_ticks()
    bob = math.sin(ticks * 0.002) * 2.0

    cx = BOARD_X + BOARD_WIDTH // 2
    cy = BOARD_Y -100

    img = gs.AI_IMAGES["body"]
    gs.screen.blit(img, (cx - img.get_width() // 2, cy - img.get_height() // 2 + bob))#type: ignore


_selels_scaled_cache = {}


def _selels_scaled(key, size, angle=0.0):
    """Scale/rotate a Selels layer and cache the transformed result."""
    if key not in gs.SELELS_IMAGES:
        return None
    width, height = max(1, int(size[0])), max(1, int(size[1]))
    angle = float(angle or 0.0)
    cache_key = (key, width, height, round(angle, 2))
    if cache_key not in _selels_scaled_cache:
        source = gs.SELELS_IMAGES[key]
        if source.get_size() == (width, height):
            sprite = source
        else:
            sprite = pygame.transform.smoothscale(source, (width, height))
        if angle:
            sprite = pygame.transform.rotate(sprite, angle)
        _selels_scaled_cache[cache_key] = sprite
    return _selels_scaled_cache[cache_key]


def _selels_blit_layer(key, body_x, body_y, body_scale, screen_offset=(0.0, 0.0), height_scale=1.0):
    """Draw one layer using its editable (x, y), zoom and angle from selels_layout.py."""
    source = gs.SELELS_IMAGES.get(key)
    config = SELELS_LAYER_LAYOUT.get(key)
    if source is None or config is None:
        return

    source_x, source_y = config["pos"]
    base_width = float(config.get("width", 100))
    zoom = float(config.get("zoom", 1.0))
    angle = float(config.get("angle", 0.0))
    width = max(1, int(round(base_width * body_scale * zoom)))
    height = max(1, int(round(width * source.get_height() / max(1, source.get_width()) * height_scale)))
    sprite = _selels_scaled(key, (width, height), angle)
    if sprite is None:
        return

    center_x = body_x + source_x * body_scale + screen_offset[0]
    center_y = body_y + source_y * body_scale + screen_offset[1]
    rect = sprite.get_rect(center=(int(round(center_x)), int(round(center_y))))
    gs.screen.blit(sprite, rect)  # type: ignore[arg-type]


def _selels_blit_pupil(key, body_x, body_y, body_scale, local_offset=(0.0, 0.0)):
    """Draw a pupil in its eye's local frame, preserving anchor and tilt.

    Both the pupil's neutral offset from the eye centre and its animated motion
    are rotated by the eye angle. This keeps each iris attached to its own eye
    even when the two eyes have different anchors or artwork angles.
    """
    source = gs.SELELS_IMAGES.get(key)
    config = SELELS_LAYER_LAYOUT.get(key)
    if source is None or config is None:
        return

    eye_key = config.get("eye")
    eye_config = SELELS_LAYER_LAYOUT.get(eye_key, {}) if eye_key else {}
    pupil_x, pupil_y = config["pos"]
    eye_x, eye_y = eye_config.get("pos", config["pos"])
    eye_angle = float(eye_config.get("angle", 0.0))

    anchor = rotate_eye_vector(
        float(pupil_x) - float(eye_x),
        float(pupil_y) - float(eye_y),
        eye_angle,
    )
    motion = rotate_eye_vector(local_offset[0], local_offset[1], eye_angle)

    base_width = float(config.get("width", 45))
    zoom = float(config.get("zoom", 1.0))
    width = max(1, int(round(base_width * body_scale * zoom)))
    height = max(1, int(round(width * source.get_height() / max(1, source.get_width()))))
    pupil_angle = float(config.get("angle", 0.0)) + eye_angle
    sprite = _selels_scaled(key, (width, height), pupil_angle)
    if sprite is None:
        return

    center_x = body_x + (float(eye_x) + anchor[0] + motion[0]) * body_scale
    center_y = body_y + (float(eye_y) + anchor[1] + motion[1]) * body_scale
    rect = sprite.get_rect(center=(int(round(center_x)), int(round(center_y))))
    gs.screen.blit(sprite, rect)  # type: ignore[arg-type]


def _selels_clamp_pupil_offset(key, offset):
    """Clamp a pupil's animation in source-canvas pixels to its editable eye bounds."""
    config = SELELS_ANIMATION_LAYOUT.get("pupils", {}).get(key, {})
    max_x, max_y = config.get("max_offset", (12.0, 8.0))
    dx, dy = offset
    return (
        max(-abs(float(max_x)), min(abs(float(max_x)), float(dx))),
        max(-abs(float(max_y)), min(abs(float(max_y)), float(dy))),
    )


def _selels_eye_motion(ticks):
    """Return separate, clamped source-canvas offsets for both pupils."""
    action = getattr(gs, "selels_eye_action", None)
    duration = max(1, int(SELELS_EYE_ACTION_DURATION))
    progress = 0.0
    active = bool(action)
    if active:
        age = ticks - getattr(gs, "selels_eye_action_start", 0)
        if age < 0 or age >= duration:
            gs.selels_eye_action = None
            active = False
        else:
            progress = age / duration

    direction = getattr(gs, "selels_eye_action_dir", 1)
    envelope = math.sin(progress * math.pi) if active else 0.0
    offsets = {}
    for key in ("left_pupil", "right_pupil"):
        config = SELELS_ANIMATION_LAYOUT.get("pupils", {}).get(key, {})
        dx, dy = config.get("idle_offset", (0.0, 0.0))
        motion = config.get(action, {}) if active else {}
        if active and action == "roll_up":
            # A rising diagonal arc: x and y both evolve during the gesture.
            phase = progress * math.pi
            dx += direction * float(motion.get("x", 0.0)) * math.sin(phase) * envelope * (0.35 + 0.65 * progress)
            dy += float(motion.get("y", 0.0)) * envelope
        elif active and action == "side_to_side":
            # Two horizontal passes with a small vertical oval, not a flat line.
            phase = progress * math.pi * 4.0
            dx += direction * float(motion.get("x", 0.0)) * math.sin(phase) * envelope
            dy += float(motion.get("y", 0.0)) * (0.5 - 0.5 * math.cos(phase)) * envelope
        offsets[key] = _selels_clamp_pupil_offset(key, (dx, dy))
    return offsets


def _selels_is_in_current_match():
    return (gs.selected_bot == 5 or
            (gs.bot_vs_bot and 5 in gs.bot_vs_bot_bots.values()))


def _update_selels_result_expression():
    """Choose the final face exactly once when a Selels chess match finishes."""
    if not _selels_is_in_current_match() or gs.selels_result_state is not None:
        return
    flag = gs.match_clock.flagged if gs.match_clock is not None else None
    if not (gs.board.is_game_over() or gs.player_resigned or flag is not None):
        return

    outcome = None if gs.player_resigned else gs.board.outcome(claim_draw=True)
    selels_won = False
    if gs.bot_vs_bot:
        selels_side = next((side for side, bot_id in gs.bot_vs_bot_bots.items()
                            if bot_id == 5), None)
        if outcome is not None and outcome.winner is not None and selels_side is not None:
            selels_won = outcome.winner == (selels_side == "white")
    elif flag is not None:
        selels_won = flag == gs.player_color
    elif gs.player_resigned:
        selels_won = True
    elif outcome is not None and outcome.winner is not None:
        selels_won = outcome.winner != gs.player_color

    if selels_won:
        gs.selels_result_state = "win"
        gs.selels_mouth = "mouth_smile_1"
        gs.selels_reaction = "brows_up"
    elif outcome is not None and outcome.winner is not None:
        gs.selels_result_state = "loss"
        gs.selels_mouth = "mouth_sad"
        gs.selels_reaction = "brows_down"
    else:
        gs.selels_result_state = "draw"
        gs.selels_mouth = "mouth_neutral"
        gs.selels_reaction = None
    gs.selels_reaction_dir = 1
    gs.selels_reaction_start = pygame.time.get_ticks()


def draw_selels_behind_board():
    """Draw a static Selels portrait with individually tunable facial layers."""
    if not _selels_is_in_current_match() or "body" not in gs.SELELS_IMAGES:
        return

    _update_selels_result_expression()
    ticks = pygame.time.get_ticks()
    board_scale = BOARD_WIDTH / 480.0
    body_config = SELELS_BODY_LAYOUT
    body_zoom = float(body_config.get("zoom", 1.0))
    body_width = max(1, int(round(278 * board_scale * body_zoom)))
    body_scale = body_width / 1239.0
    body_height = max(1, int(round(1269 * body_scale)))
    center_x = BOARD_X + BOARD_WIDTH // 2
    body_bottom = BOARD_Y + int(round(56 * board_scale))
    body_offset_x, body_offset_y = body_config.get("offset", (0, 0))
    body_x = int(round(center_x - body_width / 2 + body_offset_x * body_scale))
    body_y = int(round(body_bottom - body_height + body_offset_y * body_scale))

    body = _selels_scaled("body", (body_width, body_height))
    if body is None:
        return
    gs.screen.blit(body, (body_x, body_y))  # type: ignore[arg-type]

    # Natural blinks and all facial motion are controlled in selels_layout.py.
    blink_cfg = SELELS_ANIMATION_LAYOUT.get("blink", {})
    blink_period = max(1, int(blink_cfg.get("period_ms", 4700)))
    blink_phase = (ticks % blink_period) / float(blink_period)
    first_start, first_end = blink_cfg.get("first_window", (0.905, 0.965))
    second_start, second_end = blink_cfg.get("second_window", (0.975, 0.995))
    blink = 0.0
    if first_start <= blink_phase <= first_end:
        blink = math.sin(((blink_phase - first_start) / max(1e-6, first_end - first_start)) * math.pi)
    elif second_start <= blink_phase <= second_end:
        blink = math.sin(((blink_phase - second_start) / max(1e-6, second_end - second_start)) * math.pi)
        blink *= float(blink_cfg.get("second_strength", 0.65))
    eye_y_scale = 1.0 - float(blink_cfg.get("eye_close_strength", 0.88)) * blink

    brow_offsets = {"left_brow": (0.0, 0.0), "right_brow": (0.0, 0.0)}
    pupil_offsets = _selels_eye_motion(ticks)
    reaction = getattr(gs, "selels_reaction", None)
    reaction_age = ticks - getattr(gs, "selels_reaction_start", -10000)
    reaction_duration = max(1, int(SELELS_REACTION_DURATION))
    if reaction and 0 <= reaction_age <= reaction_duration:
        progress = reaction_age / reaction_duration
        bump = math.sin(progress * math.pi)
        brow_cfg = SELELS_ANIMATION_LAYOUT.get("brows", {})
        if reaction in ("brows_up", "brows_down"):
            selected = brow_cfg.get(reaction, {})
            for key in brow_offsets:
                dx, dy = selected.get(key, (0.0, 0.0))
                brow_offsets[key] = (float(dx) * bump, float(dy) * bump)
        elif reaction == "brows_asym":
            side = "left_up" if getattr(gs, "selels_reaction_dir", 1) >= 0 else "right_up"
            selected = brow_cfg.get("brows_asym", {}).get(side, {})
            for key in brow_offsets:
                dx, dy = selected.get(key, (0.0, 0.0))
                brow_offsets[key] = (float(dx) * bump, float(dy) * bump)
        elif reaction == "eyes_shift":
            pupil_cfg = SELELS_ANIMATION_LAYOUT.get("pupils", {})
            direction = getattr(gs, "selels_reaction_dir", 1)
            for key in ("left_pupil", "right_pupil"):
                shift = pupil_cfg.get(key, {}).get("eyes_shift", {"x": 0.0, "y": 0.0})
                dx = direction * float(shift.get("x", 0.0)) * bump
                dy = float(shift.get("y", 0.0)) * bump
                current = pupil_offsets.get(key, (0.0, 0.0))
                pupil_offsets[key] = _selels_clamp_pupil_offset(
                    key, (current[0] + dx, current[1] + dy)
                )

    # Brow offsets are screen-aligned; pupil offsets remain in each eye's local
    # coordinate frame until _selels_blit_pupil applies the eye rotation.
    brow_left_screen = tuple(value * body_scale for value in brow_offsets["left_brow"])
    brow_right_screen = tuple(value * body_scale for value in brow_offsets["right_brow"])

    _selels_blit_layer("left_brow", body_x, body_y, body_scale, brow_left_screen)
    _selels_blit_layer("right_brow", body_x, body_y, body_scale, brow_right_screen)

    if blink < float(blink_cfg.get("hide_pupils_at", 0.72)):
        _selels_blit_layer("left_eye", body_x, body_y, body_scale, height_scale=eye_y_scale)
        _selels_blit_layer("right_eye", body_x, body_y, body_scale, height_scale=eye_y_scale)
        _selels_blit_pupil("left_pupil", body_x, body_y, body_scale,
                           pupil_offsets.get("left_pupil", (0.0, 0.0)))
        _selels_blit_pupil("right_pupil", body_x, body_y, body_scale,
                           pupil_offsets.get("right_pupil", (0.0, 0.0)))
    else:
        # Hide pupils during a blink so they do not float over closed eyelids.
        _selels_blit_layer("left_eye", body_x, body_y, body_scale, height_scale=eye_y_scale)
        _selels_blit_layer("right_eye", body_x, body_y, body_scale, height_scale=eye_y_scale)

    # Every mouth variant has its own editable position/zoom/angle entry.
    if ticks < getattr(gs, "selels_laugh_until", 0):
        mouth_key = "mouth_smile_2"
    elif (gs.current_speaker == "selels" and gs.is_typing
          and gs.selels_talk_frame in (1, 2)):
        mouth_key = f"mouth_talking_{gs.selels_talk_frame}"
    else:
        mouth_key = getattr(gs, "selels_mouth", "mouth_neutral")
    if mouth_key not in gs.SELELS_IMAGES:
        mouth_key = "mouth_neutral"
    _selels_blit_layer(mouth_key, body_x, body_y, body_scale)

    # Restore a neutral mouth after laughter, unless the match result owns the face.
    if (getattr(gs, "selels_laugh_until", 0)
            and ticks >= gs.selels_laugh_until
            and gs.selels_result_state is None):
        gs.selels_laugh_until = 0
        gs.selels_mouth = "mouth_neutral"
