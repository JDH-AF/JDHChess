"""Геометрия доски и визуальные координаты."""
import chess
import pygame
from src.core import game_state as gs
from src.core.settings import (
    BOARD_X, BOARD_Y, SQ_SIZE,
    COLOR_LIGHT_GASTER, COLOR_DARK_GASTER,
    COLOR_LIGHT_JDH, COLOR_DARK_JDH,
    COLOR_LIGHT_JEVIL, COLOR_DARK_JEVIL,
    COLOR_LIGHT_CLASSIC, COLOR_DARK_CLASSIC,
)
def get_board_theme_colors():
    """Возвращает (light, dark) цвета доски в зависимости от выбранного бота:
    Gaster - серая, JDH - оранжево-чёрная, Jevil - бледно-фиолетовая/чёрная,
    Custom Bot - классическая ч/б."""
    if gs.selected_bot == 1:
        return COLOR_LIGHT_GASTER, COLOR_DARK_GASTER
    elif gs.selected_bot == 2:
        return COLOR_LIGHT_JDH, COLOR_DARK_JDH
    elif gs.selected_bot == 4:
        return COLOR_LIGHT_JEVIL, COLOR_DARK_JEVIL
    else:
        return COLOR_LIGHT_CLASSIC, COLOR_DARK_CLASSIC

def get_board_coords(sq):
    f = chess.square_file(sq)
    r = chess.square_rank(sq)
    if gs.player_color == chess.BLACK:
        return 7 - f, r
    return f, 7 - r
def get_square_from_mouse(mx, my):
    c = (mx - BOARD_X) // SQ_SIZE
    r = (my - BOARD_Y) // SQ_SIZE
    if gs.player_color == chess.BLACK:
        f = 7 - c
        rank = r
    else:
        f = c
        rank = 7 - r
    if 0 <= f <= 7 and 0 <= rank <= 7:
        return chess.square(f, rank)
    return None

def get_review_mouse_pos():
    mx, my = pygame.mouse.get_pos()
    return (mx, my + gs.review_scroll_offset)
