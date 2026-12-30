"""Анализ позиции и Game Review в фоновых потоках."""
import math
import os
import time
import threading
from collections import deque
from contextlib import nullcontext
from pathlib import Path
import chess
import chess.engine
from src.core import game_state as gs
from src.core.settings import *
from src.chess.move_evaluator import ChessMoveEvaluator
from src.chess.opening_book import is_book_move as _is_book_move
from src.chess.move_explanations import explain_move as _explain_move


# --- Правило 50 ходов и движок ---
# python-chess передаёт Stockfish ВСЮ историю ходов, поэтому движок знает счётчик
# полуходов без взятий/ходов пешек. При счётчике >= 99-100 Stockfish считает любую
# позицию ничьей и даже не рассматривает мат в 1 (оценка 0.00 у всех ходов). Игра
# не присуждает ничью по правилу 50 ходов, поэтому для движка счётчик ограничен.
# None - отключить и отдавать движку доску как есть.
FIFTY_MOVE_CLOCK_CAP = 60


def _engine_board(board):
    """Доска для движка: тот же ход и позиция, но счётчик 50 ходов не выше CAP.

    Последние CAP ходов истории сохраняются, чтобы движок видел повторения.
    """
    cap = FIFTY_MOVE_CLOCK_CAP
    if cap is None or board.halfmove_clock <= cap:
        return board
    moves = list(board.move_stack)
    k = min(int(cap), len(moves))
    if k == 0:
        probe = board.copy(stack=False)
        probe.halfmove_clock = int(cap)
        return probe
    tmp = board.copy(stack=True)
    for _ in range(k):
        tmp.pop()
    tmp.halfmove_clock = 0
    probe = chess.Board(tmp.fen(en_passant="fen"), chess960=board.chess960)
    for mv in moves[-k:]:
        probe.push(mv)
    return probe


def _analyse(engine, board, limit, **kwargs):
    return engine.analyse(_engine_board(board), limit, **kwargs)


def _play(engine, board, limit, **kwargs):
    return engine.play(_engine_board(board), limit, **kwargs)


def _engine_context(engine):
    """Lock shared game engines, but let independent review engines search in parallel."""
    shared = (gs.engine_stockfish, gs.engine_reckless, gs.engine)
    if any(engine is item for item in shared if item is not None) and gs.engine_lock is not None:
        return gs.engine_lock
    return nullcontext()


def _configure_engine_for_analysis(engine):
    """Use unbiased full-strength settings for reviews, regardless of the last bot persona."""
    supported = getattr(engine, "options", {})
    config = {}
    if "UCI_LimitStrength" in supported:
        config["UCI_LimitStrength"] = False
    if "Skill Level" in supported:
        config["Skill Level"] = 20
    if "Contempt" in supported:
        config["Contempt"] = 0
    if config:
        try:
            engine.configure(config)
        except Exception as exc:
            # Review can continue on engines with partially compatible UCI options.
            print(f"[Analysis]> Не удалось сбросить ограничения движка: {exc}")

# Book labels and metric exclusions require an exact move hit in one of the
# bundled opening databases, not merely an early move number.
_BOOK_MAX_PLY = max(0, int(REVIEW_BOOK_PLIES))

def make_empty_move_stats():
    return {
        chess.WHITE: {
            "counts": {name: 0 for name, _, _ in REVIEW_ROWS},
            "acc_sum": 0.0, "acc_count": 0, "cpl_sum": 0.0, "w_sum": 0.0,
            "sample_count": 0, "classified_count": 0,
            "excluded_forced": 0, "unscored_count": 0,
        },
        chess.BLACK: {
            "counts": {name: 0 for name, _, _ in REVIEW_ROWS},
            "acc_sum": 0.0, "acc_count": 0, "cpl_sum": 0.0, "w_sum": 0.0,
            "sample_count": 0, "classified_count": 0,
            "excluded_forced": 0, "unscored_count": 0,
        },
    }




def skill_to_elo(skill):
    skill = max(0, min(20, int(skill)))
    return SKILL_TO_ELO_TABLE[skill]

def elo_to_skill(elo):
    # Находим ближайший по значению уровень Skill Level для заданного Эло
    best_skill, best_diff = 0, None
    for s, e in enumerate(SKILL_TO_ELO_TABLE):
        diff = abs(e - elo)
        if best_diff is None or diff < best_diff:
            best_skill, best_diff = s, diff
    return best_skill
def _cp_to_winpercent(cp):
    """Единая конвертация оценки, чтобы все модули использовали одну шкалу."""
    return ChessMoveEvaluator.cp_to_expected_score(cp)


def _pov_score_to_cp_wp(pov_score, ply=30):
    """Совместимый фасад единого преобразования оценки движка."""
    cp, wp, _, _ = ChessMoveEvaluator.pov_score_to_cp_wp(pov_score, ply=ply)
    return cp, wp


def _white_mate_sign(is_mate, mate_in, cp_white):
    """Return +1/-1 only for a real mate score, otherwise None."""
    if not is_mate:
        return None
    # Mate(0) can mean either MateGiven or the side-to-move being mated.
    # The signed CP-equivalent disambiguates that edge case.
    return 1 if float(cp_white) >= 0.0 else -1


def _mate_to_white_pov(mate_in, color_moved):
    """Convert a mover-relative mate distance to White's point of view."""
    if mate_in is None:
        return None
    try:
        return mate_in if color_moved == chess.WHITE else -mate_in
    except TypeError:
        return mate_in


def _board_from_review_record(record):
    """Rebuild a review position with its move stack, including repetition history."""
    prefix = record.get("moves_before_uci")
    root_fen = record.get("root_fen")
    if isinstance(prefix, (list, tuple)) and root_fen:
        try:
            board = chess.Board(str(root_fen))
            for uci in prefix:
                move = chess.Move.from_uci(str(uci))
                if move not in board.legal_moves:
                    raise ValueError(f"Illegal move in review history: {uci}")
                board.push(move)
            # Use the reconstructed stack only if it represents the exact
            # position recorded for this ply.
            if board.fen() == str(record.get("fen_before", "")):
                return board
        except (ValueError, TypeError, AssertionError):
            pass
    return chess.Board(record["fen_before"])


def calculate_move_accuracy(wp_loss, best_wp=50.0, actual_wp=50.0):
    """Совместимый фасад: единая формула теперь живёт в ChessMoveEvaluator.

    best_wp/actual_wp раньше не пробрасывались, и «решённая» зона не работала.
    """
    return ChessMoveEvaluator.calculate_move_accuracy(wp_loss, best_wp, actual_wp)


def estimate_game_rating(acpl, accuracy=None, weight=None):
    """Совместимый фасад: единая формула теперь живёт в ChessMoveEvaluator."""
    return ChessMoveEvaluator.estimate_game_rating(acpl, accuracy, weight)


def _evaluate_played_move(engine, board_before, move, color_moved, limit, info_list):
    """Оценивает сыгранный ход из позиции ДО хода.

    Если ход уже есть в MultiPV, используем его оценку из того же поиска.
    Иначе ограничиваем поиск этим ходом через root_moves=[move], вместо
    сравнения оценки до хода с отдельным, более глубоким поиском после хода.
    PV возвращается без самого сыгранного хода — в позиции после хода первым
    должен быть ответ соперника.
    """
    move_info = None
    pv_starts_with_move = False

    for entry in info_list or []:
        pv = entry.get("pv", [])
        if pv and pv[0] == move and entry.get("score") is not None:
            move_info = entry
            pv_starts_with_move = True
            break

    if move_info is None:
        try:
            with _engine_context(engine):
                move_info = _analyse(engine, board_before, limit, root_moves=[move])
            pv = move_info.get("pv", [])
            pv_starts_with_move = bool(pv and pv[0] == move)
        except Exception:
            # Совместимость с движками/обёртками, не поддерживающими root_moves.
            board_after = board_before.copy()
            board_after.push(move)
            with _engine_context(engine):
                move_info = _analyse(engine, board_after, limit)
            pv_starts_with_move = False

    if not move_info or move_info.get("score") is None:
        board_after = board_before.copy()
        board_after.push(move)
        with _engine_context(engine):
            move_info = _analyse(engine, board_after, limit)
        pv_starts_with_move = False

    cp, wp, is_mate, mate_in = ChessMoveEvaluator.pov_score_to_cp_wp(
        move_info["score"].pov(color_moved), ply=board_before.ply()  # type: ignore
    )
    pv = move_info.get("pv", [])
    if pv_starts_with_move and pv and pv[0] == move:
        reply_pv = pv[1:]
    else:
        reply_pv = pv

    return cp, wp, is_mate, mate_in, reply_pv



def _normalise_info_list(result):
    if not result:
        return []
    return result if isinstance(result, list) else [result]


def _analyse_root_candidates(engine, board_before, candidate_moves, color_moved, limit):
    """Analyse a small candidate set from the SAME root position and search.

    MultiPV entries from an unrestricted search and a separately forced search
    can have very different depths. Restricting one MultiPV search to the top
    candidate moves plus the played move makes their evaluations comparable.
    """
    candidate_moves = list(dict.fromkeys(candidate_moves))
    if not candidate_moves:
        return None

    try:
        with _engine_context(engine):
            result = _analyse(engine, 
                board_before,
                limit,
                multipv=len(candidate_moves),
                root_moves=candidate_moves,
            )
    except Exception:
        return None

    scored = {}
    for entry in _normalise_info_list(result):
        pv = entry.get("pv", [])
        if not pv or entry.get("score") is None:
            continue
        root_move = pv[0]
        if root_move not in candidate_moves:
            continue
        cp, wp, is_mate, mate_in = ChessMoveEvaluator.pov_score_to_cp_wp(
            entry["score"].pov(color_moved), ply=board_before.ply()  # type: ignore
        )
        scored[root_move] = {
            "move": root_move,
            "entry": entry,
            "cp": cp,
            "wp": wp,
            "is_mate": is_mate,
            "mate": mate_in,
        }

    if not scored:
        return None

    # Evaluations are expressed from the mover's perspective; higher CP is
    # better. Mate scores are mapped to equivalent values by the evaluator.
    ordered = sorted(scored.values(), key=lambda item: item["cp"], reverse=True)
    return {"ordered": ordered, "by_move": scored, "candidate_moves": candidate_moves}


def _evaluate_candidate_set(
    engine,
    board_before,
    played_move,
    color_moved,
    limit,
    initial_info_list=None,
    candidate_moves=None,
    candidate_count=3,
):
    """Return best/second/played evaluations and the played move's reply PV."""
    initial_info_list = _normalise_info_list(initial_info_list)
    if candidate_moves is None:
        candidate_moves = []
        # A shallow MultiPV search can miss the eventual best move. Final
        # review asks for a wider shortlist; live evaluation keeps the smaller
        # default so that it remains responsive during a game.
        try:
            candidate_count = max(1, int(candidate_count))
        except (TypeError, ValueError):
            candidate_count = 3
        for entry in (initial_info_list or [])[:candidate_count]:
            pv = entry.get("pv", [])
            if pv and pv[0] in board_before.legal_moves and pv[0] not in candidate_moves:
                candidate_moves.append(pv[0])
        if played_move in board_before.legal_moves and played_move not in candidate_moves:
            candidate_moves.append(played_move)

    candidate_moves = [m for m in dict.fromkeys(candidate_moves) if m in board_before.legal_moves]
    if played_move not in candidate_moves:
        candidate_moves.append(played_move)

    result = _analyse_root_candidates(
        engine, board_before, candidate_moves, color_moved, limit
    )
    if result and played_move in result["by_move"]:
        ordered = result["ordered"]
        # One scored line is enough only when the position really has one
        # legal move. Otherwise it cannot establish which move was best.
        if len(ordered) < 2 and board_before.legal_moves.count() > 1:
            result = None

    if result and played_move in result["by_move"]:
        ordered = result["ordered"]
        best = ordered[0]
        second = ordered[1] if len(ordered) > 1 else None
        actual = result["by_move"][played_move]
        pv = actual["entry"].get("pv", [])
        reply_pv = pv[1:] if pv and pv[0] == played_move else pv
        return {
            "best_move": best["move"],
            "best_cp": best["cp"],
            "best_wp": best["wp"],
            "is_m_before": best["is_mate"],
            "m_before": best["mate"],
            "second_cp": second["cp"] if second else None,
            "actual_cp": actual["cp"],
            "actual_wp": actual["wp"],
            "is_m_after": actual["is_mate"],
            "m_after": actual["mate"],
            "reply_pv": reply_pv,
            "best_pv": list(best["entry"].get("pv", [])),
            "candidate_moves": result["candidate_moves"],
            "scored_candidate_count": len(result["by_move"]),
            "comparison_mode": "root_multpv",
            "best_depth": best["entry"].get("depth"),
            "best_seldepth": best["entry"].get("seldepth"),
            "actual_depth": actual["entry"].get("depth"),
            "actual_seldepth": actual["entry"].get("seldepth"),
            "search_time": max(
                float(item["entry"].get("time", 0.0) or 0.0)
                for item in ordered
            ),
        }

    # Compatibility fallback for engines that do not support root_moves + MultiPV.
    base_infos = _normalise_info_list(initial_info_list)
    if not base_infos or base_infos[0].get("score") is None:
        return None

    top_info = base_infos[0]
    top_pv = top_info.get("pv", [])
    best_move = top_pv[0] if top_pv else None
    best_cp, best_wp, is_m_before, m_before = ChessMoveEvaluator.pov_score_to_cp_wp(
        top_info["score"].pov(color_moved), ply=board_before.ply()  # type: ignore
    )
    second_cp = None
    if len(base_infos) > 1 and base_infos[1].get("score") is not None:
        second_cp, _, _, _ = ChessMoveEvaluator.pov_score_to_cp_wp(
            base_infos[1]["score"].pov(color_moved), ply=board_before.ply()  # type: ignore
        )

    actual_cp, actual_wp, is_m_after, m_after, reply_pv = _evaluate_played_move(
        engine, board_before, played_move, color_moved, limit, base_infos
    )
    fallback_candidates = list(candidate_moves)
    if best_move is not None and best_move not in fallback_candidates:
        fallback_candidates.insert(0, best_move)
    return {
        "best_move": best_move,
        "best_cp": best_cp,
        "best_wp": best_wp,
        "is_m_before": is_m_before,
        "m_before": m_before,
        "second_cp": second_cp,
        "actual_cp": actual_cp,
        "actual_wp": actual_wp,
        "is_m_after": is_m_after,
        "m_after": m_after,
        "reply_pv": reply_pv,
        "best_pv": list(top_pv),
        "candidate_moves": fallback_candidates,
        "scored_candidate_count": None,
        "comparison_mode": "separate_search_fallback",
        "best_depth": top_info.get("depth"),
        "best_seldepth": top_info.get("seldepth"),
        "actual_depth": None,
        "actual_seldepth": None,
        "search_time": float(top_info.get("time", 0.0) or 0.0),
    }


def _deeper_limit(limit):
    """Build a modest verification search for possible Mistakes/Blunders."""
    kwargs = {}
    current_time = getattr(limit, "time", None)
    current_depth = getattr(limit, "depth", None)
    if current_time is not None:
        kwargs["time"] = max(0.65, float(current_time) * 1.6)
    if current_depth is not None:
        kwargs["depth"] = max(18, int(current_depth) + 3)
    if not kwargs:
        kwargs["time"] = 0.8
    return chess.engine.Limit(**kwargs)


def _discover_best_root_move(engine, board_before, color_moved, limit):
    """Run an unrestricted probe so the seed MultiPV cannot lock out a better move."""
    try:
        with _engine_context(engine):
            info = _analyse(engine, board_before, limit, multipv=1)
        entries = _normalise_info_list(info)
        if not entries:
            return None
        pv = entries[0].get("pv", [])
        if pv and pv[0] in board_before.legal_moves:
            return pv[0]
    except Exception as exc:
        print(f"[Review]> Не удалось расширить список кандидатов: {exc}")
    return None


def _discovery_limit(limit):
    """A bounded unrestricted probe; the final comparison still shares one search."""
    time_budget = getattr(limit, "time", None)
    depth_budget = getattr(limit, "depth", None)
    probe_time = float(REVIEW_DISCOVERY_TIME)
    if time_budget is not None:
        probe_time = min(probe_time, max(0.6, float(time_budget) * 0.35))
    kwargs = {"time": probe_time}
    if depth_budget is not None:
        kwargs["depth"] = max(16, min(int(REVIEW_DISCOVERY_DEPTH), int(depth_budget)))
    return chess.engine.Limit(**kwargs)


def _seed_shortlist_is_unstable(info_list, color_moved, final_best_move):
    """Check whether the shallow shortlist needs a global second opinion.

    A stable clear leader can proceed directly to the final root comparison.
    If the deeper shortlist changes leaders or the seed's top two are nearly
    tied, an unrestricted probe is worthwhile to catch a move missed by the
    shallow MultiPV without paying for that probe on every position.
    """
    entries = [
        entry for entry in _normalise_info_list(info_list)
        if entry.get("pv") and entry.get("score") is not None
    ]
    if not entries:
        return True
    seed_best_move = entries[0]["pv"][0]
    if seed_best_move != final_best_move:
        return True
    if len(entries) < 2:
        return False
    first_cp = ChessMoveEvaluator.pov_score_to_cp_wp(
        entries[0]["score"].pov(color_moved)
    )[0]
    second_cp = ChessMoveEvaluator.pov_score_to_cp_wp(
        entries[1]["score"].pov(color_moved)
    )[0]
    return max(0.0, first_cp - second_cp) <= float(REVIEW_CANDIDATE_STABILITY_CP)


def _extend_sacrifice_pv(engine, board_before, move, reply_pv):
    """Extend an exchange line until its leaf is terminal or quiescent.

    The ordinary root PV may stop while the side to move is in check or can
    still capture. A short search from that leaf resolves those exchanges;
    if the bounded extension cannot reach a quiet leaf, the sacrifice checker
    will fail closed rather than infer a material loss from a truncated line.
    """
    line = board_before.copy()
    if move not in line.legal_moves:
        return None
    line.push(move)
    completed = []

    for reply in reply_pv or []:
        if reply not in line.legal_moves:
            return None
        completed.append(reply)
        line.push(reply)
        if line.is_game_over(claim_draw=False):
            return completed

    if ChessMoveEvaluator._pv_endpoint_is_resolved(line):
        return completed

    for _ in range(max(0, int(SACRIFICE_EXTENSION_MAX_SEARCHES))):
        try:
            ext_limit = chess.engine.Limit(
                depth=int(SACRIFICE_EXTENSION_DEPTH),
                time=float(SACRIFICE_EXTENSION_TIME),
            )
            with _engine_context(engine):
                info = _analyse(engine, line, ext_limit)
        except Exception:
            return completed
        extra_pv = list((info or {}).get("pv", []) or [])
        if not extra_pv:
            return completed

        old_length = len(completed)
        for reply in extra_pv:
            if reply not in line.legal_moves:
                break
            completed.append(reply)
            line.push(reply)
            if line.is_game_over(claim_draw=False):
                return completed
            if ChessMoveEvaluator._pv_endpoint_is_resolved(line):
                return completed
        if len(completed) == old_length:
            break

    return completed


def _prepare_sacrifice_pv(engine, board_before, move, evaluation):
    """Resolve a newly exposed material target before verifying a sacrifice."""
    board_after = board_before.copy()
    board_after.push(move)
    targets = ChessMoveEvaluator._new_material_offer_targets(
        board_before, move, board_after, board_before.turn
    )
    if not targets or board_after.is_game_over(claim_draw=False):
        return bool(targets)
    resolved = _extend_sacrifice_pv(
        engine, board_before, move, evaluation.get("reply_pv", [])
    )
    if resolved is not None:
        evaluation["reply_pv"] = resolved
    return True


def _special_flags(board_before, move, color_moved, ev):
    """Detect material offers and mark whether the played move is engine-best."""
    board_after = board_before.copy()
    board_after.push(move)
    reply_pv = ev.get("reply_pv")
    sacrifice_material_loss = ChessMoveEvaluator.piece_sacrifice_material_loss(
        board_before, move, color_moved, board_after,
        reply_pv if reply_pv else None,
        is_mate_after=bool(ev.get("is_m_after")),
        mate_after=ev.get("m_after"),
    )
    return {
        "sacrifice_verified": sacrifice_material_loss is not None,
        "sacrifice_material_loss": sacrifice_material_loss,
    }

def _evaluate_move_fully(
    engine, board_before, move, color_moved, limit, info_list,
    candidate_count=3,
):
    """Deep review with a common root comparison and targeted special checks."""
    try:
        candidate_count = max(1, int(candidate_count))
    except (TypeError, ValueError):
        candidate_count = 4

    info_list = _normalise_info_list(info_list)
    candidate_moves = []
    for entry in info_list[:candidate_count]:
        pv = entry.get("pv", [])
        if pv and pv[0] in board_before.legal_moves and pv[0] not in candidate_moves:
            candidate_moves.append(pv[0])
    if move in board_before.legal_moves and move not in candidate_moves:
        candidate_moves.append(move)

    if not candidate_moves:
        discovered = _discover_best_root_move(
            engine, board_before, color_moved, _discovery_limit(limit)
        )
        if discovered is not None:
            candidate_moves.append(discovered)
    if move in board_before.legal_moves and move not in candidate_moves:
        candidate_moves.append(move)

    evaluation = _evaluate_candidate_set(
        engine, board_before, move, color_moved, limit, info_list,
        candidate_moves=candidate_moves,
    )
    if evaluation is None:
        return None

    def _verify_sacrifice_line(ev):
        cp_drop = max(0.0, ev["best_cp"] - ev["actual_cp"])
        wp_drop = ChessMoveEvaluator.win_percent_loss(
            ev["best_cp"], ev["actual_cp"]
        )
        near_window = (
            cp_drop <= float(BRILLIANT_MAX_CP_LOSS) + float(BRILLIANT_SEARCH_CP_MARGIN)
            and wp_drop <= float(BRILLIANT_MAX_CLASSIFICATION_LOSS)
            + float(BRILLIANT_SEARCH_CLASSIFICATION_MARGIN)
        )
        if not near_window:
            return False
        return _prepare_sacrifice_pv(engine, board_before, move, ev)

    sacrifice_probe_needed = _verify_sacrifice_line(evaluation)
    flags = _special_flags(board_before, move, color_moved, evaluation)
    cp_drop = max(0.0, evaluation["best_cp"] - evaluation["actual_cp"])
    win_pct_drop = ChessMoveEvaluator.win_percent_loss(
        evaluation["best_cp"], evaluation["actual_cp"]
    )
    large_drop = cp_drop >= 100.0 or win_pct_drop >= 6.0
    candidate_set_unstable = _seed_shortlist_is_unstable(
        info_list, color_moved, evaluation.get("best_move")
    )
    special_candidate = (
        flags["sacrifice_verified"]
        or (evaluation.get("best_move") is not None and move == evaluation["best_move"])
        or sacrifice_probe_needed
        or candidate_set_unstable
    )

    if large_drop or special_candidate:
        stronger_limit = _deeper_limit(limit)
        candidates = list(evaluation.get("candidate_moves") or candidate_moves)
        discovered = _discover_best_root_move(
            engine, board_before, color_moved, _discovery_limit(stronger_limit)
        )
        if discovered is not None and discovered not in candidates:
            candidates.insert(0, discovered)
        deeper = _evaluate_candidate_set(
            engine, board_before, move, color_moved, stronger_limit,
            candidate_moves=candidates,
        )
        if deeper is not None:
            evaluation = deeper
            sacrifice_probe_needed = _verify_sacrifice_line(evaluation)
            flags = _special_flags(board_before, move, color_moved, evaluation)

    evaluation = dict(evaluation)
    evaluation.update(flags)
    return evaluation

def _neutral_evaluation():
    """Нейтральная оценка на случай сбоя движка: не выдумываем ошибку."""
    return {
        "best_move": None, "best_cp": 0.0, "best_wp": 50.0,
        "is_m_before": False, "m_before": None,
        "second_cp": None,
        "actual_cp": 0.0, "actual_wp": 50.0,
        "is_m_after": False, "m_after": None,
        "reply_pv": [], "candidate_moves": [],
        "sacrifice_verified": False, "sacrifice_material_loss": None,
        "neutral": True,   # заглушка: в точность/рейтинг не входит (вес 0)
    }


def _classify_evaluation(board_before, move, ply_count, ev):
    return ChessMoveEvaluator.classify_move(
        board_before=board_before,
        move=move,
        ply_count=ply_count,
        best_move=ev["best_move"],
        best_cp=ev["best_cp"],
        actual_cp=ev["actual_cp"],
        second_cp=ev["second_cp"],
        is_mate_before=ev["is_m_before"],
        is_mate_after=ev["is_m_after"],
        mate_before=ev["m_before"],
        mate_after=ev["m_after"],
        sacrifice_material_loss=ev.get("sacrifice_material_loss"),
        book_max_ply=_BOOK_MAX_PLY,
        is_book_move=bool(ev.get("is_book_move", False)),
    )


def _move_review_comment(board_before, move, ev, category):
    """Delegate human-readable analysis to the opening-aware coach module."""
    try:
        return _explain_move(board_before, move, ev, category)
    except Exception as exc:
        # Commentary is optional: a heuristic bug must never stop Game Review.
        print(f"[Review Explanation]> Не удалось объяснить ход {move}: {exc}")
        return "The engine prefers a different continuation in this position."


def _live_eval_task_is_current(task, *, require_latest_move=False):
    """Reject results from a previous game/timeline or an older played move."""
    if not isinstance(task, dict):
        return True
    try:
        if int(task.get("session_id", gs.game_session_id)) != int(gs.game_session_id):
            return False
        if int(task.get("eval_generation", gs.live_eval_generation)) != int(gs.live_eval_generation):
            return False
        if require_latest_move and int(task.get("ply_count", -1)) != len(gs.move_history):
            return False
    except (TypeError, ValueError):
        return False
    return True


def queue_current_position_evaluation():
    """Queue a fresh two-stage live evaluation for the current board position."""
    global _live_eval_engine_obj
    if not gs.evaluate_moves:
        return
    # A new move makes an in-flight deep evaluation obsolete.  Close the
    # dedicated evaluator process so the worker can immediately move on to the
    # fresh quick pass instead of waiting for the old search's time limit.
    if _live_eval_deep_active and _live_eval_engine_obj is not None:
        try:
            close_engine = getattr(_live_eval_engine_obj, "close", None)
            if callable(close_engine):
                close_engine()
                _live_eval_engine_obj = None
        except Exception as stop_exc:
            print(f"[MoveEval]> Не удалось остановить устаревший глубокий поиск: {stop_exc}")
    try:
        request = {
            "kind": "position",
            "fen": gs.board.fen(),
            "root_fen": gs.board.root().fen(),
            "moves_before_uci": [move.uci() for move in gs.board.move_stack],
            "session_id": gs.game_session_id,
            "eval_generation": gs.live_eval_generation,
        }
        # Prioritize a newly requested position over stale queued evaluations.
        gs.eval_task_queue.appendleft(request)
    except Exception as exc:
        print(f"[MoveEval]> Не удалось поставить текущую позицию в очередь: {exc}")


def start_eval_worker():
    """Запускает единственный фоновый воркер оценки ходов."""
    old_thread = gs.eval_worker_thread
    if old_thread is not None and old_thread.is_alive():
        return old_thread

    def worker():
        while True:
            if gs.eval_task_queue:
                gs.is_evaluating = True
                try:
                    task = gs.eval_task_queue.popleft()
                except IndexError:
                    # A new game may clear pending tasks between the check and
                    # pop; retry instead of letting the background worker die.
                    gs.is_evaluating = False
                    continue

                # A position-only request refreshes the bar immediately when it
                # is enabled (or at the beginning of a new game). It is separate
                # from played-move classification and can be safely discarded if
                # the board has already changed while Stockfish was thinking.
                if isinstance(task, dict) and task.get("kind") == "position":
                    try:
                        if not gs.evaluate_moves or not _live_eval_task_is_current(task):
                            continue
                        position_fen = str(task.get("fen", ""))
                        eng = _live_eval_engine()
                        if not eng or not position_fen:
                            continue
                        position_board = _board_from_review_record({
                            "fen_before": position_fen,
                            "root_fen": task.get("root_fen"),
                            "moves_before_uci": task.get("moves_before_uci"),
                        })
                        # Position-only requests can become obsolete while they
                        # wait behind another engine search.  Skip them instead
                        # of spending time evaluating a board that is no longer visible.
                        if (gs.board.fen() != position_fen
                                or not _live_eval_task_is_current(task)):
                            continue
                        # Stage 1: a deliberately cheap preview.  It is published
                        # before the longer search starts, so the bar never has
                        # to wait for a full-strength evaluation to show a value.
                        preview_limit = chess.engine.Limit(
                            time=max(0.05, float(LIVE_EVAL_PREVIEW_TIME)),
                            depth=max(6, int(LIVE_EVAL_PREVIEW_DEPTH)),
                        )
                        with _engine_context(eng):
                            _configure_engine_for_analysis(eng)
                            position_info = _analyse(eng, position_board, preview_limit)
                        if position_info and position_info.get("score") is not None:
                            white_cp, white_wp, is_mate, mate_in = ChessMoveEvaluator.pov_score_to_cp_wp(
                                position_info["score"].pov(chess.WHITE), ply=position_board.ply()
                            )
                            if (gs.evaluate_moves and gs.board.fen() == position_fen
                                    and _live_eval_task_is_current(task)):
                                gs.current_eval = max(-99.9, min(99.9, white_cp / 100.0))
                                gs.current_eval_wp = white_wp
                                gs.current_eval_mate_sign = _white_mate_sign(
                                    is_mate, mate_in, white_cp
                                )

                                # The quick result is already visible.  Do not
                                # keep the game-turn gate closed while refining:
                                # the bot and input loop must remain responsive.
                                gs.is_evaluating = False

                                # Stage 2: deepen only while this exact position
                                # is still current and no newer request is queued.
                                # A private evaluator process keeps the bot's own
                                # Stockfish settings and search free from this job.
                                shared_engines = (
                                    gs.engine_stockfish, gs.engine_reckless, gs.engine
                                )
                                private_engine = not any(
                                    eng is item for item in shared_engines if item is not None
                                )
                                if (
                                    False        # углубление в партии отключено
                                    and private_engine
                                    and gs.board.fen() == position_fen
                                    and not gs.eval_task_queue
                                ):
                                    deep_limit = chess.engine.Limit(
                                        time=max(0.2, float(LIVE_EVAL_TIME)),
                                        depth=max(12, int(LIVE_EVAL_DEPTH)),
                                    )
                                    global _live_eval_deep_active
                                    _live_eval_deep_active = True
                                    try:
                                        with _engine_context(eng):
                                            deep_info = _analyse(eng, position_board, deep_limit)
                                    finally:
                                        _live_eval_deep_active = False
                                    # Never let a stale deep result overwrite the
                                    # preview for a newer board position.
                                    if (
                                        deep_info
                                        and deep_info.get("score") is not None
                                        and gs.evaluate_moves
                                        and gs.board.fen() == position_fen
                                        and _live_eval_task_is_current(task)
                                        and not gs.eval_task_queue
                                    ):
                                        deep_cp, deep_wp, deep_is_mate, deep_mate_in = (
                                            ChessMoveEvaluator.pov_score_to_cp_wp(
                                                deep_info["score"].pov(chess.WHITE),
                                                ply=position_board.ply(),
                                            )
                                        )
                                        gs.current_eval = max(-99.9, min(99.9, deep_cp / 100.0))
                                        gs.current_eval_wp = deep_wp
                                        gs.current_eval_mate_sign = _white_mate_sign(
                                            deep_is_mate, deep_mate_in, deep_cp
                                        )
                    except Exception as position_exc:
                        print(f"[MoveEval]> Ошибка оценки текущей позиции: {position_exc}")
                        if isinstance(position_exc, chess.engine.EngineTerminatedError):
                            _drop_live_eval_engine()
                    finally:
                        gs.is_evaluating = False
                    continue

                if not gs.evaluate_moves:
                    gs.last_move_classification = {"text": "Eval Disabled", "emoji": "🚫", "color": (150, 150, 150)}
                    gs.is_evaluating = False
                    continue
                if not _live_eval_task_is_current(task, require_latest_move=True):
                    gs.is_evaluating = False
                    continue

                if isinstance(task, dict) and task.get("kind") == "move":
                    fen_before = str(task["fen_before"])
                    move_obj = task["move"]
                    san_move = task["san"]
                    color_moved = task["color"]
                    ply_count = int(task["ply_count"])
                    root_fen = task.get("root_fen")
                    moves_before_uci = task.get("moves_before_uci")
                else:
                    fen_before, move_obj, san_move, color_moved, ply_count = task
                    root_fen = None
                    moves_before_uci = None
                gs.last_move_classification = {"text": f"Analyzing {san_move}...", "emoji": "⏳", "color": (180, 180, 180)}

                try:
                    eng = _live_eval_engine()
                    if not eng:
                        gs.is_evaluating = False
                        time.sleep(0.3)
                        continue

                    board_before = _board_from_review_record({
                        "fen_before": fen_before,
                        "root_fen": root_fen,
                        "moves_before_uci": moves_before_uci,
                    })
                    
                    with _engine_context(eng):
                        _configure_engine_for_analysis(eng)
                        # Во время партии - только короткий поиск без углубления;
                        # точные метки даёт разбор партии.
                        limit = chess.engine.Limit(time=float(LIVE_EVAL_TIME), depth=int(LIVE_EVAL_DEPTH))
                        info_list = _analyse(eng, board_before, limit, multipv=2)

                    info_list = _normalise_info_list(info_list)
                    ev = _evaluate_candidate_set(
                        eng, board_before, move_obj, color_moved, limit, info_list
                    )
                    if ev is None:
                        raise RuntimeError("Движок не вернул оценку сыгранного хода")
                    ev = dict(ev)
                    if not _live_eval_task_is_current(task, require_latest_move=True):
                        gs.is_evaluating = False
                        continue
                    ev["is_book_move"] = _is_book_move(
                        board_before, move_obj, max_ply=_BOOK_MAX_PLY,
                        path=OPENING_BOOK_PATH,
                    )

                    # --- Обновление Eval Bar (с точки зрения Белых) ---
                    actual_cp = ev["actual_cp"]
                    white_cp = actual_cp if color_moved == chess.WHITE else -actual_cp
                    gs.current_eval = max(-99.9, min(99.9, white_cp / 100.0))
                    gs.current_eval_wp = (
                        ev["actual_wp"]
                        if color_moved == chess.WHITE
                        else 100.0 - ev["actual_wp"]
                    )
                    # A real UCI mate score is the only condition that may
                    # produce M+ / M-. Use the already White-oriented score
                    # for the sign so MateGiven/Mate(0) cannot flip by mover.
                    gs.current_eval_mate_sign = (
                        (1 if white_cp >= 0.0 else -1)
                        if ev.get("is_m_after") else None
                    )

                    if ev.get("comparison_mode") != "root_multpv":
                        gs.last_move_classification = {
                            "text": f"{san_move} — Comparison unavailable",
                            "emoji": "⚠️",
                            "color": (150, 150, 150),
                        }
                    else:
                        cat_name, cls_emoji, cls_col = _classify_evaluation(
                            board_before, move_obj, ply_count, ev
                        )
                        gs.last_move_classification = {
                            "text": f"{san_move} — {cat_name}",
                            "emoji": cls_emoji,
                            "color": cls_col
                        }
                    gs.is_evaluating = False

                except Exception as e:
                    print(f"[MoveEval]> Ошибка потока анализа: {e}")
                    if isinstance(e, chess.engine.EngineTerminatedError):
                        _drop_live_eval_engine()
                    if _live_eval_task_is_current(task, require_latest_move=True):
                        gs.last_move_classification = {"text": f"{san_move} — n/a", "emoji": "⚠️", "color": (150, 150, 150)}
                    gs.is_evaluating = False
            else:
                time.sleep(0.1)

    t = threading.Thread(target=worker, daemon=True, name="JDH-EvalWorker")
    t.start()
    gs.eval_worker_thread = t
    return t


def _make_review_placeholders(moves, root_board=None):
    """Build the move list immediately, so Game Review is usable before engine work finishes."""
    records = []
    replay = root_board.copy(stack=True) if root_board is not None else chess.Board()
    root_fen = replay.fen()
    for i, move in enumerate(moves):
        if move not in replay.legal_moves:
            break
        color_moved = replay.turn
        san_move = replay.san(move)
        board_before = replay.copy()
        moves_before_uci = [item.uci() for item in board_before.move_stack]
        replay.push(move)
        records.append({
            "san": san_move,
            "color": color_moved,
            "cat": "Analyzing",
            "col": (140, 145, 155),
            "emoji": "⏳",
            "move": move,
            "ply_index": i + 1,
            "root_fen": root_fen,
            "moves_before_uci": moves_before_uci,
            "fen_before": board_before.fen(),
            "fen": replay.fen(),
            "best_move": None,
            "best_san": None,
            "comment": "Engine analysis is pending.",
            "wp_white": 50.0,
            "best_cp": 0.0,
            "actual_cp": 0.0,
            "best_wp": 50.0,
            "actual_wp": 50.0,
            "neutral": True,
            "evaluation_pending": True,
            "analysis_quality": "pending",
        })
    return records


def _review_record_from_evaluation(base_record, ev, ply_index):
    """Convert one engine result to a complete record consumed by the review UI."""
    record = dict(base_record)
    record["evaluation_pending"] = False
    if not ev or ev.get("neutral") or ev.get("comparison_mode") != "root_multpv":
        record.update({
            "cat": "Unavailable",
            "col": (145, 145, 155),
            "emoji": "⚠️",
            "best_move": None,
            "best_san": None,
            "comment": "Could not evaluate this position reliably.",
            "best_cp": 0.0,
            "actual_cp": 0.0,
            "best_wp": 50.0,
            "actual_wp": 50.0,
            "wp_white": 50.0,
            "neutral": True,
            "comparison_mode": (ev or {}).get("comparison_mode", "unavailable"),
            "best_depth": (ev or {}).get("best_depth"),
            "best_seldepth": (ev or {}).get("best_seldepth"),
            "actual_depth": (ev or {}).get("actual_depth"),
            "actual_seldepth": (ev or {}).get("actual_seldepth"),
            "search_time": (ev or {}).get("search_time"),
            "candidate_count": (ev or {}).get("scored_candidate_count"),
        })
        return record

    board_before = _board_from_review_record(base_record)
    move = base_record["move"]
    category, emoji, color = _classify_evaluation(board_before, move, ply_index, ev)
    best_move = ev.get("best_move")
    best_san = None
    if best_move is not None and best_move in board_before.legal_moves:
        try:
            best_san = board_before.san(best_move)
        except (ValueError, AssertionError):
            best_san = None

    record.update({
        "cat": category,
        "col": color,
        "emoji": emoji,
        "best_move": best_move,
        "best_san": best_san,
        "comment": _move_review_comment(board_before, move, ev, category),
        "best_cp": ev["best_cp"],
        "actual_cp": ev["actual_cp"],
        "best_wp": ev["best_wp"],
        "actual_wp": ev["actual_wp"],
        "wp_white": ChessMoveEvaluator.cp_to_classification_score(
            ev["actual_cp"] if base_record["color"] == chess.WHITE else -ev["actual_cp"]),
        # m_before / m_after stay from the MOVER's point of view; the
        # White-oriented values are in mate_sign_white / cp_white.
        "is_m_before": bool(ev.get("is_m_before")),
        "m_before": ev.get("m_before"),
        "is_m_after": bool(ev.get("is_m_after")),
        "m_after": ev.get("m_after"),
        "mate_sign_white": (
            _white_mate_sign(
                True, ev.get("m_after"),
                ev["actual_cp"] if base_record["color"] == chess.WHITE else -ev["actual_cp"],
            ) if ev.get("is_m_after") else None
        ),
        "cp_white": ev["actual_cp"] if base_record["color"] == chess.WHITE else -ev["actual_cp"],
        "neutral": False,
        "comparison_mode": ev.get("comparison_mode", "unknown"),
        "best_depth": ev.get("best_depth"),
        "best_seldepth": ev.get("best_seldepth"),
        "actual_depth": ev.get("actual_depth"),
        "actual_seldepth": ev.get("actual_seldepth"),
        "search_time": ev.get("search_time"),
        "candidate_count": ev.get("scored_candidate_count"),
        "requested_candidate_count": len(ev.get("candidate_moves") or []),
    })
    return record


def _reconcile_position_evals(records):
    """Позиция после хода N = позиция перед ходом N+1: берём оценку поиска из неё."""
    for record, following in zip(records, records[1:]):
        if not record or not following or following.get("neutral") or record.get("neutral"):
            continue
        if following.get("analysis_quality", "deep") != "deep" or "best_wp" not in following:
            continue
        white = following.get("color") == chess.WHITE
        cp = float(following["best_cp"])
        record["cp_white"] = cp if white else -cp
        record["wp_white"] = ChessMoveEvaluator.cp_to_classification_score(record["cp_white"])


def _review_stats_for_records(records):
    """Build game-level Accuracy and ACPL from completed comparable searches."""
    _reconcile_position_evals(records)
    stats = make_empty_move_stats()
    accuracy_sequence = []
    for record in records:
        color = record.get("color")
        if color not in stats or record.get("analysis_quality") != "deep":
            continue
        if record.get("evaluation_pending"):
            continue
        if record.get("neutral") or record.get("comparison_mode") != "root_multpv":
            stats[color]["unscored_count"] += 1
            continue
        category = record.get("cat")
        if category not in stats[color]["counts"]:
            stats[color]["unscored_count"] += 1
            continue

        accuracy_sequence.append(record)
        best_wp = float(record.get("best_wp", 50.0))
        actual_wp = float(record.get("actual_wp", 50.0))
        best_cp = float(record.get("best_cp", 0.0))
        actual_cp = float(record.get("actual_cp", 0.0))
        # Accuracy and move labels share the same Lichess-style CP -> Win%
        # curve. Keep the draw-aware Stockfish WDL values for the eval graph,
        # but do not feed that different scale into the Win%-based formula.
        best_win_pct = ChessMoveEvaluator.cp_to_classification_score(best_cp)
        actual_win_pct = ChessMoveEvaluator.cp_to_classification_score(actual_cp)
        win_pct_loss = ChessMoveEvaluator.win_percent_loss(best_cp, actual_cp)
        cp_loss = ChessMoveEvaluator.centipawn_loss(best_cp, actual_cp)
        board_before = _board_from_review_record(record)
        is_forced = board_before.legal_moves.count() <= 1
        weight = ChessMoveEvaluator.move_weight(
            best_wp,
            actual_wp,
            is_forced=is_forced,
            is_book=(category == "Book"),
            neutral=False,
            cp_loss=cp_loss,
        )
        side = stats[color]
        side["counts"][category] += 1
        side["classified_count"] += 1
        if is_forced:
            side["excluded_forced"] += 1
        if weight <= 0.0:
            continue

        side["acc_sum"] += ChessMoveEvaluator.calculate_move_accuracy(
            win_pct_loss, best_win_pct, actual_win_pct
        )
        side["cpl_sum"] += cp_loss
        side["w_sum"] += 1.0
        side["acc_count"] += 1
        side["sample_count"] += 1

    # The Lichess game-level calculation needs one uninterrupted sequence of
    # evaluated positions. If even one ply is missing/unreliable, retain the
    # legacy mean as a safe fallback rather than inventing adjacent positions.
    if records and len(accuracy_sequence) == len(records):
        first = accuracy_sequence[0]
        first_color = first.get("color")
        try:
            # Validate actual board continuity as well as color alternation.
            # A pair of missing plies could otherwise still alternate colors
            # and create a false adjacency in the Accuracy sequence.
            if first_color not in (chess.WHITE, chess.BLACK):
                raise ValueError("unknown side to move")
            cursor = _board_from_review_record(first)
            for item in accuracy_sequence:
                if cursor.fen() != str(item["fen_before"]):
                    raise ValueError("review records are not contiguous")
                if cursor.turn != item.get("color"):
                    raise ValueError("review record has the wrong side to move")
                move = item["move"]
                if isinstance(move, str):
                    move = chess.Move.from_uci(move)
                if move not in cursor.legal_moves:
                    raise ValueError("review record contains an illegal move")
                cursor.push(move)

            initial_cp = float(first["best_cp"])
            if not math.isfinite(initial_cp):
                raise ValueError("non-finite initial evaluation")
            if first_color == chess.BLACK:
                initial_cp = -initial_cp
            position_win_percents = [
                ChessMoveEvaluator.cp_to_classification_score(initial_cp)
            ]
            for item in accuracy_sequence:
                cp_white = item.get("cp_white")
                if cp_white is None:
                    actual_cp = float(item["actual_cp"])
                    cp_white = actual_cp if item.get("color") == chess.WHITE else -actual_cp
                cp_white = float(cp_white)
                if not math.isfinite(cp_white):
                    raise ValueError("non-finite position evaluation")
                position_win_percents.append(
                    ChessMoveEvaluator.cp_to_classification_score(cp_white)
                )
            game_accuracy = ChessMoveEvaluator.calculate_game_accuracy_by_positions(
                position_win_percents, starting_color=first_color
            )
            for color in (chess.WHITE, chess.BLACK):
                stats[color]["game_accuracy"] = game_accuracy.get(color)
        except (KeyError, TypeError, ValueError, OverflowError):
            # The per-move accuracy average remains a compatibility fallback.
            pass
    return stats


class _ReviewEngineFailure(RuntimeError):
    """An engine command failed; the coordinator may replace the worker process."""


def _spawn_review_engine():
    """Start a dedicated, low-resource Stockfish process for one review worker."""
    path = Path(STOCKFISH_PATH)
    if not path.is_file():
        raise FileNotFoundError(f"Stockfish executable not found: {path}")
    # The timeout is a safety watchdog, not the search budget. Search limits below
    # are generally 4-10 s; a generous watchdog avoids killing a healthy engine
    # merely because Windows or MultiPV scheduling is slow.
    engine = chess.engine.SimpleEngine.popen_uci(str(path), timeout=60.0)
    try:
        options = getattr(engine, "options", {}) or {}
        config = {}
        if "Threads" in options:
            config["Threads"] = 1
        if "Hash" in options:
            config["Hash"] = max(16, int(REVIEW_WORKER_HASH_MB))
        if "UCI_LimitStrength" in options:
            config["UCI_LimitStrength"] = False
        if "Skill Level" in options:
            config["Skill Level"] = 20
        if "Contempt" in options:
            config["Contempt"] = 0
        if config:
            engine.configure(config)
        return engine
    except Exception:
        try:
            engine.quit()
        except Exception:
            pass
        raise


_live_eval_engine_obj = None
_live_eval_deep_active = False


def _drop_live_eval_engine():
    global _live_eval_engine_obj
    eng, _live_eval_engine_obj = _live_eval_engine_obj, None
    if eng is not None:
        try:
            eng.quit()
        except Exception:
            pass


def _live_eval_engine():
    """Private engine for the eval bar / move labels.

    The live evaluator used to reconfigure the SHARED game engine to full
    strength (UCI_LimitStrength off, Skill Level 20), which is the same engine
    the bots play with, so bots became stronger after the first evaluation.
    A separate process leaves the bot's settings untouched.
    """
    global _live_eval_engine_obj
    if _live_eval_engine_obj is None:
        try:
            _live_eval_engine_obj = _spawn_review_engine()
            import atexit
            atexit.register(_drop_live_eval_engine)
        except Exception as exc:
            print(f"[MoveEval]> Отдельный движок для оценки не запущен, использую общий: {exc}")
            return gs.engine_stockfish or gs.engine_reckless or gs.engine
    return _live_eval_engine_obj


def _open_review_engines():
    """Open up to two isolated one-thread Stockfish processes for true parallel review."""
    cpu_count = os.cpu_count() or 2
    wanted = min(max(1, int(REVIEW_PARALLEL_WORKERS)), max(1, cpu_count - 1))
    opened = []
    path = Path(STOCKFISH_PATH)
    if path.is_file():
        for _ in range(wanted):
            try:
                opened.append(_spawn_review_engine())
            except Exception as exc:
                print(f"[Review]> Не удалось запустить отдельный Stockfish для параллельного анализа: {exc}")
                break
    if opened:
        gs.review_worker_engines.extend(opened)
        return opened, True

    # Graceful fallback: a single already-loaded engine, accessed under its shared lock.
    fallback = gs.engine_stockfish or gs.engine_reckless or gs.engine
    if fallback is not None:
        try:
            with _engine_context(fallback):
                _configure_engine_for_analysis(fallback)
        except Exception:
            pass
        return [fallback], False
    return [], False


def _analyse_review_position(engine, record, deep):
    """Run one position evaluation. Quick pass is intentionally cheap; deep pass is the final word."""
    board_before = _board_from_review_record(record)
    move = record["move"]
    color_moved = record["color"]
    if deep:
        # Prioritize the first positions: spend up to about a minute collectively
        # improving the opening while the user can already navigate the review.
        is_opening = int(record.get("ply_index", 1)) <= int(REVIEW_OPENING_MOVES)
        search_time = REVIEW_OPENING_TIME if is_opening else REVIEW_TIME
        search_depth = REVIEW_OPENING_DEPTH if is_opening else REVIEW_DEPTH
        # Единственный ход и ход из дебютной книги долгого счёта не требуют.
        trivial = board_before.legal_moves.count() <= 1 or (
            is_opening and _is_book_move(board_before, move, max_ply=_BOOK_MAX_PLY,
                                         path=OPENING_BOOK_PATH))
        if trivial:
            search_time = min(float(search_time), 0.6)
        limit = chess.engine.Limit(
            time=max(0.45, float(search_time)),
            depth=max(18, int(search_depth)),
        )
        seed_limit = chess.engine.Limit(
            time=max(0.2, min(float(REVIEW_SEED_TIME), float(search_time))),
            depth=max(12, min(int(REVIEW_SEED_DEPTH), int(search_depth))),
        )
    else:
        # Two cheap, comparable root searches produce a usable early answer.
        limit = chess.engine.Limit(time=float(REVIEW_QUICK_TIME), depth=int(REVIEW_QUICK_DEPTH))
        seed_limit = chess.engine.Limit(time=max(0.08, float(REVIEW_QUICK_TIME) * 0.85), depth=max(8, int(REVIEW_QUICK_DEPTH) - 1))

    try:
        seed_multipv = (
            max(3, int(REVIEW_MULTIPV)) if deep
            else max(2, min(int(REVIEW_QUICK_MULTIPV), int(REVIEW_MULTIPV)))
        )
        with _engine_context(engine):
            info_list = _analyse(engine, 
                board_before,
                seed_limit,
                multipv=seed_multipv,
            )
        info_list = _normalise_info_list(info_list)
        if not info_list or info_list[0].get("score") is None:
            return None

        if deep:
            evaluation = _evaluate_move_fully(
                engine, board_before, move, color_moved, limit, info_list,
                candidate_count=int(REVIEW_CANDIDATE_COUNT),
            )
        else:
            evaluation = _evaluate_candidate_set(
                engine, board_before, move, color_moved, limit, info_list
            )
            if evaluation is not None:
                # Cheap phase doesn't spend time verifying rare special labels;
                # the deeper pass will replace this provisional classification.
                evaluation = dict(evaluation)
                evaluation.update({
                    "sacrifice_verified": False,
                    "neutral": False,
                })
        if evaluation is not None:
            evaluation = dict(evaluation)
            evaluation["is_book_move"] = _is_book_move(
                board_before, move, max_ply=_BOOK_MAX_PLY,
                path=OPENING_BOOK_PATH,
            )
        return evaluation
    except Exception as exc:
        print(f"[Review]> Ошибка {'глубокого' if deep else 'быстрого'} анализа {record['san']}: {exc}")
        raise _ReviewEngineFailure(str(exc)) from exc


def _run_review_phase(my_gen, engines, deep, owned_engines=True):
    """Distribute independent positions across isolated engines and publish results incrementally."""
    total = len(gs.full_move_records)
    pending = deque(range(total))
    queue_lock = threading.Lock()
    publish_lock = threading.Lock()
    completed = 0
    gs.review_analysis_phase = "Deep analysis" if deep else "Quick pass"
    gs.review_analysis_progress = (0, total)
    gs.review_analysis_active_moves = {}

    def worker(engine_index):
        nonlocal completed
        restarts = 0
        while True:
            if gs.review_analysis_gen != my_gen:
                return
            with queue_lock:
                if not pending:
                    return
                index = pending.popleft()
                engine = engines[engine_index]
            base_record = dict(gs.full_move_records[index])
            # Expose real in-flight work to the review UI; this is updated by
            # each worker, so parallel analysis can show more than one move.
            with queue_lock:
                active_snapshot = dict(gs.review_analysis_active_moves)
                active_snapshot[engine_index] = {
                    "ply_index": index,
                    "san": str(base_record.get("san", "?")),
                    "color": base_record.get("color"),
                }
                # Replace the dictionary atomically; the UI can safely iterate
                # over the previous snapshot without racing a worker mutation.
                gs.review_analysis_active_moves = active_snapshot
            ev = None
            try:
                ev = _analyse_review_position(engine, base_record, deep)
            except _ReviewEngineFailure as exc:
                # An engine process can die or time out independently of the
                # Python worker. Replace that process once per failure, then
                # retry the same position instead of marking every later move
                # unavailable because this thread kept reusing a dead protocol.
                if owned_engines and restarts < max(2, total // 20 + 1) and gs.review_analysis_gen == my_gen:
                    try:
                        replacement = _spawn_review_engine()
                        with queue_lock:
                            engines[engine_index] = replacement
                            gs.review_worker_engines = [
                                replacement if existing is engine else existing
                                for existing in gs.review_worker_engines
                            ]
                        try:
                            engine.quit()
                        except Exception:
                            pass
                        restarts += 1
                        print(f"[Review]> Движок воркера {engine_index + 1} перезапущен; повторяю {base_record['san']}.")
                        try:
                            ev = _analyse_review_position(replacement, base_record, deep)
                        except _ReviewEngineFailure as retry_exc:
                            print(f"[Review]> Повторный анализ {base_record['san']} не удался: {retry_exc}")
                            ev = None
                    except Exception as restart_exc:
                        print(f"[Review]> Не удалось восстановить воркер движка: {restart_exc}")
                        ev = None
                else:
                    print(f"[Review]> Пропускаю {base_record['san']}: движок недоступен ({exc}).")
                    ev = None

            try:
                new_record = _review_record_from_evaluation(base_record, ev, index + 1)
            except Exception as exc:
                print(f"[Review]> Ошибка подготовки записи хода {index + 1}: {exc}")
                new_record = _review_record_from_evaluation(base_record, None, index + 1)
            new_record["analysis_quality"] = "deep" if deep else "preliminary"

            if gs.review_analysis_gen != my_gen:
                return
            with publish_lock:
                if gs.review_analysis_gen != my_gen:
                    return
                gs.full_move_records[index] = new_record
                gs.move_stats = _review_stats_for_records(gs.full_move_records)
                completed += 1
                gs.review_analysis_progress = (completed, total)
                with queue_lock:
                    active_snapshot = dict(gs.review_analysis_active_moves)
                    active_snapshot.pop(engine_index, None)
                    gs.review_analysis_active_moves = active_snapshot

    workers = [
        threading.Thread(
            target=worker,
            args=(idx,),
            daemon=True,
            name=f"JDH-Review-{'Deep' if deep else 'Quick'}-{idx + 1}",
        )
        for idx, _engine in enumerate(engines)
    ]
    for thread in workers:
        thread.start()
    for thread in workers:
        thread.join()
    return gs.review_analysis_gen == my_gen


def analyze_full_game_worker(my_gen=None):
    """Progressive analysis: publish a cheap pass first, then refine in background."""
    if my_gen is None:
        my_gen = gs.review_analysis_gen
    try:
        moves = [record["move"] for record in gs.full_move_records]
        total = len(moves)
        if total == 0:
            gs.move_stats = make_empty_move_stats()
            gs.review_analysis_progress = (0, 0)
            gs.review_analysis_phase = "Complete"
            gs.review_analysis_refining = False
            return

        engines, owned_engines = _open_review_engines()
        if not engines:
            gs.review_analysis_phase = "Engine unavailable"
            gs.review_analysis_progress = (0, total)
            gs.review_analysis_active_moves = {}
            gs.review_analysis_refining = False
            return

        try:
            if not _run_review_phase(my_gen, engines, deep=False, owned_engines=owned_engines):
                return
            if gs.review_analysis_gen != my_gen:
                return
            if not _run_review_phase(my_gen, engines, deep=True, owned_engines=owned_engines):
                return
            if gs.review_analysis_gen == my_gen:
                gs.review_analysis_phase = "Complete"
                gs.review_analysis_progress = (total, total)
                gs.review_analysis_active_moves = {}
                gs.review_analysis_refining = False
                gs.move_stats = _review_stats_for_records(gs.full_move_records)
        finally:
            if owned_engines:
                for engine in engines:
                    try:
                        engine.quit()
                    except Exception:
                        pass
                gs.review_worker_engines = [
                    existing for existing in gs.review_worker_engines
                    if all(existing is not closed for closed in engines)
                ]
    except Exception as exc:
        print(f"[Review]> Ошибка фонового анализа партии: {exc}")
        if gs.review_analysis_gen == my_gen:
            gs.review_analysis_phase = "Analysis stopped"
            gs.review_analysis_active_moves = {}
            gs.review_analysis_refining = False


def start_full_game_analysis():
    """Open the review immediately and let quick/deep engine passes update it in place."""
    moves = list(gs.board.move_stack)
    gs.review_history_scroll = 0
    gs.review_ply_index = 0
    gs.full_move_records = _make_review_placeholders(moves, root_board=gs.board.root())
    gs.move_stats = make_empty_move_stats()
    gs.review_analysis_progress = (0, len(gs.full_move_records))
    gs.review_analysis_active_moves = {}
    gs.review_analysis_phase = "Quick pass"
    gs.review_analysis_refining = bool(gs.full_move_records)
    # This flag now means the UI/data are ready, not that every deep search has finished.
    gs.review_analysis_done = True
    my_gen = gs.review_analysis_gen
    t = threading.Thread(
        target=analyze_full_game_worker,
        args=(my_gen,),
        daemon=True,
        name="JDH-ReviewCoordinator",
    )
    t.start()
    gs.review_analysis_thread = t
    if not gs.full_move_records:
        gs.review_analysis_phase = "Complete"
        gs.review_analysis_refining = False
    return t
