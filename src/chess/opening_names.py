"""Recognise named chess openings from legal position hashes.

The catalogue is deliberately separate from Polyglot move books: it stores
human-readable ECO labels and common plans, while the Polyglot books answer
whether a particular move is present in opening theory.  Position hashes make
recognition resilient to transpositions.
"""
from __future__ import annotations

import csv
import io
import threading
from pathlib import Path
from typing import Optional

import chess
import chess.pgn
import chess.polyglot

from src.core.settings import PROJECT_ROOT

_CATALOG_DIR = PROJECT_ROOT / "opening_repertoires"
_LOCK = threading.RLock()
_INDEX: Optional[dict[int, list[dict]]] = None
_LOAD_ERRORS: list[str] = []


def _canonical_family(name: str) -> str:
    """Normalise older PGN spellings and abbreviated family tags."""
    raw = str(name or "").split(":", 1)[0].split(",", 1)[0].strip()
    key = raw.casefold().replace("defence", "defense")
    aliases = {
        "sicilian": "Sicilian Defense",
        "sicilian defense": "Sicilian Defense",
        "caro-kann": "Caro-Kann Defense",
        "caro-kann defense": "Caro-Kann Defense",
        "scandinavian": "Scandinavian Defense",
        "scandinavian defense": "Scandinavian Defense",
        "pirc": "Pirc Defense",
        "pirc defense": "Pirc Defense",
        "modern": "Modern Defense",
        "modern defense": "Modern Defense",
        "grunfeld": "Grunfeld Defense",
        "grunfeld defense": "Grunfeld Defense",
        "king's indian": "King's Indian Defense",
        "king's indian defense": "King's Indian Defense",
        "nimzo-indian": "Nimzo-Indian Defense",
        "nimzo-indian defense": "Nimzo-Indian Defense",
        "queen's indian": "Queen's Indian Defense",
        "queen's indian defense": "Queen's Indian Defense",
        "dutch": "Dutch Defense",
        "dutch defense": "Dutch Defense",
    }
    if key.startswith("queen's gambit"):
        return "Queen's Gambit"
    return aliases.get(key, raw)


def _family_from_name(name: str) -> str:
    """Infer a canonical broad family for older PGNs without a Family tag."""
    return _canonical_family(name)


def _add(index: dict[int, list[dict]], board: chess.Board, *, family: str,
         name: str, eco: str, exact: bool, ply: int) -> None:
    if not name:
        return
    key = chess.polyglot.zobrist_hash(board)
    candidate = {
        "family": family or name,
        "name": name,
        "eco": eco,
        "exact": bool(exact),
        "catalog_ply": int(ply),
    }
    bucket = index.setdefault(key, [])
    if candidate not in bucket:
        bucket.append(candidate)


def _load_index() -> dict[int, list[dict]]:
    global _INDEX, _LOAD_ERRORS
    with _LOCK:
        if _INDEX is not None:
            return _INDEX

        index: dict[int, list[dict]] = {}
        errors: list[str] = []
        games = []
        base_positions: dict[str, set[int]] = {}
        paths = []
        if _CATALOG_DIR.is_dir():
            paths = sorted(
                [*_CATALOG_DIR.glob("*.pgn"), *_CATALOG_DIR.glob("*.tsv")]
            )

        def register_game(path_name, game_number, game, name, family_header, eco):
            if game.errors:
                errors.extend(
                    f"{path_name}, game {game_number}: {error}"
                    for error in game.errors
                )
            name = str(name or "").strip()
            family = _canonical_family(str(family_header or name).strip())
            eco = str(eco or "").strip()
            moves = list(game.mainline_moves())
            if not name or not moves:
                return
            games.append((path_name, game_number, family, name, eco, moves))
            # A family line has the same name as the family tag.  TSV files
            # infer Family from the part of the Lichess opening name before ':'.
            if name.casefold().replace("defence", "defense") == family.casefold():
                board = game.board()
                legal = True
                for move in moves:
                    if move not in board.legal_moves:
                        legal = False
                        break
                    board.push(move)
                if legal:
                    base_positions.setdefault(family, set()).add(
                        chess.polyglot.zobrist_hash(board)
                    )

        # First pass: identify the position at which each family actually
        # begins.  Without this pass a Ruy Lopez line would be mislabelled as
        # Ruy Lopez already after 1.e4 e5, before Bb5 has been played.
        # PGN is convenient for hand-maintained entries; TSV is supported for
        # the full Lichess ECO catalogue (eco, name, pgn columns).
        for path in paths:
            try:
                with path.open("r", encoding="utf-8-sig", newline="") as handle:
                    if path.suffix.casefold() == ".tsv":
                        reader = csv.DictReader(handle, delimiter="\t")
                        for game_number, row in enumerate(reader, start=1):
                            name = str(row.get("name", "") or "").strip()
                            pgn_text = str(row.get("pgn", "") or "").strip()
                            if not name or not pgn_text:
                                continue
                            game = chess.pgn.read_game(io.StringIO(pgn_text))
                            if game is None:
                                errors.append(f"{path.name}, row {game_number}: missing PGN game")
                                continue
                            family_header = _family_from_name(name)
                            register_game(
                                path.name, game_number, game, name, family_header,
                                row.get("eco", ""),
                            )
                    else:
                        game_number = 0
                        while True:
                            game = chess.pgn.read_game(handle)
                            if game is None:
                                break
                            game_number += 1
                            register_game(
                                path.name, game_number, game,
                                game.headers.get("Opening", ""),
                                game.headers.get("Family", ""),
                                game.headers.get("ECO", ""),
                            )
            except (OSError, UnicodeError, csv.Error) as exc:
                errors.append(f"{path.name}: {exc}")

        # Second pass: carry a family label only after its defining position
        # has appeared on the line.  More specific variation names are added
        # only at their actual endpoint.
        for path_name, game_number, family, name, eco, moves in games:
            board = chess.Board()
            family_active = False
            for move in moves:
                if move not in board.legal_moves:
                    errors.append(
                        f"{path_name}, game {game_number}: illegal move {move.uci()}"
                    )
                    break
                board.push(move)
                position_hash = chess.polyglot.zobrist_hash(board)
                if position_hash in base_positions.get(family, set()):
                    family_active = True
                if family_active:
                    _add(index, board, family=family, name=family,
                         eco=eco, exact=False, ply=board.ply())
            else:
                _add(index, board, family=family, name=name,
                     eco=eco, exact=True, ply=board.ply())

        _INDEX = index
        _LOAD_ERRORS = errors
        if errors:
            print(f"[OpeningNames]> {len(errors)} catalogue issue(s): {errors[0]}")
        return _INDEX


def identify_opening(board: chess.Board) -> Optional[dict]:
    """Return the best known ECO name for ``board`` or ``None``.

    The returned mapping contains ``name``, ``family``, ``eco`` and
    ``catalog_ply``.  Exact variation endpoints take precedence over generic
    family prefixes.  If a position has several transposed names, the most
    specific title wins deterministically.
    """
    if board is None:
        return None
    try:
        matches = _load_index().get(chess.polyglot.zobrist_hash(board), ())
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None
    if not matches:
        return None

    exact_matches = [item for item in matches if item["exact"]]
    if exact_matches:
        selected = max(
            exact_matches,
            key=lambda item: (
                len(item["name"].split(":", 1)[-1]),
                len(item["name"]),
                item["eco"],
            ),
        )
    else:
        # When many future variations share the same opening prefix, report
        # the base family's ECO rather than an arbitrary deepest branch code.
        selected = min(matches, key=lambda item: (item["eco"] or "ZZZ", item["family"]))
    return dict(selected)


def identify_opening_after_move(board: chess.Board, move: chess.Move) -> Optional[dict]:
    """Identify the opening reached after a legal move from ``board``."""
    if board is None or move is None:
        return None
    try:
        if move not in board.legal_moves:
            return None
        after = board.copy(stack=False)
        after.push(move)
        return identify_opening(after)
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


def opening_name_load_errors() -> list[str]:
    _load_index()
    with _LOCK:
        return list(_LOAD_ERRORS)


def clear_opening_names_cache() -> None:
    """Clear the parsed catalogue (for tests and development-time reloads)."""
    global _INDEX, _LOAD_ERRORS
    with _LOCK:
        _INDEX = None
        _LOAD_ERRORS = []
