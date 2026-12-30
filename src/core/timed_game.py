"""Связка часов, бота и игрового цикла."""
import random
import time

import pygame

from src.core import game_state as gs
from src.core.chess_clock import ChessClock, TIME_CONTROLS
from src.core.settings import (BOARD_X, BOARD_Y, BOARD_WIDTH,
                               GASTER_SPEECH_EVERY, JDH_SPEECH_EVERY,
                               gaster_good_phrases, gaster_bad_phrases,
                               jdh_good_phrases, jdh_bad_phrases)
from src.ai import timed_bot, bots
from src.audio.assets import font_ui_bold, custom_settings_font, custom_settings_small_font
from src.characters import dialogue
from src.characters.gaster_form import gaster_track_turn

_search = None
_session = None
menu_rects = {}
_speech = None          # поток, придумывающий реплику Гастера
_eval_wait_from = None


def active():
    return gs.match_clock is not None and not gs.bot_vs_bot


def flagged():
    return gs.match_clock is not None and gs.match_clock.flagged is not None


def game_ended():
    return gs.board.is_game_over() or gs.player_resigned or flagged()


def winner_on_time():
    """Кто выиграл по флажку; None, если сопернику нечем ставить мат."""
    side = not gs.match_clock.flagged
    return None if gs.board.has_insufficient_material(side) else side


def new_game():
    global _search
    timed_bot.cancel()
    _search = None
    global _speech, _eval_wait_from
    _speech = _eval_wait_from = None
    gs.match_clock = ChessClock(gs.time_control) if gs.time_control and not gs.bot_vs_bot else None


def update_clock():
    global _search
    if active() and not game_ended():
        gs.match_clock.tick(gs.board, paused=gs.player_animating or gs.gaster_animating)
    elif _search is not None:
        timed_bot.cancel()
        _search = None


def _evaluation_pending():
    """Ждать оценку хода игрока (для True Form), но не дольше 1.5 с."""
    global _eval_wait_from
    from src.core.main_loop import _move_evaluation_pending
    if not _move_evaluation_pending():
        return False
    _eval_wait_from = _eval_wait_from or time.monotonic()
    return time.monotonic() - _eval_wait_from < 1.5


def _character_turn():
    """True Form и реплики. Бот говорит, пока думает: часы не простаивают."""
    global _speech, _eval_wait_from
    _eval_wait_from = None
    bot_eval = gs.current_eval if not gs.player_color else -gs.current_eval
    if gs.selected_bot == 1:
        if not gaster_track_turn(-bot_eval) and gs.gaster_move_counter % GASTER_SPEECH_EVERY == 0:
            _speech = bots.start_gaster_think_thread()
    elif gs.selected_bot == 2:
        gs.jdh_move_counter += 1
        if gs.jdh_move_counter % JDH_SPEECH_EVERY == 0:
            kind = "good" if bot_eval >= 0 else "bad"
            phrases = jdh_good_phrases if bot_eval >= 0 else jdh_bad_phrases
            dialogue.trigger_dialogue(random.choice(phrases), speaker="jdh", phrase_kind=kind)


def _finish_speech():
    global _speech
    if _speech is None or _speech.is_alive():
        return
    _speech = None
    bot_eval = gs.current_eval if not gs.player_color else -gs.current_eval
    pool = gaster_good_phrases if bot_eval >= 0 else gaster_bad_phrases
    dialogue.trigger_dialogue(bots.think_result.get("phrase") or random.choice(pool))


def update_bot(dt):
    """Ход бота в партии с часами: вместо обычных веток с паузами."""
    global _search, _session
    from src.core.game_actions import finish_bot_move, apply_bot_move
    _finish_speech()
    if gs.gaster_animating:
        gs.gaster_anim_progress = min(1.0, gs.gaster_anim_progress + dt * 0.006)
        if gs.gaster_anim_progress >= 1.0:
            gs.gaster_animating = False
            apply_bot_move(gs.gaster_anim_move)
            gs.gaster_turn_state = "IDLE"
        return
    key = (gs.game_session_id, gs.board.fen())
    if _search is None or _session != key:
        if gs.selected_bot == 1 and _evaluation_pending():
            return
        _character_turn()
        remaining = gs.match_clock.remaining[gs.board.turn]
        _search = timed_bot.start(remaining, gs.match_clock.increment, gs.selected_bot)
        _session = key
        gs.gaster_turn_state = "MOVE_WAIT"
    elif not _search.is_alive():
        finish_bot_move(_search.move)
        _search = None
        gs.gaster_turn_state = "ANIMATING"


def _text(text, rect, color, font=font_ui_bold):
    surf = font.render(text, True, color)
    gs.screen.blit(surf, surf.get_rect(center=rect.center))


def draw_clocks():
    if not active():
        return
    for color, y in ((not gs.player_color, BOARD_Y - 29),
                     (gs.player_color, BOARD_Y + BOARD_WIDTH + 5)):
        rect = pygame.Rect(BOARD_X + BOARD_WIDTH - 110, y, 110, 25)
        left = gs.match_clock.remaining[color]
        running = gs.board.turn == color and not game_ended()
        back = (120, 30, 30) if left < 15 else ((70, 90, 70) if running else (40, 40, 48))
        pygame.draw.rect(gs.screen, back, rect, border_radius=5)
        _text(gs.match_clock.text(left), rect, (240, 240, 245))


def draw_format_picker():
    """Окно выбора формата после клика по боту."""
    menu_rects.clear()
    if gs.format_pick is None:
        return
    shade = pygame.Surface(gs.screen.get_size(), pygame.SRCALPHA)
    shade.fill((0, 0, 0, 165))
    gs.screen.blit(shade, (0, 0))
    keys = list(TIME_CONTROLS)
    panel = pygame.Rect(0, 0, 520, 130 + 46 * ((len(keys) + 1) // 2) + 20)
    panel.center = gs.screen.get_rect().center
    pygame.draw.rect(gs.screen, (36, 36, 43), panel, border_radius=12)
    pygame.draw.rect(gs.screen, (170, 55, 55), panel, 3, border_radius=12)
    _text("ФОРМАТ ПАРТИИ", pygame.Rect(panel.x, panel.y + 15, panel.w, 30),
          (245, 245, 250), custom_settings_font)

    def button(key, rect):
        hover = rect.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(gs.screen, (110, 35, 35) if hover else (52, 54, 65), rect, border_radius=7)
        pygame.draw.rect(gs.screen, (215, 60, 60) if hover else (84, 88, 105), rect, 1, border_radius=7)
        _text(TIME_CONTROLS[key][0], rect, (240, 240, 245))
        menu_rects[key] = rect

    button(None, pygame.Rect(panel.x + 25, panel.y + 62, panel.w - 50, 38))
    for i, key in enumerate(keys[1:]):
        button(key, pygame.Rect(panel.x + 25 + (i % 2) * 240, panel.y + 110 + (i // 2) * 46, 230, 38))
    _text("Клик мимо окна или Esc — назад",
          pygame.Rect(panel.x, panel.bottom - 28, panel.w, 20), (145, 150, 164),
          custom_settings_small_font)


def picker_click(pos):
    """Вернуть id бота, если формат выбран; иначе None (окно при промахе закрывается)."""
    bot_id = gs.format_pick
    for key, rect in menu_rects.items():
        if rect.collidepoint(pos):
            gs.time_control, gs.format_pick = key, None
            return bot_id
    gs.format_pick = None
    return None
