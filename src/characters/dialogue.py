"""Диалоговая система Gaster, JDH, Selels и Jevil."""
import random
import pygame
import chess
from src.core import game_state as gs
from src.core.settings import *
from src.audio.assets import get_char_positions, gaster_font
from src.audio.audio import speech_channel, selels_speech_channel


SELELS_GOOD_PHRASES = [
    "Well, well... a diamond hiding in plain sight.",
    "Whatever.",
    "There you are. I knew you had something precious to lose.",
    "A clean capture. Shiny things really do find their way to me.",
    "Keep playing like that and you might become my favorite find.",
    "Oh, that glimmer? That's the sound of a target getting closer.",
]

SELELS_BAD_PHRASES = [
    "Careful. Even diamonds crack under enough pressure.",
    "A stubborn little gem. This could take a moment.",
    "You slipped away this time. I do love a challenge.",
    "Not quite the sparkle I was expecting. Try again.",
    "Ah, that`s nothing.",
    "Freak.",
]

SELELS_OPENING_PHRASES = [
    "Oh? A new face. Let's see if there's a diamond underneath.",
    "There you are. I've been looking for a worthy little treasure.",
]
def trigger_dialogue(phrase, force_reset=True, speaker="gaster", phrase_kind=None):
    # Stop the previous Selels sample when a new line/speaker takes over.
    if selels_speech_channel is not None:
        try:
            selels_speech_channel.stop()
        except pygame.error:
            pass
    gs.current_phrase = phrase
    gs.current_speaker = speaker
    box_x = WIN_W // 2 - 50
    box_w = WIN_W - box_x - 30
    gs.gaster_positions = get_char_positions(gs.current_phrase, gaster_font, box_x, 20, box_w)
    if force_reset:
        gs.gaster_char_count = 0     
        gs.char_timer = 0
        gs.is_typing = True
        gs.phrase_timer = 3500       
        gs.jdh_talk_timer = 0.0
        gs.jdh_talk_frame = 0

        # --- иногда JDH "играет лицом" под реплику: брови/глаза чуть двигаются ---
        gs.jdh_reaction = None
        if speaker == "jdh" and phrase_kind in ("good", "bad") and random.random() < 0.5:
            if phrase_kind == "bad":
                gs.jdh_reaction = "brows_up_down"
            else:
                gs.jdh_reaction = random.choice(["brows_asym", "eyes_shift"])
            gs.jdh_reaction_dir = random.choice([-1, 1])
            gs.jdh_reaction_start = pygame.time.get_ticks()
        if speaker == "selels":
            gs.selels_talk_timer = 0.0
            gs.selels_talk_frame = 0
            gs.selels_laugh_until = 0
            gs.selels_blip_timer = 0.0
            if phrase_kind == "good":
                gs.selels_mouth = "mouth_smile_1"
                gs.selels_reaction = random.choice(["brows_up", "eyes_shift", "brows_asym"])
            elif phrase_kind == "bad":
                gs.selels_mouth = "mouth_angry"
                gs.selels_reaction = random.choice(["brows_down", "eyes_shift"])
            else:
                gs.selels_mouth = "mouth_playful" if random.random() < 0.25 else "mouth_neutral"
                gs.selels_reaction = random.choice(["eyes_shift", "brows_asym", None])
            gs.selels_reaction_dir = random.choice([-1, 1])
            gs.selels_reaction_start = pygame.time.get_ticks()


JEVIL_PLACEHOLDER_PHRASES = (
    "CHAOS, CHAOS! LET'S PLAY A GAME!",
    "I CAN DO ANYTHING!!",
    "UEE HEE HEE! YOUR MOVE, YOUR MOVE!",
    "LET THE GAMES BEGIN!",
)


def _start_jevil_voice_loop():
    """Loop the short Jevil voice sample continuously while his text is typing."""
    voice = gs.JEVIL_SOUNDS.get("voice")
    if voice is None or speech_channel is None:
        return
    try:
        if pygame.time.get_ticks() < getattr(gs, "jevil_voice_resume_after", 0):
            return
        if not speech_channel.get_busy():
            speech_channel.play(voice, loops=-1)
    except pygame.error:
        pass


def speak_jevil(phrase=None):
    """Show a Jevil line and play a matching clip when one is available."""
    if phrase is None:
        phrase = random.choice(JEVIL_PLACEHOLDER_PHRASES)
    trigger_dialogue(phrase, speaker="jevil")
    upper = phrase.upper()
    if "UEE HEE HEE" in upper:
        trigger_jevil_laugh()
        return phrase

    sound_key = None
    if "CHAOS, CHAOS" in upper:
        sound_key = "chaos"
    elif "I CAN DO ANYTHING" in upper:
        sound_key = "anything"

    if speech_channel is not None:
        speech_channel.stop()
    gs.jevil_special_audio_until = 0
    gs.jevil_voice_resume_after = 0
    phrase_sound = gs.JEVIL_SOUNDS.get(sound_key) if sound_key else None
    if phrase_sound is not None:
        try:
            clip_ms = int(phrase_sound.get_length() * 1000)
        except (AttributeError, pygame.error, TypeError, ValueError):
            clip_ms = 0
        now = pygame.time.get_ticks()
        gs.jevil_special_audio_until = now + max(0, clip_ms)
        gs.jevil_voice_resume_after = gs.jevil_special_audio_until
        try:
            if speech_channel is not None:
                speech_channel.play(phrase_sound)
            else:
                phrase_sound.play()
        except pygame.error:
            pass
    else:
        _start_jevil_voice_loop()
    return phrase


def trigger_jevil_laugh():
    """Play a laugh variant and run ordinary -> laugh -> ordinary -> laugh face frames."""
    now = pygame.time.get_ticks()
    gs.jevil_laugh_sequence_start = now
    gs.jevil_face_until = now + JEVIL_FACE_LAUGH_MS
    laugh_variants = [gs.JEVIL_SOUNDS[key] for key in ("laugh", "laugh_alt")
                      if gs.JEVIL_SOUNDS.get(key) is not None]
    laugh = random.choice(laugh_variants) if laugh_variants else None
    try:
        laugh_duration_ms = int(laugh.get_length() * 1000) if laugh is not None else 0
    except (AttributeError, pygame.error, TypeError, ValueError):
        laugh_duration_ms = 0
    gs.jevil_special_audio_until = now + max(0, laugh_duration_ms)
    gs.jevil_voice_resume_after = max(gs.jevil_face_until, gs.jevil_special_audio_until)
    if laugh is not None:
        try:
            if speech_channel is not None:
                speech_channel.stop()
                speech_channel.play(laugh)
            else:
                laugh.play()
        except pygame.error:
            # Keep the face animation and sound synchronized even if channel 1
            # is unavailable; Pygame can route the clip through a free mixer channel.
            try:
                laugh.play()
            except pygame.error:
                pass


def trigger_selels_laugh():
    """Play Selels's dedicated laugh instead of a text line."""
    now = pygame.time.get_ticks()
    laugh = gs.selels_sounds.get("laugh")
    try:
        duration_ms = int(laugh.get_length() * 1000) if laugh is not None else 950
    except (AttributeError, pygame.error, TypeError, ValueError):
        duration_ms = 950

    gs.current_speaker = "selels"
    gs.current_phrase = ""
    gs.gaster_positions = []
    gs.gaster_char_count = 0
    gs.is_typing = False
    gs.phrase_timer = 0
    gs.selels_talk_timer = 0.0
    gs.selels_talk_frame = 0
    gs.selels_mouth = "mouth_smile_2"
    gs.selels_laugh_until = now + max(700, duration_ms)
    gs.selels_reaction = "brows_up"
    gs.selels_reaction_dir = 1
    gs.selels_reaction_start = now

    laugh_channel = selels_speech_channel or speech_channel
    if laugh_channel is not None:
        try:
            laugh_channel.stop()
            if laugh is not None:
                laugh_channel.play(laugh)
        except pygame.error:
            pass
    elif laugh is not None:
        try:
            laugh.play()
        except pygame.error:
            pass


def react_selels_after_move(bot_color=None):
    """Occasionally let Selels comment or laugh after her tactical move."""
    gs.selels_move_counter += 1
    # Most of the time she keeps her gaze steady/down at the board. Occasionally,
    # after a move, play one short glance or eye-roll and then return to idle.
    if random.random() < SELELS_EYE_ACTION_CHANCE:
        gs.selels_eye_action = random.choice(["roll_up", "side_to_side"])
        gs.selels_eye_action_start = pygame.time.get_ticks()
        gs.selels_eye_action_dir = random.choice([-1, 1])
    if random.random() < SELELS_LAUGH_CHANCE:
        trigger_selels_laugh()
        return
    if gs.selels_move_counter % SELELS_SPEECH_EVERY != 0:
        return

    # current_eval is White-relative. Selels plays the side opposite the player.
    selels_is_white = (gs.player_color == chess.BLACK) if bot_color is None else bool(bot_color)
    selels_eval = gs.current_eval if selels_is_white else -gs.current_eval
    phrase_kind = "good" if selels_eval >= 0 else "bad"
    phrase_pool = SELELS_GOOD_PHRASES if phrase_kind == "good" else SELELS_BAD_PHRASES
    trigger_dialogue(random.choice(phrase_pool), speaker="selels", phrase_kind=phrase_kind)


def update_dialogue(dt):
    if gs.is_typing:
        gs.char_timer += dt
        # Time the short voice blips independently from the typewriter cadence.
        # This gives a stable ~60 ms interval instead of 43 ms character-step multiples.
        if (gs.current_speaker == "selels" and gs.gaster_char_count > 0
                and gs.selels_voice_pool):
            gs.selels_blip_timer += dt
            if gs.selels_blip_timer >= SELELS_BLIP_INTERVAL_MS:
                gs.selels_blip_timer %= SELELS_BLIP_INTERVAL_MS
                blip_channel = selels_speech_channel or speech_channel
                if blip_channel is not None:
                    try:
                        blip_channel.stop()
                        blip_channel.play(random.choice(gs.selels_voice_pool))
                    except pygame.error:
                        pass
        if gs.char_timer >= char_delay:
            added = int(gs.char_timer // char_delay)
            gs.gaster_char_count = min(gs.gaster_char_count + added, len(gs.gaster_positions))
            gs.char_timer %= char_delay
            if gs.current_speaker == "jevil":
                # Exact phrase clips and laughs take priority; only resume the
                # generic voice loop after the active special clip has ended.
                _start_jevil_voice_loop()
            elif gs.current_speaker == "selels":
                # Selels's blips are scheduled above at a fixed 60 ms interval.
                pass
            else:
                active_pool = gs.jdh_voice_pool if gs.current_speaker == "jdh" else gs.voice_pool
                if active_pool and speech_channel is not None and not speech_channel.get_busy():
                    speech_channel.play(random.choice(active_pool))

            if gs.gaster_char_count >= len(gs.gaster_positions):
                gs.is_typing = False
                # Jevil's exact phrase clips may outlast the typewriter animation.
                special_audio_until = getattr(gs, "jevil_special_audio_until", 0)
                special_jevil_clip_still_playing = (
                    gs.current_speaker == "jevil"
                    and pygame.time.get_ticks() < special_audio_until
                )
                if gs.current_speaker != "selels":
                    if speech_channel is not None and not special_jevil_clip_still_playing:
                        speech_channel.stop()

        # раз в 0.2 сек переключаем спрайт тела JDH: обычное -> talking1 -> talking2 -> обычное...
        if gs.current_speaker == "jdh":
            gs.jdh_talk_timer += dt
            if gs.jdh_talk_timer >= JDH_TALK_FRAME_MS:
                gs.jdh_talk_timer %= JDH_TALK_FRAME_MS
                gs.jdh_talk_frame = (gs.jdh_talk_frame + 1) % 3
        elif gs.current_speaker == "selels":
            gs.selels_talk_timer += dt
            if gs.selels_talk_timer >= SELELS_TALK_FRAME_MS:
                gs.selels_talk_timer %= SELELS_TALK_FRAME_MS
                gs.selels_talk_frame = (gs.selels_talk_frame % 2) + 1
    elif gs.current_phrase:
        # A previous implementation stopped any busy Jevil speech channel as soon
        # as typing ended, which also cut off the laugh clip. Keep that clip alive
        # until its own playback window has elapsed.
        now = pygame.time.get_ticks()
        special_audio_until = getattr(gs, "jevil_special_audio_until", 0)
        if (speech_channel is not None and gs.current_speaker == "jevil"
                and speech_channel.get_busy() and now >= special_audio_until):
            speech_channel.stop()
        gs.phrase_timer -= dt
        if gs.phrase_timer <= 0:
            gs.current_phrase = ""   
    else:
        gs.jdh_talk_timer = 0.0
        gs.jdh_talk_frame = 0
        gs.selels_talk_timer = 0.0
        gs.selels_talk_frame = 0
