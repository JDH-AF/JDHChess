"""Small, bounded positional preferences for the named chess personalities."""
from __future__ import annotations

import chess

from src.core.settings import PIECE_VALUES

# Multipliers are intentionally modest: engine evaluation remains authoritative.
STYLE_WEIGHTS = {
    "gaster": {"defense": 1.55, "attack": 0.35, "center": 0.65, "development": 0.55},
    "jdh": {"defense": 0.80, "attack": 0.95, "center": 1.30, "development": 1.25},
    "selels": {"defense": 0.70, "attack": 1.45, "center": 0.75, "development": 0.90},
}

_CENTER_SQUARES = tuple(chess.parse_square(name) for name in ("d4", "e4", "d5", "e5"))


def _exposure(board: chess.Board, color: chess.Color) -> float:
    """Estimate vulnerable non-king material without pretending to solve tactics."""
    exposure = 0.0
    for square, piece in board.piece_map().items():
        if piece.color != color or piece.piece_type == chess.KING:
            continue
        attackers = len(board.attackers(not color, square))
        if not attackers:
            continue
        defenders = len(board.attackers(color, square))
        if attackers > defenders:
            exposure += float(PIECE_VALUES.get(piece.piece_type, 0)) * min(
                1.0, 0.35 + 0.25 * (attackers - defenders)
            )
    return exposure


def _central_control(board: chess.Board, color: chess.Color) -> float:
    return sum(min(2, len(board.attackers(color, square))) for square in _CENTER_SQUARES)


def _king_zone_pressure(board: chess.Board, color: chess.Color) -> float:
    king_square = board.king(color)
    if king_square is None:
        return 0.0
    pressure = 0.0
    for square in chess.SQUARES:
        if chess.square_distance(king_square, square) <= 1:
            pressure += min(2, len(board.attackers(not color, square))) * 0.5
    return pressure


def move_preference_bonus(board: chess.Board, move: chess.Move, style: str) -> float:
    """Return a bounded centipawn-like preference bonus for one legal move."""
    weights = STYLE_WEIGHTS.get(str(style or "").lower())
    if not weights or move not in board.legal_moves:
        return 0.0

    color = board.turn
    enemy = not color
    before_own_exposure = _exposure(board, color)
    before_enemy_exposure = _exposure(board, enemy)
    before_center = _central_control(board, color)
    before_king_pressure = _king_zone_pressure(board, color)
    before_enemy_king_pressure = _king_zone_pressure(board, enemy)
    after = board.copy(stack=False)
    moving_piece = board.piece_at(move.from_square)
    after.push(move)

    defensive_gain = before_own_exposure - _exposure(after, color)
    attacking_gain = _exposure(after, enemy) - before_enemy_exposure
    center_gain = _central_control(after, color) - before_center
    king_safety_gain = before_king_pressure - _king_zone_pressure(after, color)
    enemy_king_pressure_gain = (
        _king_zone_pressure(after, enemy) - before_enemy_king_pressure
    )

    development = 0.0
    if moving_piece and moving_piece.piece_type in (chess.KNIGHT, chess.BISHOP):
        home_rank = 0 if color == chess.WHITE else 7
        if chess.square_rank(move.from_square) == home_rank:
            development = 1.0
    castling = 1.0 if board.is_castling(move) else 0.0

    score = (
        defensive_gain * weights["defense"] * 5.0
        + king_safety_gain * weights["defense"] * 3.0
        + attacking_gain * weights["attack"] * 4.0
        + enemy_king_pressure_gain * weights["attack"] * 3.0
        + center_gain * weights["center"] * 2.5
        + development * weights["development"] * 2.0
        + castling * weights["defense"] * 3.0
    )
    return max(-28.0, min(28.0, score))
