"""Thread-safe access to the bundled and user-supplied Polyglot opening books.

The primary UHO Pohl Polyglot book is stored in ``engine/opening_books/uho-pohl.bin``.
Additional Polyglot ``.bin`` books placed in ``engine/opening_books/`` are loaded too.
The legacy ``engine/book.bin`` remains enabled as a fallback, so the app combines
all available entries and marks a move as Book when it is present in any source.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional

import chess
import chess.polyglot

from src.core.settings import PROJECT_ROOT

_lock = threading.RLock()
_readers: dict[Path, object] = {}
_reader_error: Optional[str] = None


def _get_reader(path: Optional[str] = None):
    """Open a Polyglot book lazily and cache its memory map by absolute path."""
    global _reader_error
    requested = Path(path) if path else PROJECT_ROOT / "engine" / "opening_books" / "uho-pohl.bin"
    requested = requested.resolve()

    with _lock:
        cached = _readers.get(requested)
        if cached is not None:
            return cached
        if not requested.is_file():
            _reader_error = f"Opening book not found: {requested}"
            return None
        try:
            reader = chess.polyglot.open_reader(str(requested))
            _readers[requested] = reader
            _reader_error = None
            return reader
        except (OSError, ValueError, IndexError) as exc:
            _reader_error = f"Could not open Polyglot opening book: {exc}"
            return None


def _candidate_book_paths(path: Optional[str] = None):
    """User book first, then legacy book and any additional books in the folder."""
    root = PROJECT_ROOT
    engine_dir = root / "engine"
    candidates = []
    if path:
        candidates.append(Path(path))
    extra_dir = engine_dir / "opening_books"
    primary_book = extra_dir / "uho-pohl.bin"
    candidates.append(primary_book)
    if extra_dir.is_dir():
        candidates.extend(
            item for item in sorted(extra_dir.glob("*.bin")) if item != primary_book
        )
    # Old single-file book stays available as the final fallback.
    candidates.append(engine_dir / "opening_book.bin")
    candidates.append(engine_dir / "book.bin")

    seen = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved not in seen:
            seen.add(resolved)
            yield resolved


def book_entries(board: chess.Board, max_ply: int = 40, path: Optional[str] = None):
    """Return legal, positive-weight entries from all configured book files."""
    try:
        ply_limit = max(0, int(max_ply))
        if board is None or board.ply() >= ply_limit:
            return []
        legal_moves = set(board.legal_moves)
    except (AttributeError, TypeError, ValueError, OverflowError):
        return []

    valid_entries = []
    with _lock:
        for book_path in _candidate_book_paths(path):
            reader = _get_reader(str(book_path))
            if reader is None:
                continue
            try:
                entries = list(reader.find_all(board))
            except (KeyError, IndexError, OSError, ValueError, AttributeError):
                continue
            for entry in entries:
                try:
                    if entry.move in legal_moves and int(entry.weight) > 0:
                        valid_entries.append(entry)
                except (AttributeError, TypeError, ValueError):
                    continue
    return valid_entries


def book_move_candidates(board: chess.Board, max_ply: int = 40, path: Optional[str] = None):
    """Return unique legal moves with combined support from available Polyglot books.

    Multiple books can contain the same move. We keep the strongest entry weight
    and add a small consensus bonus rather than summing raw weights (which can
    otherwise let duplicate copies dominate the choice).
    """
    aggregate = {}
    for entry in book_entries(board, max_ply=max_ply, path=path):
        try:
            move = entry.move
            weight = max(1, int(entry.weight))
        except (AttributeError, TypeError, ValueError):
            continue
        item = aggregate.setdefault(move, {"move": move, "weight": 0.0, "support": 0})
        item["weight"] = max(float(item["weight"]), float(weight))
        item["support"] += 1

    candidates = []
    for item in aggregate.values():
        # Agreement across sources is useful evidence, but never outweighs a
        # substantially better native book weight.
        support_bonus = 1.0 + min(3, max(0, item["support"] - 1)) * 0.12
        candidates.append({
            "move": item["move"],
            "weight": item["weight"] * support_bonus,
            "support": item["support"],
        })
    candidates.sort(key=lambda item: (item["weight"], item["support"], item["move"].uci()), reverse=True)
    return candidates


def is_book_move(
    board: chess.Board,
    move: chess.Move,
    max_ply: int = 40,
    path: Optional[str] = None,
) -> bool:
    """True when this legal move appears in any configured opening source."""
    try:
        ply_limit = max(0, int(max_ply))
        if board is None or move is None or ply_limit == 0:
            return False
        if move not in board.legal_moves or board.ply() + 1 > ply_limit:
            return False
    except (AttributeError, TypeError, ValueError, OverflowError):
        return False

    # The curated Lichess opening lines are checked independently of Polyglot.
    # This ensures named theory still works when the downloaded Polyglot book
    # contains another repertoire or when its weights omit a legal continuation.
    try:
        from src.chess.opening_lines import is_known_line_move
        if is_known_line_move(board, move, max_ply=ply_limit):
            return True
    except (ImportError, AttributeError, TypeError, ValueError):
        pass

    return any(entry.move == move for entry in book_entries(board, ply_limit, path))


def opening_book_available(path: Optional[str] = None) -> bool:
    """Whether at least one configured Polyglot file opens successfully."""
    for candidate in _candidate_book_paths(path):
        if _get_reader(str(candidate)) is not None:
            return True
    return False


def opening_book_error() -> Optional[str]:
    with _lock:
        return _reader_error


def close_opening_book() -> None:
    """Close all cached memory maps (primarily useful for tests/shutdown)."""
    global _reader_error
    with _lock:
        for reader in list(_readers.values()):
            try:
                reader.close()
            except Exception:
                pass
        _readers.clear()
        _reader_error = None
