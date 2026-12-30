from typing import Dict, List, Optional, Tuple, Any
import math
import statistics
import chess

from src.chess import move_judge
import chess.engine
from src.core.settings import (
    BRILLIANT_MAX_CP_LOSS, BRILLIANT_MAX_CLASSIFICATION_LOSS,
    BRILLIANT_MIN_ACTUAL_CP, BRILLIANT_ALREADY_CRUSHING_CP,
    BRILLIANT_MIN_NET_MATERIAL_LOSS, BRILLIANT_MIN_SECOND_BEST_GAP_CP,
    SACRIFICE_MIN_NEW_EXPOSURE, SACRIFICE_PV_MAX_PLIES,
)

# === КОНСТАНТЫ И НАСТРОЙКИ КЛАССИФИКАЦИИ ===
CATEGORY_COLORS = {
    "Miss": (222, 110, 120),
    "Book": (168, 136, 101),
    "Brilliant": (27, 170, 186),
    "Great": (92, 139, 160),
    "Best": (155, 199, 0),
    "Excellent": (118, 150, 86),
    "Good": (173, 255, 47),
    "Inaccuracy": (240, 193, 92),
    "Mistake": (229, 143, 42),
    "Blunder": (202, 52, 49),
}

CATEGORY_EMOJIS = {
    "Miss": "✖",
    "Book": "📖",
    "Brilliant": "!!",
    "Great": "!",
    "Best": "⭐",
    "Excellent": "👍",
    "Good": "✔️",
    "Inaccuracy": "!?",
    "Mistake": "?",
    "Blunder": "??",
}

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}

# ACPL is kept as a separate diagnostic. The game's Performance estimate is
# derived from the game-level Accuracy benchmark below; ACPL is not blended
# into it because both metrics originate from the same engine evaluation loss.

# Accuracy uses a published Lichess-style Win% loss curve, not Chess.com's
# proprietary CAPS2. Rating anchors remain provisional until calibrated against
# self-play data from this exact engine build and Review search budget.
# Опорные точки по пробным партиям Stockfish UCI_Elo 1350/1800/2300/2850
# (по 3 партии на уровень, анализ глубиной 11) - ориентир, а не калибровка.
ACCURACY_RATING_TABLE: List[Tuple[float, int]] = [
    (0.0, 100), (45.0, 380), (60.0, 650), (70.0, 970), (80.0, 1380),
    (87.5, 1780), (91.5, 2200), (94.5, 2650), (97.0, 2850), (100.0, 3000),
]
# Короткой партии доверяем меньше: оценка тянется к середине шкалы.
RATING_PRIOR = 1400
RATING_FULL_SAMPLE = 25.0
# Set True only after reviewing and applying output from fit_rating_tables.py.
ACCURACY_RATING_TABLE_CALIBRATED = False

# === ПАРАМЕТРЫ АГРЕГАЦИИ / ПАРТИЙНОГО ПЕРФОРМАНСА ===
# Category severity is softened in already decided positions only; the raw
# Accuracy and ACPL metrics themselves are never reweighted by this factor.
DECIDED_CP_SEVERITY_FACTOR = 0.25

# === ЧЕЛОВЕЧЕСКАЯ ШКАЛА КАТЕГОРИЙ (в сантипешках, после клампа ±CP_CLAMP) ===
# Потолок: ход, потерявший меньше порога, не может получить слишком суровую
# категорию (зевок за 0.1-0.3 пешки невозможен, ошибка за 0.5 - тоже).
HUMAN_MISTAKE_MIN_CP = 80.0      # меньше - максимум Inaccuracy
HUMAN_BLUNDER_MIN_CP = 150.0     # меньше - максимум Mistake
# Пол: большая потеря не прячется за плавную кривую Win%.
HUMAN_MISTAKE_FLOOR_CP = 200.0   # потеря >= 2 пешек - минимум Mistake
HUMAN_BLUNDER_FLOOR_CP = 350.0   # потеря >= 3.5 пешек - минимум Blunder
HUMAN_DECIDED_CP = 800.0         # после хода уже +8 и больше - пол не применяется
# Подвешенная фигура: ход оставил ладью/ферзь (минимум Blunder) или лёгкую фигуру
# (минимум Mistake), хотя лучший ход этого не делал. Работает и в «решённых»
# позициях, где плавная кривая Win% иначе превращает зевок ферзя в Inaccuracy.
HUMAN_HUNG_MIN_LOSS_CP = 150.0
# Require a minimum sample for a numeric per-game performance estimate.
# The score is not pulled toward an account-rating prior: it describes this game.
MIN_RATED_WEIGHT = 8.0
RATING_MAX = 3000
RATING_MIN = 100
# The exact book lookup is provided by opening_book.py.
BOOK_MAX_PLY_DEFAULT = 40
WDL_MODEL = "sf"

class ChessMoveEvaluator:
    """Профессиональный сервис оценки, классификации ходов и расчета рейтинга."""

    @staticmethod
    def cp_to_expected_score(cp: float, ply: int = 30) -> float:
        """Convert CP to Stockfish WDL expected score (win=1, draw=0.5, loss=0)."""
        cp_clamped = max(-2000.0, min(2000.0, float(cp)))
        score = chess.engine.Cp(int(round(cp_clamped)))
        wdl_ply = max(0, int(ply))
        try:
            expectation = score.wdl(model=WDL_MODEL, ply=wdl_ply).expectation()
        except (AttributeError, KeyError, TypeError, ValueError):
            # Compatibility with versions that expose the older sf12 model.
            try:
                expectation = score.wdl(model="sf12", ply=wdl_ply).expectation()
            except (AttributeError, KeyError, TypeError, ValueError) as exc:
                raise RuntimeError(
                    "This review needs a python-chess version with Stockfish WDL support; "
                    "upgrade it with: python -m pip install --upgrade python-chess"
                ) from exc
        return max(0.0, min(100.0, 100.0 * float(expectation)))

    @staticmethod
    def cp_to_win_probability(cp: float, ply: int = 30) -> float:
        """Backward-compatible alias; the returned value is expected score, not win chance."""
        return ChessMoveEvaluator.cp_to_expected_score(cp, ply=ply)

    CP_CLAMP = 1000.0

    @staticmethod
    def cp_to_classification_score(cp: float) -> float:
        """Flatter win%% curve (Lichess-style) used ONLY for move categories.

        The Stockfish WDL curve is very steep: +1.5 is already ~93%% and +2.0
        ~99%%, so an ordinary one-pawn slip near equality looked like a
        20+ point drop and was labelled Blunder. This curve gives the usual
        thresholds (Inaccuracy/Mistake/Blunder) a human-sized meaning: roughly
        0.6 / 1.1 / 2.3 pawns lost from an equal position. Mate-equivalent CP
        (+-10000) saturates to exactly 100 / 0.
        """
        c = max(-20000.0, min(20000.0, float(cp)))
        return 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * c)) - 1.0)

    @classmethod
    def win_percent_loss(cls, best_cp: float, actual_cp: float) -> float:
        """Loss in the project's Lichess-style Win% scale (0..100 points)."""
        best = cls.cp_to_classification_score(best_cp)
        actual = cls.cp_to_classification_score(actual_cp)
        return max(0.0, min(100.0, best - actual))

    @staticmethod
    def clamp_cp(cp: float, limit: float = 1000.0) -> float:
        """Ограничивает оценку (включая мат-эквиваленты ±10000) диапазоном ±limit."""
        return max(-limit, min(limit, float(cp)))

    @classmethod
    def centipawn_loss(
        cls,
        best_cp: float,
        actual_cp: float,
        best_wp: Optional[float] = None,
        actual_wp: Optional[float] = None,
    ) -> float:
        """Потеря в сантипешках для ACPL.

        Сохраняет разницу и в решённых позициях, и между разными длинами
        форсированного мата. Защита от аномальных значений ограничивает
        разницу диапазоном 0..2*CP_CLAMP; дополнительного скрытого cap нет.
        """
        try:
            loss = max(0.0, float(best_cp) - float(actual_cp))
        except (TypeError, ValueError):
            return 0.0
        return min(loss, 2.0 * cls.CP_CLAMP)

    @staticmethod
    def is_critical_gap(best_wp: float, second_wp: Optional[float]) -> bool:
        """Лучший ход заметно лучше второго по вероятности победы, и позиция не решена.

        Раньше был ещё критерий по разрыву в сантипешках (>=160) - он делал
        «Great» из любого хода в уже выигранной позиции (+9 против +6).
        """
        if second_wp is None:
            return False
        second_wp = max(0.0, min(100.0, float(second_wp)))
        return (best_wp - second_wp) >= 10.0 and best_wp < 97.0

    @staticmethod
    def pov_score_to_cp_wp(
        pov_score: chess.engine.Score, ply: int = 30
    ) -> Tuple[float, float, bool, Optional[int]]:
        """Return (centipawns, Stockfish expected score, is_mate, mate_in)."""
        if pov_score.is_mate():
            mate_in = pov_score.mate()  # type: ignore
            mate_in = mate_in if mate_in is not None else -1
            if mate_in == 0:
                # Score.mate() is 0 for BOTH MateGiven (side to move already
                # delivered mate) and Mate(0) (side to move is mated); only
                # MateGiven compares greater than Mate(0).
                try:
                    mate_given = pov_score > chess.engine.Mate(0)
                except (TypeError, ValueError):
                    mate_given = False
                if mate_given:
                    return 10000.0, 100.0, True, 0
                return -10000.0, 0.0, True, 0
            # NOTE: never test "pov_score > Mate(0)" for non-zero mates: that is
            # True for EVERY Mate(+-n), which used to turn "I am getting mated"
            # into a 100% score and made the graph / eval bar flip M+ <-> M-.
            if mate_in > 0:
                cp_eq = 10000.0 - mate_in * 10.0
                wp = 100.0
            else:
                cp_eq = -10000.0 + abs(mate_in) * 10.0
                wp = 0.0
            return cp_eq, wp, True, mate_in

        cp = float(pov_score.score())  # type: ignore
        wp = ChessMoveEvaluator.cp_to_expected_score(cp, ply=ply)
        return cp, wp, False, None

    @staticmethod
    def _see_optimal_gain(board_after_move: chess.Board, square: chess.Square) -> float:
        """Возвращает чистый материальный выигрыш стороны, которая ходит.

        Это рекурсивный SEE по взятиям на одной клетке. На каждом шаге
        сторона выбирает лучшее легальное взятие либо прекращает размен.
        В отличие от простого перебора, стоимостью является фигура,
        стоявшая на целевой клетке ДО взятия, а не фигура, которая пришла
        на клетку после него.
        """
        root = board_after_move.copy()

        def see(board: chess.Board, depth: int = 0) -> float:
            if depth >= 24:
                return 0.0
            target = board.piece_at(square)
            target_value = None
            target_color = None
            if target is not None:
                target_value = float(PIECE_VALUES[target.piece_type])
                target_color = target.color
            else:
                # En-passant captures land on an empty square; the actual pawn
                # is removed from the adjacent square. Treat it as the SEE
                # target so pawn offers through en-passant are not invisible.
                for candidate in list(board.legal_moves):
                    if candidate.to_square == square and board.is_en_passant(candidate):
                        victim_square = square + (8 if board.turn == chess.BLACK else -8)
                        ep_victim = board.piece_at(victim_square)
                        if ep_victim is not None:
                            target_value = float(PIECE_VALUES[ep_victim.piece_type])
                            target_color = ep_victim.color
                        break
            if target_value is None or target_color is None:
                return 0.0

            best_gain = 0.0  # можно отказаться от продолжения размена
            for candidate in list(board.legal_moves):
                if candidate.to_square != square or not board.is_capture(candidate):
                    continue

                attacker = board.piece_at(candidate.from_square)
                if attacker is None or attacker.color == target_color:
                    continue

                promotion_bonus = 0.0
                if candidate.promotion is not None:
                    promotion_bonus = max(
                        0.0,
                        float(PIECE_VALUES[candidate.promotion] - PIECE_VALUES[chess.PAWN]),
                    )

                board.push(candidate)
                gain = target_value + promotion_bonus - see(board, depth + 1)
                board.pop()
                if gain > best_gain:
                    best_gain = gain

            return best_gain

        return see(root)

    @staticmethod
    def _material_balance(board: chess.Board, color: chess.Color) -> int:
        """Материальный баланс стороны в целых очках."""
        score = 0
        for piece_type, value in PIECE_VALUES.items():
            score += len(board.pieces(piece_type, color)) * value
            score -= len(board.pieces(piece_type, not color)) * value
        return score

    @classmethod
    def _capture_gains_by_piece(
        cls, board: chess.Board, color_moved: chess.Color
    ) -> Dict[Tuple[chess.Square, int], float]:
        """Best SEE gain available to the opponent against each individual unit.

        The key identifies the victim by its square *in this position* and its
        type. Callers map that pair back to the unit's pre-move identity; this
        avoids treating a piece moved from A to B as a newly offered piece just
        because B was previously empty.
        """
        probe = board.copy(stack=False)
        opponent = not color_moved
        if probe.turn != opponent:
            probe.turn = opponent
            # An en-passant right belongs to the side that was to move in the
            # original position, not to the artificial opponent-to-move probe.
            probe.ep_square = None

        gains: Dict[Tuple[chess.Square, int], float] = {}
        for capture in list(probe.legal_moves):
            if not probe.is_capture(capture):
                continue
            victim_square = capture.to_square
            if probe.is_en_passant(capture):
                victim_square += 8 if probe.turn == chess.BLACK else -8
            victim = probe.piece_at(victim_square)
            if victim is None or victim.color != color_moved or victim.piece_type == chess.KING:
                continue
            key = (victim_square, victim.piece_type)
            gain = cls._see_optimal_gain(probe, capture.to_square)
            if gain > gains.get(key, 0.0):
                gains[key] = gain
        return gains

    @staticmethod
    def _piece_id_to_after_square(
        board_before: chess.Board,
        move: chess.Move,
        board_after: chess.Board,
        color_moved: chess.Color,
    ) -> Dict[Tuple[chess.Square, int], chess.Square]:
        """Map original piece identities to their squares after one move."""
        mapping: Dict[Tuple[chess.Square, int], chess.Square] = {}
        rook_shift = None
        if board_before.is_castling(move):
            rank = 0 if color_moved == chess.WHITE else 7
            if chess.square_file(move.to_square) == 6:
                rook_shift = (chess.square(7, rank), chess.square(5, rank))
            else:
                rook_shift = (chess.square(0, rank), chess.square(3, rank))

        for original_square, piece in board_before.piece_map().items():
            if piece.color != color_moved or piece.piece_type == chess.KING:
                continue
            after_square = original_square
            if original_square == move.from_square:
                after_square = move.to_square
            elif rook_shift and original_square == rook_shift[0]:
                after_square = rook_shift[1]

            after_piece = board_after.piece_at(after_square)
            if after_piece is None or after_piece.color != color_moved:
                continue
            # Promotion changes the displayed type but not the identity of the
            # pawn that was moved; all other units must still match their type.
            if original_square != move.from_square and not (
                rook_shift and original_square == rook_shift[0]
            ) and after_piece.piece_type != piece.piece_type:
                continue
            mapping[(original_square, piece.piece_type)] = after_square
        return mapping

    @classmethod
    def _new_material_offer_targets(
        cls,
        board_before: chess.Board,
        move: chess.Move,
        board_after: chess.Board,
        color_moved: chess.Color,
    ) -> Dict[Tuple[chess.Square, int], chess.Square]:
        """Return newly exposed piece identities and their current squares.

        Before/after SEE is compared by the actual piece identity, not by the
        destination square. Existing hanging pieces therefore stay existing
        hanging pieces after they move.
        """
        if (
            move not in board_before.legal_moves
            or board_before.is_check()
            or board_after.turn != (not color_moved)
        ):
            return {}

        before_gains = cls._capture_gains_by_piece(board_before, color_moved)
        after_gains = cls._capture_gains_by_piece(board_after, color_moved)
        identity_to_after = cls._piece_id_to_after_square(
            board_before, move, board_after, color_moved
        )
        after_square_to_identity = {
            square: identity for identity, square in identity_to_after.items()
        }

        targets: Dict[Tuple[chess.Square, int], chess.Square] = {}
        for (after_square, piece_type), gain in after_gains.items():
            identity = after_square_to_identity.get(after_square)
            if identity is None or identity[1] != piece_type:
                continue
            baseline_gain = before_gains.get(identity, 0.0)
            if (
                gain >= SACRIFICE_MIN_NEW_EXPOSURE
                and gain - baseline_gain >= SACRIFICE_MIN_NEW_EXPOSURE
            ):
                targets[identity] = after_square

        # A checking move can make all opponent captures illegal until the
        # check is answered. Preserve newly attacked piece identities in that
        # case; the PV must still show the capture or end in a proven mate.
        if board_after.is_check():
            for identity, after_square in identity_to_after.items():
                if identity in targets:
                    continue
                if (
                    not board_before.is_attacked_by(not color_moved, identity[0])
                    and board_after.is_attacked_by(not color_moved, after_square)
                ):
                    targets[identity] = after_square
        return targets

    @staticmethod
    def _pv_endpoint_is_resolved(board: chess.Board) -> bool:
        """A sacrifice verdict needs a terminal or genuinely quiet PV leaf."""
        if board.is_game_over(claim_draw=False):
            return True
        if board.is_check():
            return False
        if board.move_stack and board.is_capture(board.peek()):
            return False
        return not any(board.is_capture(candidate) for candidate in board.legal_moves)

    @classmethod
    def _mate_backed_offer_value(
        cls,
        board_before: chess.Board,
        move: chess.Move,
        board_after: chess.Board,
        color_moved: chess.Color,
    ) -> Optional[float]:
        """Value newly attacked material when the engine proves a forced mate.

        A checking sacrifice may have no legal opponent capture in the PV
        (or the engine may return an empty PV), even though the move leaves a
        queen or rook en prise and the mating continuation makes taking it
        impossible. In that narrow case, count only newly attacked material;
        a terminal move itself is not a sacrifice. The caller must also have
        an engine-confirmed positive mate score.
        """
        if board_after.is_game_over(claim_draw=False):
            return None
        identity_to_after = cls._piece_id_to_after_square(
            board_before, move, board_after, color_moved
        )
        offered_value = 0.0
        for (original_square, piece_type), after_square in identity_to_after.items():
            if board_before.is_attacked_by(not color_moved, original_square):
                continue
            after_piece = board_after.piece_at(after_square)
            if (
                after_piece is None
                or after_piece.color != color_moved
                or not board_after.is_attacked_by(not color_moved, after_square)
            ):
                continue
            offered_value = max(
                offered_value, float(PIECE_VALUES[after_piece.piece_type])
            )

        if offered_value >= BRILLIANT_MIN_NET_MATERIAL_LOSS:
            return offered_value
        return None

    @classmethod
    def piece_sacrifice_material_loss(
        cls,
        board_before: chess.Board,
        move: chess.Move,
        color_moved: chess.Color,
        board_after: Optional[chess.Board] = None,
        reply_pv: Optional[List[chess.Move]] = None,
        *,
        is_mate_after: bool = False,
        mate_after: Optional[int] = None,
    ) -> Optional[float]:
        """Verify a material sacrifice only after its exchange has resolved.

        Ordinarily, a newly exposed unit must be captured in the PV, the PV
        must end at a terminal or quiet position, and the final net material
        loss must be at least one minor piece (3 points). The narrow exception
        is an engine-proven forced mate: newly attacked material worth at least
        3 points can count as a mate-backed offer even when the PV is empty or
        the opponent never gets a legal chance to take it. A declined offer, a
        pawn gambit, and an incomplete non-mating exchange are not sacrifices
        for the Brilliant label.
        """
        moving_piece = board_before.piece_at(move.from_square)
        if (
            moving_piece is None
            or moving_piece.piece_type == chess.KING
            or move not in board_before.legal_moves
            or board_before.is_check()
        ):
            return None

        if board_after is None:
            board_after = board_before.copy()
            board_after.push(move)
        else:
            board_after = board_after.copy()

        if not reply_pv:
            if is_mate_after and mate_after is not None and mate_after > 0:
                return cls._mate_backed_offer_value(
                    board_before, move, board_after, color_moved
                )
            return None

        placed_piece = board_after.piece_at(move.to_square)
        if placed_piece is None or placed_piece.color != color_moved:
            return None

        targets = cls._new_material_offer_targets(
            board_before, move, board_after, color_moved
        )
        if not targets:
            return None

        # Only the newly exposed identities are tracked. A unit that was
        # already hanging before the move cannot manufacture a sacrifice.
        tracked = {square: identity for identity, square in targets.items()}
        captured_offers = set()
        line = board_after.copy()

        if len(reply_pv) > SACRIFICE_PV_MAX_PLIES:
            return None

        for reply in reply_pv:
            if reply not in line.legal_moves:
                return None

            if line.turn != color_moved and line.is_capture(reply):
                victim_square = reply.to_square
                if line.is_en_passant(reply):
                    victim_square += 8 if line.turn == chess.BLACK else -8
                identity = tracked.pop(victim_square, None)
                if identity is not None:
                    captured_offers.add(identity)

            if line.turn == color_moved:
                identity = tracked.pop(reply.from_square, None)
                if identity is not None:
                    tracked[reply.to_square] = identity
                if line.is_castling(reply):
                    rank = 0 if line.turn == chess.WHITE else 7
                    if chess.square_file(reply.to_square) == 6:
                        rook_from, rook_to = chess.square(7, rank), chess.square(5, rank)
                    else:
                        rook_from, rook_to = chess.square(0, rank), chess.square(3, rank)
                    rook_identity = tracked.pop(rook_from, None)
                    if rook_identity is not None:
                        tracked[rook_to] = rook_identity

            line.push(reply)
            if line.is_game_over(claim_draw=False):
                break

        # A PV ending on a capture, a check, or with another legal capture is
        # unresolved evidence. Do not guess what the omitted continuation does.
        if not cls._pv_endpoint_is_resolved(line):
            return None
        if not captured_offers:
            if is_mate_after and mate_after is not None and mate_after > 0:
                return cls._mate_backed_offer_value(
                    board_before, move, board_after, color_moved
                )
            return None

        net_material_change = (
            cls._material_balance(line, color_moved)
            - cls._material_balance(board_before, color_moved)
        )
        net_loss = -float(net_material_change)
        if net_loss < BRILLIANT_MIN_NET_MATERIAL_LOSS:
            return None
        return net_loss

    @classmethod
    def is_piece_sacrifice(
        cls,
        board_before: chess.Board,
        move: chess.Move,
        color_moved: chess.Color,
        board_after: Optional[chess.Board] = None,
        reply_pv: Optional[List[chess.Move]] = None,
        *,
        is_mate_after: bool = False,
        mate_after: Optional[int] = None,
    ) -> bool:
        """Boolean compatibility wrapper around the verified sacrifice result."""
        return cls.piece_sacrifice_material_loss(
            board_before, move, color_moved, board_after, reply_pv,
            is_mate_after=is_mate_after, mate_after=mate_after,
        ) is not None

    @classmethod
    def _hung_value(cls, board_before: chess.Board, move: Optional[chess.Move]) -> float:
        """Лучший материальный выигрыш соперника (SEE) сразу после хода."""
        if move is None or move not in board_before.legal_moves:
            return 0.0
        after = board_before.copy(stack=False)
        after.push(move)
        if after.is_game_over(claim_draw=False):
            return 0.0
        gains = cls._capture_gains_by_piece(after, board_before.turn)
        return max(gains.values(), default=0.0)

    @staticmethod
    def _opponent_has_mate_in_one(board_after: chess.Board) -> bool:
        """True, если у стороны, чей ход в этой позиции, есть мат в 1."""
        probe = board_after.copy(stack=False)
        for reply in list(probe.legal_moves):
            probe.push(reply)
            mate = probe.is_checkmate()
            probe.pop()
            if mate:
                return True
        return False

    @classmethod
    def _can_avoid_mate_in_one(cls, board_before: chess.Board, played: chess.Move) -> bool:
        """Есть ли другой легальный ход, после которого мата в 1 нет."""
        probe = board_before.copy(stack=False)
        for alt in list(probe.legal_moves):
            if alt == played:
                continue
            probe.push(alt)
            safe = probe.is_checkmate() or not cls._opponent_has_mate_in_one(probe)
            probe.pop()
            if safe:
                return True
        return False

    @staticmethod
    def _is_forced_recapture(board_before: chess.Board, move: chess.Move) -> bool:
        """Recognise an immediate recapture of the opponent's last capture."""
        if not board_before.move_stack or not board_before.is_capture(move):
            return False
        last_move = board_before.peek()
        return (
            board_before.is_capture(last_move)
            and move.to_square == last_move.to_square
        )

    @classmethod
    def _is_material_saving_capture(
        cls, board_before: chess.Board, move: chess.Move
    ) -> bool:
        """Treat a capture that removes a major existing material threat as forced.

        The comparison is deliberately conservative: it only applies to
        captures and requires the opponent's available SEE gain to fall by at
        least one minor piece after the move. This prevents a defensive
        recapture/take-off from being labelled Brilliant merely because it is
        the only practical way to avoid losing material.
        """
        if move not in board_before.legal_moves or not board_before.is_capture(move):
            return False
        mover = board_before.turn
        before = cls._capture_gains_by_piece(board_before, mover)
        if not before:
            return False
        before_exposure = sum(before.values())
        if before_exposure < BRILLIANT_MIN_NET_MATERIAL_LOSS:
            return False

        after = board_before.copy()
        after.push(move)
        after_exposure = sum(cls._capture_gains_by_piece(after, mover).values())
        return (
            before_exposure - after_exposure
            >= BRILLIANT_MIN_NET_MATERIAL_LOSS
        )

    @classmethod
    def classify_move(
        cls,
        board_before: chess.Board,
        move: chess.Move,
        ply_count: int,
        best_move: Optional[chess.Move],
        best_cp: float,
        actual_cp: float,
        second_cp: Optional[float] = None,
        is_mate_before: bool = False,
        is_mate_after: bool = False,
        mate_before: Optional[int] = None,
        mate_after: Optional[int] = None,
        sacrifice_material_loss: Optional[float] = None,
        book_max_ply: int = BOOK_MAX_PLY_DEFAULT,
        is_book_move: bool = False,
    ) -> Tuple[str, str, Tuple[int, int, int]]:
        """Classify a move using comparable engine evaluations and strict tags.

        All CP/WP values must be from the perspective of the player who made
        the move. Brilliant/Great are deliberately rare special labels; the
        ordinary categories are driven by the verified quality loss.

        ply_count - номер сыгранного полухода, 1-based. Book ставится только
        при точном совпадении сыгранного хода с записью Polyglot-книги.
        """
        # Вся логика категорий - в src/chess/move_judge.py.
        curve = cls.cp_to_classification_score
        category = move_judge.judge(
            board_before, move, best_move=best_move,
            best_wp=curve(float(best_cp)), actual_wp=curve(float(actual_cp)),
            second_wp=None if second_cp is None else curve(float(second_cp)),
            mate_before=mate_before if is_mate_before else None,
            mate_after=mate_after if is_mate_after else None,
            is_book=bool(is_book_move) and 0 < ply_count <= book_max_ply,
        )
        return category, CATEGORY_EMOJIS[category], CATEGORY_COLORS[category]

    @staticmethod
    def calculate_move_accuracy(
        wp_loss: float, best_wp: float = 50.0, actual_wp: float = 50.0
    ) -> float:
        """Convert a move's Lichess-style Win% loss into a 0..100 score.

        The exponential transform matches Lichess's published accuracy curve.
        ``wp_loss`` is a difference in the logistic CP-to-Win% scale returned
        by :meth:`cp_to_classification_score`, not Stockfish WDL expected score.
        Stockfish WDL remains the separate draw-aware expected-result metric
        used by the evaluation bar. This keeps labels and Accuracy on one scale
        without claiming to reproduce Chess.com's proprietary CAPS2 model.

        ``best_wp``/``actual_wp`` stay in the signature for API compatibility.
        """
        try:
            loss = max(0.0, min(100.0, float(wp_loss)))
        except (TypeError, ValueError):
            loss = 0.0
        # Constants and the +1 uncertainty correction follow Lichess's current
        # AccuracyPercent implementation. The public help page documents the
        # same exponential curve; this is not Chess.com's proprietary CAPS2.
        accuracy = (
            103.1668100711649 * math.exp(-0.04354415386753951 * loss)
            - 3.166924740191411 + 1.0
        )
        return max(0.0, min(100.0, accuracy))

    @classmethod
    def calculate_game_accuracy_by_positions(
        cls,
        white_win_percents: List[float],
        starting_color: bool = chess.WHITE,
    ) -> Dict[bool, Optional[float]]:
        """Calculate Lichess-style game Accuracy for both sides.

        ``white_win_percents`` contains the White-oriented Win% for the initial
        position followed by the position after every played ply. The algorithm
        uses adaptive sliding-window volatility weights and averages the
        volatility-weighted mean with the harmonic mean, matching Lichess's
        published game-level method. It is intentionally independent of clocks
        and time-control classes.
        """
        if len(white_win_percents) < 2:
            return {chess.WHITE: None, chess.BLACK: None}

        values = []
        for raw in white_win_percents:
            try:
                value = float(raw)
            except (TypeError, ValueError):
                return {chess.WHITE: None, chess.BLACK: None}
            if not math.isfinite(value):
                return {chess.WHITE: None, chess.BLACK: None}
            values.append(max(0.0, min(100.0, value)))

        move_count = len(values) - 1
        window_size = max(2, min(8, move_count // 10))
        window_size = min(window_size, len(values))

        # Lichess prepends the first window W-2 times so each move has exactly
        # one corresponding volatility weight, including the opening moves.
        windows = [values[:window_size] for _ in range(max(0, window_size - 2))]
        windows.extend(
            values[index:index + window_size]
            for index in range(len(values) - window_size + 1)
        )
        weights = [
            max(0.5, min(12.0, statistics.pstdev(window)))
            for window in windows
        ]
        if len(weights) != move_count:
            # Defensive fallback for malformed/very short external sequences.
            weights = [0.5] * move_count

        samples = {chess.WHITE: [], chess.BLACK: []}
        for index, volatility_weight in enumerate(weights):
            color = starting_color if index % 2 == 0 else not starting_color
            before_white = values[index]
            after_white = values[index + 1]
            if color == chess.WHITE:
                loss = before_white - after_white
            else:
                loss = after_white - before_white
            move_accuracy = cls.calculate_move_accuracy(max(0.0, loss))
            samples[color].append((move_accuracy, volatility_weight))

        result: Dict[bool, Optional[float]] = {}
        for color, color_samples in samples.items():
            if not color_samples:
                result[color] = None
                continue
            total_weight = sum(weight for _, weight in color_samples)
            weighted_mean = (
                sum(accuracy * weight for accuracy, weight in color_samples)
                / total_weight
            ) if total_weight > 0.0 else 0.0
            # Как в Lichess: ход ниже 1% считается за 1%, иначе один такой ход
            # обнулял всё гармоническое среднее и вдвое резал точность.
            harmonic_mean = len(color_samples) / sum(
                1.0 / max(1.0, accuracy) for accuracy, _ in color_samples
            )
            result[color] = max(
                0.0, min(100.0, (weighted_mean + harmonic_mean) / 2.0)
            )
        return result

    @staticmethod
    def _interpolate_table(x: float, table: List[Tuple[float, int]]) -> float:
        """Линейная интерполяция по монотонной таблице шкалы."""
        if x <= table[0][0]:
            return float(table[0][1])
        if x >= table[-1][0]:
            return float(table[-1][1])
        for i in range(len(table) - 1):
            x_lo, y_lo = table[i]
            x_hi, y_hi = table[i + 1]
            if x <= x_hi:
                if x_hi == x_lo:
                    return float(y_hi)
                t = (x - x_lo) / (x_hi - x_lo)
                return y_lo + (y_hi - y_lo) * t
        return float(table[-1][1])

    # ------------------------------------------------------------------
    # АГРЕГАЦИЯ ПО ИГРОКУ И РЕЙТИНГ
    # ------------------------------------------------------------------
    @staticmethod
    def move_weight(
        best_wp: float,
        actual_wp: float,
        is_forced: bool = False,
        is_book: bool = False,
        neutral: bool = False,
        cp_loss: Optional[float] = None,
    ) -> float:
        """Return the aggregation weight for an evaluated move.

        Every played, non-forced move has weight 1.0. Forced moves, explicitly
        book-tagged moves, and failed/neutral evaluations have weight 0.0.
        Position difficulty and score loss no longer modify the denominator:
        Accuracy already reflects the change in the Win% curve, while raw ACPL
        remains an ordinary per-move average.
        ``cp_loss`` is retained for call-site compatibility.
        """
        return 0.0 if (is_forced or is_book or neutral) else 1.0

    @classmethod
    def summarize_side(cls, stats: Dict[str, Any]) -> Dict[str, Any]:
        """Итоги одной стороны из накопленной статистики.

        Возвращает Accuracy, ordinary ACPL, число ходов в выборке и партийный
        performance estimate. Понимает старый формат накопленной статистики.
        """
        weight = float(stats.get("w_sum", stats.get("acc_count", 0)))
        sample_count = int(stats.get("sample_count", round(weight)))
        excluded_forced = int(stats.get("excluded_forced", 0))
        unscored_count = int(stats.get("unscored_count", 0))
        # Full reviews supply the volatility/harmonic game-level score. Older
        # saved review records fall back to their previous arithmetic average.
        game_accuracy = stats.get("game_accuracy")
        if weight <= 0.0:
            return {
                "accuracy": (float(game_accuracy) if game_accuracy is not None else None),
                "acpl": None, "rating": None,
                "rating_calibrated": ACCURACY_RATING_TABLE_CALIBRATED,
                "weight": 0.0, "sample_count": 0,
                "excluded_forced": excluded_forced,
                "unscored_count": unscored_count,
            }
        accuracy = (
            float(game_accuracy)
            if game_accuracy is not None
            else stats["acc_sum"] / weight
        )
        acpl = stats["cpl_sum"] / weight
        rating = cls.estimate_game_rating(acpl, accuracy, weight)
        return {
            "accuracy": accuracy, "acpl": acpl, "rating": rating,
            "rating_calibrated": ACCURACY_RATING_TABLE_CALIBRATED,
            "weight": weight, "sample_count": sample_count,
            "excluded_forced": excluded_forced,
            "unscored_count": unscored_count,
        }

    @classmethod
    def estimate_game_rating(
        cls,
        acpl: float,
        accuracy: Optional[float] = None,
        weight: Optional[float] = None,
    ) -> Optional[int]:
        """Estimate performance in this one game from game-level Accuracy.

        ACPL remains a separate diagnostic. It is deliberately not blended
        with Accuracy because both are transformations of the same engine
        evaluation loss. The single mapping is fitted offline from games played
        by Stockfish at documented UCI_Elo levels. Until a project-specific
        calibration has been run, the UI marks the result as approximate.

        This is neither the persistent account rating nor a time-control rating.
        """
        if accuracy is None:
            return None
        try:
            accuracy_clean = float(accuracy)
            sample_weight = float(weight) if weight is not None else 0.0
        except (TypeError, ValueError):
            return None
        if not math.isfinite(accuracy_clean) or not math.isfinite(sample_weight):
            return None
        if sample_weight < MIN_RATED_WEIGHT:
            return None

        accuracy_clean = max(0.0, min(100.0, accuracy_clean))
        estimated = cls._interpolate_table(accuracy_clean, ACCURACY_RATING_TABLE)
        trust = min(1.0, sample_weight / RATING_FULL_SAMPLE)
        estimated = RATING_PRIOR + (estimated - RATING_PRIOR) * trust
        return max(RATING_MIN, min(RATING_MAX, int(round(estimated))))
