"""Character-specific opening preferences backed by editable PGN repertoires.

Unlike a move-number script, this module indexes every PGN position by its
Polyglot Zobrist hash. Exact positions (including transpositions) can therefore
match, while an unfamiliar reply simply produces no candidate and leaves the
normal engine search in control.
"""
from __future__ import annotations

import math
import random
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Optional

import chess
import chess.pgn
import chess.polyglot

from src.core.settings import PROJECT_ROOT

_REPERTOIRE_DIR = PROJECT_ROOT / "opening_repertoires"
_LOCK = threading.RLock()
_CACHE: dict[str, dict[int, dict[chess.Move, "_CandidateData"]]] = {}
_LOAD_ERRORS: dict[str, list[str]] = {}

# The limits are measured against the engine's best unrestricted move.
# Signature lines have their own bounded budget and a chance gate; this lets
# Selels occasionally play a deliberate gambit without weakening every move.
PROFILE_POLICY = {
    "gaster": {
        "max_ply": 36,
        "quality_window_cp": 85.0,
        "signature_window_cp": 0.0,
        "signature_probability": 0.0,
    },
    "jdh": {
        "max_ply": 38,
        "quality_window_cp": 115.0,
        "signature_window_cp": 0.0,
        "signature_probability": 0.0,
    },
    "selels": {
        "max_ply": 40,
        "quality_window_cp": 155.0,
        "signature_window_cp": 320.0,
        "signature_probability": 0.35,
    },
}


@dataclass
class _CandidateData:
    weight: float = 0.0
    signature: bool = False
    openings: set[str] = field(default_factory=set)
    eco: set[str] = field(default_factory=set)


def _walk_game(node, board, weight, signature_plies, opening, eco, index, errors, game_no):
    """Index legal PGN branches, marking only specifically tagged signature plies."""
    for child in node.variations:
        move = child.move
        if move not in board.legal_moves:
            errors.append(
                f"game {game_no} ({opening or 'unnamed'}): illegal move {move} "
                f"after {board.fen()}"
            )
            continue

        position_key = chess.polyglot.zobrist_hash(board)
        move_data = index.setdefault(position_key, {}).setdefault(move, _CandidateData())
        move_data.weight += max(1.0, float(weight))
        is_signature = (board.ply() + 1) in signature_plies
        move_data.signature = move_data.signature or is_signature
        if opening:
            move_data.openings.add(opening)
        if eco:
            move_data.eco.add(eco)

        next_board = board.copy(stack=False)
        next_board.push(move)
        _walk_game(child, next_board, weight, signature_plies, opening, eco,
                   index, errors, game_no)


def _load_profile(profile: str):
    profile = str(profile or "").strip().lower()
    if profile not in PROFILE_POLICY:
        return {}

    with _LOCK:
        if profile in _CACHE:
            return _CACHE[profile]

        index: dict[int, dict[chess.Move, _CandidateData]] = {}
        errors: list[str] = []
        source = _REPERTOIRE_DIR / f"{profile}.pgn"
        if not source.is_file():
            errors.append(f"repertoire file not found: {source}")
        else:
            try:
                with source.open("r", encoding="utf-8-sig") as handle:
                    game_no = 0
                    while True:
                        game = chess.pgn.read_game(handle)
                        if game is None:
                            break
                        game_no += 1
                        if game.errors:
                            errors.extend(
                                f"game {game_no}: {error}" for error in game.errors
                            )
                        weight_text = game.headers.get("Weight", "100")
                        try:
                            weight = max(1.0, min(500.0, float(weight_text)))
                        except (TypeError, ValueError):
                            weight = 100.0
                        signature_plies = set()
                        raw_signature_plies = game.headers.get("SignaturePly", "")
                        for token in raw_signature_plies.replace(";", ",").split(","):
                            token = token.strip()
                            if token.isdigit():
                                signature_plies.add(int(token))
                        opening = game.headers.get("Opening", "")
                        eco = game.headers.get("ECO", "")
                        _walk_game(
                            game, game.board(), weight, signature_plies, opening, eco,
                            index, errors, game_no,
                        )
            except (OSError, UnicodeError) as exc:
                errors.append(f"could not read {source}: {exc}")

        _CACHE[profile] = index
        _LOAD_ERRORS[profile] = errors
        if errors:
            print(f"[Opening Repertoire/{profile}] {len(errors)} issue(s): {errors[0]}")
        return index


def repertoire_candidates(board: chess.Board, profile: str):
    """Return legal preferred moves for this exact position, including transpositions."""
    if board is None:
        return []
    policy = PROFILE_POLICY.get(str(profile or "").lower())
    if not policy:
        return []
    try:
        if board.ply() >= int(policy["max_ply"]):
            return []
        key = chess.polyglot.zobrist_hash(board)
        data = _load_profile(profile).get(key, {})
        legal = set(board.legal_moves)
    except (AttributeError, TypeError, ValueError, OverflowError):
        return []

    candidates = []
    for move, item in data.items():
        if move in legal:
            candidates.append({
                "move": move,
                "weight": item.weight,
                "signature": item.signature,
                "openings": tuple(sorted(item.openings)),
                "eco": tuple(sorted(item.eco)),
            })
    candidates.sort(key=lambda item: (item["weight"], item["move"].uci()), reverse=True)
    return candidates[:12]


def select_repertoire_move(
    board: chess.Board,
    profile: str,
    scores: Mapping[chess.Move, float],
    best_cp: float,
    rng=None,
):
    """Choose a book continuation only when the engine says it is acceptable.

    `scores` contains evaluations from the side-to-move's point of view. A
    signature line is considered only for the corresponding PGN continuation,
    within its own risk window, and only after the profile's probability gate.
    """
    if not scores:
        return None
    policy = PROFILE_POLICY.get(str(profile or "").lower())
    if not policy:
        return None
    rng = rng or random

    candidates = repertoire_candidates(board, profile)
    normal_pool = []
    signature_pool = []
    for candidate in candidates:
        move = candidate["move"]
        cp = scores.get(move)
        if cp is None:
            continue
        try:
            gap = max(0.0, float(best_cp) - float(cp))
        except (TypeError, ValueError):
            continue
        record = (candidate, float(cp), gap)
        if candidate["signature"]:
            if gap <= float(policy["signature_window_cp"]):
                signature_pool.append(record)
        elif gap <= float(policy["quality_window_cp"]):
            normal_pool.append(record)

    signature_chance = float(policy["signature_probability"])
    if signature_pool and rng.random() < signature_chance:
        pool = signature_pool
    elif normal_pool:
        pool = normal_pool
    else:
        return None

    # Prefer lines deliberately given more repertoire weight, but still vary
    # among comparable continuations instead of following a single hard script.
    weights = []
    for candidate, _cp, gap in pool:
        quality_weight = math.exp(-min(700.0, gap / 75.0))
        weights.append(max(0.01, float(candidate["weight"])) * quality_weight)
    chosen = rng.choices(pool, weights=weights, k=1)[0][0]
    return chosen["move"]


def repertoire_load_errors(profile: Optional[str] = None):
    """Return PGN parse/legality issues for diagnostics and validation tools."""
    if profile:
        _load_profile(profile)
        return list(_LOAD_ERRORS.get(str(profile).lower(), []))
    for name in PROFILE_POLICY:
        _load_profile(name)
    return {name: list(_LOAD_ERRORS.get(name, [])) for name in PROFILE_POLICY}


def clear_repertoire_cache():
    """Clear parsed PGN indexes (primarily for tests and repertoire editing)."""
    with _LOCK:
        _CACHE.clear()
        _LOAD_ERRORS.clear()
