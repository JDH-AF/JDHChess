"""Named-opening lines (Lichess chess-openings, CC0) as an extra Book source.

opening_lines.dat stores "<Polyglot position hash> <UCI move>" pairs. The
entries are checked against the exact position before the move, so transposed
positions work as well as the original move order.
"""
from pathlib import Path

from src.core.settings import PROJECT_ROOT

import chess
import chess.polyglot

_DATA_PATH = PROJECT_ROOT / "assets" / "data" / "opening_lines.dat"
_PAIRS = None


def _load():
    """Load valid hash/UCI pairs once; ignore blank or malformed rows safely."""
    global _PAIRS
    if _PAIRS is None:
        pairs = set()
        try:
            with open(_DATA_PATH, "r", encoding="utf-8") as fh:
                for line in fh:
                    fields = line.strip().split()
                    if not fields or fields[0].startswith("#"):
                        continue
                    if len(fields) != 2:
                        continue
                    hash_text, uci = fields
                    try:
                        position_hash = int(hash_text, 16)
                        if not 0 <= position_hash <= 0xFFFFFFFFFFFFFFFF:
                            continue
                        chess.Move.from_uci(uci)
                    except (TypeError, ValueError):
                        continue
                    pairs.add((position_hash, uci))
        except OSError as exc:
            print(f"[OpeningLines]> Не удалось загрузить {_DATA_PATH}: {exc}")
        _PAIRS = pairs
    return _PAIRS


def is_known_line_move(board_before, move, max_ply=40):
    """True only for a legal move recorded for this exact position and ply."""
    try:
        ply_limit = max(0, int(max_ply))
        if board_before is None or move is None or ply_limit == 0:
            return False
        ply = board_before.ply() + 1
        if ply > ply_limit or move not in board_before.legal_moves:
            return False
        key = chess.polyglot.zobrist_hash(board_before)
        return (key, move.uci()) in _load()
    except (AttributeError, TypeError, ValueError, OverflowError):
        return False
