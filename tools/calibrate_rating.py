"""Сбор данных для эмпирической настройки таблиц оценки партии.

Запуск из папки проекта:
    python -m tools.calibrate_rating > calibration.jsonl
    python -m tools.fit_rating_tables calibration.jsonl

По умолчанию используется engine/stockfish.exe из проекта (на Windows).
Для другой установки задайте STOCKFISH_PATH. В таблицу попадают только
фактические уровни UCI_Elo движка, без синтетических случайных профилей.
"""
import json
import os
import random
import shutil
from pathlib import Path

import chess
import chess.engine

from src.ai import analysis as A
from src.chess.move_evaluator import ChessMoveEvaluator as E, MIN_RATED_WEIGHT
from src.core.settings import (
    PROJECT_ROOT,
    REVIEW_TIME, REVIEW_DEPTH, REVIEW_SEED_TIME, REVIEW_SEED_DEPTH,
    REVIEW_MULTIPV, REVIEW_CANDIDATE_COUNT, REVIEW_BOOK_PLIES,
    OPENING_BOOK_PATH,
)
from src.chess.opening_book import is_book_move

DEFAULT_ENGINE = PROJECT_ROOT / "engine" / "stockfish.exe"
ENGINE_PATH = os.environ.get("STOCKFISH_PATH") or (
    str(DEFAULT_ENGINE) if DEFAULT_ENGINE.is_file() else shutil.which("stockfish")
)
# Calibrate with broadly the same analysis budget used by Game Review.
# The script is intentionally an offline/long-running experiment, not part of
# normal gameplay; run it on the target Windows machine with the bundled engine.
ANALYSIS_LIMIT = chess.engine.Limit(time=REVIEW_TIME, depth=REVIEW_DEPTH)
SEED_LIMIT = chess.engine.Limit(time=REVIEW_SEED_TIME, depth=REVIEW_SEED_DEPTH)
PLAY_LIMIT = chess.engine.Limit(time=1.0, depth=20)

# Use only levels exposed by Stockfish UCI_Elo. Never assign a fabricated Elo
# to random-noise variants: those samples do not have a defensible ground truth.
LEVELS = [1350, 1700, 2000, 2300, 2600, 2900, 3190]
GAMES_PER_LEVEL = 12
MAX_PLIES = 90


def game(play_engine, analysis_engine, elo, plies=MAX_PLIES):
    play_engine.configure({"UCI_LimitStrength": True, "UCI_Elo": elo})
    board = chess.Board()
    for _ in range(4):
        board.push(random.choice(list(board.legal_moves)))
    start = len(board.move_stack)

    while not board.is_game_over() and len(board.move_stack) < plies:
        result = play_engine.play(board, PLAY_LIMIT)
        if result.move is None:
            break
        board.push(result.move)

    moves = list(board.move_stack[start:])
    replay = chess.Board()
    for move in board.move_stack[:start]:
        replay.push(move)

    stats = A.make_empty_move_stats()
    evaluated_plies = []
    for move in moves:
        color = replay.turn
        before = replay.copy()
        try:
            initial = analysis_engine.analyse(before, SEED_LIMIT, multipv=REVIEW_MULTIPV)
            evaluation = A._evaluate_move_fully(
                analysis_engine, before, move, color, ANALYSIS_LIMIT, initial,
                candidate_count=REVIEW_CANDIDATE_COUNT,
            )
            if evaluation is not None:
                evaluation = dict(evaluation)
                evaluation["is_book_move"] = is_book_move(
                    before, move, max_ply=REVIEW_BOOK_PLIES,
                    path=OPENING_BOOK_PATH,
                )
        except Exception:
            evaluation = None

        if evaluation is not None:
            category, _, _ = A._classify_evaluation(
                before, move, len(replay.move_stack) + 1, evaluation
            )
            if (
                not evaluation.get("neutral")
                and evaluation.get("comparison_mode") == "root_multpv"
            ):
                evaluated_plies.append((color, evaluation))
                best_win_pct = E.cp_to_classification_score(evaluation["best_cp"])
                actual_win_pct = E.cp_to_classification_score(evaluation["actual_cp"])
                win_pct_loss = E.win_percent_loss(
                    evaluation["best_cp"], evaluation["actual_cp"]
                )
                cp_loss = E.centipawn_loss(
                    evaluation["best_cp"], evaluation["actual_cp"],
                    evaluation["best_wp"], evaluation["actual_wp"],
                )
                weight = E.move_weight(
                    evaluation["best_wp"], evaluation["actual_wp"],
                    is_forced=before.legal_moves.count() <= 1,
                    is_book=(category == "Book"),
                    cp_loss=cp_loss,
                )
                side = stats[color]
                if weight > 0.0:
                    side["acc_sum"] += E.calculate_move_accuracy(
                        win_pct_loss, best_win_pct, actual_win_pct
                    )
                    side["cpl_sum"] += cp_loss
                    side["w_sum"] += 1.0
                    side["acc_count"] += 1
                    side["sample_count"] += 1

        replay.push(move)

    rows = []
    # The calibration sample is only valid when every played ply was analyzed
    # with the same comparable root search. Otherwise the position sequence
    # would contain gaps and could not be scored faithfully.
    if len(evaluated_plies) != len(moves):
        return rows

    if not evaluated_plies or evaluated_plies[0][0] != chess.WHITE:
        return rows
    first_color, first_evaluation = evaluated_plies[0]
    initial_cp_white = float(first_evaluation["best_cp"])
    position_win_percents = [E.cp_to_classification_score(initial_cp_white)]
    for color, evaluation in evaluated_plies:
        actual_cp = float(evaluation["actual_cp"])
        cp_white = actual_cp if color == chess.WHITE else -actual_cp
        position_win_percents.append(E.cp_to_classification_score(cp_white))
    game_accuracy = E.calculate_game_accuracy_by_positions(
        position_win_percents, starting_color=first_color
    )

    for color in (chess.WHITE, chess.BLACK):
        side = stats[color]
        weight = float(side.get("w_sum", 0.0))
        accuracy = game_accuracy.get(color)
        if weight < MIN_RATED_WEIGHT or accuracy is None:
            continue
        rows.append({
            "elo": elo,
            "n": int(side.get("sample_count", side.get("acc_count", 0))),
            "w": round(weight, 1),
            "acc": round(float(accuracy), 2),
            "acpl": round(float(side["cpl_sum"]) / weight, 1),
        })
    return rows


def main():
    if not ENGINE_PATH:
        raise SystemExit(
            "Stockfish not found. Put it at engine/stockfish.exe or set STOCKFISH_PATH."
        )
    random.seed(7)
    play_engine = analysis_engine = None
    try:
        play_engine = chess.engine.SimpleEngine.popen_uci(str(ENGINE_PATH))
        analysis_engine = chess.engine.SimpleEngine.popen_uci(str(ENGINE_PATH))
        analysis_engine.configure({"UCI_LimitStrength": False})

        for elo in LEVELS:
            for _ in range(GAMES_PER_LEVEL):
                for row in game(play_engine, analysis_engine, elo):
                    print(json.dumps(row), flush=True)
    finally:
        for engine in (analysis_engine, play_engine):
            if engine is not None:
                try:
                    engine.quit()
                except Exception:
                    pass


if __name__ == "__main__":
    main()
