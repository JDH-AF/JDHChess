"""Shared evaluation-bar rendering for live games and Game Review."""
from __future__ import annotations

import chess
import pygame

from src.chess.move_evaluator import ChessMoveEvaluator
from src.audio.assets import font_eval_num


def _white_score_probability(white_eval: float | None) -> float:
    """Доля белых по той же кривой, что у меток и точности (+1.2 ~ 61%)."""
    if white_eval is None:
        return 0.5
    return ChessMoveEvaluator.cp_to_classification_score(white_eval * 100.0) / 100.0


def draw_evaluation_bar(
    surface: pygame.Surface,
    rect: pygame.Rect,
    white_eval: float | None,
    player_color: chess.Color,
    *,
    white_probability: float | None = None,
    mate_sign: int | None = None,
) -> None:
    """Draw a live/review bar, with the side on the board's bottom at the bottom.

    ``white_eval`` is always expressed from White's point of view, in pawns.
    ``None`` means no reliable score is available yet.
    """
    top_color = (35, 35, 35) if player_color == chess.WHITE else (235, 235, 235)
    bottom_color = (235, 235, 235) if player_color == chess.WHITE else (35, 35, 35)
    pygame.draw.rect(surface, top_color, rect)

    # WDL движка слишком крутая для человека (+1.5 выглядит как 93%),
    # поэтому высота всегда считается из оценки в пешках; мат - до края.
    if mate_sign:
        white_probability = 1.0 if mate_sign > 0 else 0.0
    else:
        white_probability = _white_score_probability(white_eval)
    bottom_probability = (
        white_probability if player_color == chess.WHITE else 1.0 - white_probability
    )
    bottom_h = max(0, min(rect.height, int(rect.height * bottom_probability)))
    if bottom_h > 0:
        bottom_rect = pygame.Rect(rect.x, rect.bottom - bottom_h, rect.width, bottom_h)
        pygame.draw.rect(surface, bottom_color, bottom_rect)

    pygame.draw.rect(surface, (100, 100, 100), rect, 2)

    if mate_sign is not None and mate_sign != 0:
        # M+/M- is reserved for an actual UCI mate score. A large centipawn
        # value is not, by itself, proof of a forced mate.
        eval_text = "M+" if mate_sign > 0 else "M-"
    elif white_eval is None:
        eval_text = "…"
    else:
        eval_text = f"{max(-9.9, min(9.9, white_eval)):+.1f}"

    text_surface = font_eval_num.render(eval_text, True, (150, 150, 155))
    text_rect = text_surface.get_rect(center=rect.center)
    bg_rect = text_rect.inflate(6, 6)
    bg_surface = pygame.Surface(bg_rect.size, pygame.SRCALPHA)
    pygame.draw.rect(bg_surface, (15, 15, 18, 190), bg_surface.get_rect(), border_radius=4)
    surface.blit(bg_surface, bg_rect.topleft)
    surface.blit(text_surface, text_rect)
