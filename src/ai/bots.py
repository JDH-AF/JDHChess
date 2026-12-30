"""ИИ, кастомные пресеты и фоновые потоки ходов."""
import math
import random
import threading
import time
import chess
from src.chess import move_judge
import chess.engine
from src.core import game_state as gs
from src.core.settings import *
from src.chess.move_evaluator import ChessMoveEvaluator
from src.chess.opening_repertoire import repertoire_candidates, select_repertoire_move
from src.chess.opening_book import book_move_candidates
from src.ai.personality import move_preference_bonus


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

gaster_brain = None
think_result, move_result = {}, {}
_move_worker_generation = 0
_think_worker_generation = 0

# === КОНТРОЛИРУЕМАЯ МОДЕЛЬ ОШИБОК ДЛЯ БОТОВ 800-2300 ЭЛО ===
# Раньше слабость создавалась шансом сыграть ЛЮБОЙ случайный легальный ход.
# Это давало резкие, неестественные зевки после нескольких нормальных ходов.
# Теперь бот выбирает среди проанализированных движком вариантов: чем ниже Эло,
# тем шире допустимая потеря оценки и выше шанс выбрать неточность/зевок.
# Самый плохой ход из легальных ходов больше не добавляется в кандидаты искусственно.
WEAKEN_ELO_CEILING = 2301
WEAK_MULTIPV = 16
WEAK_DEPTH_TABLE = [
    (400, 1), (600, 2), (800, 3), (1000, 4), (1200, 5), (1300, 6), (1500, 7),
    (1700, 9), (1800, 10), (1900, 11), (2100, 13), (2300, 14),
]
WEAK_ERROR_TEMP_TABLE = [
    (400, 150.0), (600, 135.0), (800, 120.0), (1000, 105.0), (1200, 85.0), (1300, 72.0),
    (1500, 55.0), (1700, 40.0), (1800, 32.0), (1900, 25.0),
    (2100, 17.0), (2300, 11.0),
]
# Обычная зона ошибок: сюда попадают неточности и постепенная потеря качества.
WEAK_SAFE_LOSS_TABLE = [
    (400, 340.0), (600, 310.0), (800, 280.0), (1000, 250.0), (1200, 210.0), (1300, 170.0),
    (1500, 125.0), (1700, 90.0), (1800, 75.0), (1900, 55.0),
    (2100, 38.0), (2300, 24.0),
]
# Зевок возможен, но только среди реально проанализированных движком ходов.
# Жёсткий предел не позволяет модели выбрать совершенно проигранный вариант.
WEAK_HARD_LOSS_TABLE = [
    (400, 700.0), (600, 650.0), (800, 600.0), (1000, 560.0), (1200, 520.0), (1300, 460.0),
    (1500, 400.0), (1700, 360.0), (1800, 340.0), (1900, 300.0),
    (2100, 270.0), (2300, 240.0),
]
WEAK_BLUNDER_CHANCE_TABLE = [
    (400, 0.16), (600, 0.13), (800, 0.10), (1000, 0.075), (1200, 0.05), (1300, 0.03),
    (1500, 0.015), (1700, 0.008), (1800, 0.005), (1900, 0.003),
    (2100, 0.0015), (2300, 0.0007),
]


# --- Человекоподобные ошибки: усталость, тактика, динамика счёта, книга ---
# Три уровня ошибки: неточность -> ошибка -> зевок. Неточности возможны всегда,
# ошибки и зевки ограничены Эло и зависят от позиции и состояния партии.
WEAK_INACCURACY_SHARE = 0.5      # доля safe_loss_cp, до которой потеря считается «неточностью»
WEAK_MISTAKE_RATIO = 3.0         # шанс «ошибки» = шанс зевка * это число
WEAK_FATIGUE_DECAY = 0.82        # затухание «усталости» за каждый ход
WEAK_FATIGUE_MAX = 2.0
WEAK_FATIGUE_ERROR_GAIN = 0.9    # рост шанса ошибок на единицу усталости
WEAK_FATIGUE_TEMP_GAIN = 0.25
WEAK_ERROR_MULT_RANGE = (0.2, 2.5)
# Сколько полуходов бот играет по личному дебютному репертуару (слабые — меньше).
# Дебютная дисциплина масштабируется по НОМИНАЛЬНОМУ Эло, независимо от
# модели ошибок. Низкий уровень редко держится за теорию; уже 900 играет
# первые два полных хода почти всегда, а 1500+ получает доступ к основной
# линии дебюта. Вероятность фиксируется на партию и цвет, чтобы бот не бросал
# книгу случайно на каждом следующем полуходе.
OPENING_BOOK_POLICY_TABLE = [
    # Elo, max plies, adoption chance, max engine loss (centipawns)
    (400, 1, 0.03, 420.0),
    (800, 2, 0.10, 360.0),
    (900, 4, 0.92, 300.0),
    (1000, 6, 0.94, 250.0),
    (1100, 8, 0.95, 210.0),
    (1200, 10, 0.96, 175.0),
    (1300, 12, 0.97, 145.0),
    (1400, 14, 0.98, 120.0),
    (1500, 18, 0.985, 100.0),
    (1600, 20, 0.99, 85.0),
    (1700, 22, 0.992, 75.0),
    (1800, 24, 0.994, 65.0),
    (1900, 26, 0.996, 55.0),
    (2000, 28, 0.997, 48.0),
    (2100, 32, 0.998, 42.0),
    (2300, 38, 0.999, 35.0),
]
OPENING_BOOK_MAX_CANDIDATES = 12
OPENING_BOOK_SEARCH_DEPTH = 9
OPENING_BOOK_SEARCH_TIME = 0.16
_opening_book_commitments = {}
# Креативные жертвы Selels: жертва допустима не только как «почти лучший» ход.
SELELS_SAC_MAX_LOSS_CP = 150.0       # вне выигрыша: можно потерять до ~пешки относительно лучшего
SELELS_SAC_MIN_ACTUAL_CP = -160.0    # но не уходить в явно проигранную позицию (если уже не проигрывает)
SELELS_SAC_WINNING_CP = 350.0        # с этой оценки позиция считается выигранной
SELELS_SAC_KEEP_WINNING_CP = 250.0   # в выигрыше жертва любой «цены», пока остаётся такой плюс
SELELS_SAC_MATE_CP = 9000.0          # при форсированном мате жертва допустима только если мат сохраняется
SELELS_SAC_WIN_BOOST = 0.15          # в выигрыше жертвует ещё охотнее
SELELS_ERROR_MODEL = True        # Selels тоже делает человекоподобные ошибки уровня SELELS_ELO

# === ЧЕЛОВЕЧНОСТЬ: сдвиг шкалы, «недосмотры» и жадность ===
# Все таблицы выше индексируются ЭФФЕКТИВНЫМ Эло = Эло - сдвиг. Ботам с
# номинальным Эло ниже HUMAN_SCALE_FULL_BELOW сдвиг применяется полностью, к
# 2300 он плавно затухает до нуля. Хочешь слабее/сильнее — меняй только это число.
HUMAN_SCALE_OFFSET = 350.0
HUMAN_SCALE_FULL_BELOW = 1800.0
WEAK_ELO_FLOOR = 400.0
# Оценки кандидатов считаются на этой минимальной глубине: так потеря хода
# измеряется по реальной силе позиции, а слабость создаёт модель выбора
# (недосмотры/жадность/ошибки), а не мелкий поиск, который «не видит» зевки.
WEAK_REFERENCE_DEPTH = 10
WEAK_CP_CLAMP = 1500.0           # выше этой оценки «всё выиграно»; только мат в 1 виден всегда
# Недосмотр: бот не заметил угрозу своей фигуре и сыграл ход, который её не снимает.
WEAK_BLIND_CHANCE_TABLE = [
    (400, 0.38), (800, 0.26), (1200, 0.16), (1500, 0.09), (1800, 0.04), (2300, 0.008),
]
WEAK_BLIND_MAX = 0.6
OVERSIGHT_MIN_LOSS_CP = 60.0     # недосмотр должен реально стоить позиции, иначе это не ошибка
# Жадность: взятие «на халяву», которое на деле проигрывает (отравленная пешка).
WEAK_GREED_CHANCE_TABLE = [
    (400, 0.30), (800, 0.20), (1200, 0.12), (1500, 0.07), (1800, 0.03), (2300, 0.005),
]

# Память о партии по цвету бота: {chess.WHITE/BLACK: {"fatigue": float, "last_ply": int}}
_weak_game_states = {}


def _interp(x, table):
    """Линейная интерполяция по таблице [(x, y), ...] с обрезкой по краям."""
    if x <= table[0][0]:
        return float(table[0][1])
    if x >= table[-1][0]:
        return float(table[-1][1])
    for (x0, y0), (x1, y1) in zip(table, table[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return float(table[-1][1])


def _weak_move_profile(elo):
    """Параметры плавной ошибки: глубина, разброс, пределы и шанс зевка."""
    elo = _effective_elo(elo)
    return {
        "depth": max(1, int(round(_interp(elo, WEAK_DEPTH_TABLE)))),
        "temperature": max(1.0, _interp(elo, WEAK_ERROR_TEMP_TABLE)),
        "safe_loss_cp": max(0.0, _interp(elo, WEAK_SAFE_LOSS_TABLE)),
        "hard_loss_cp": max(0.0, _interp(elo, WEAK_HARD_LOSS_TABLE)),
        "blunder_chance": max(0.0, min(1.0, _interp(elo, WEAK_BLUNDER_CHANCE_TABLE))),
        "blind_chance": max(0.0, min(1.0, _interp(elo, WEAK_BLIND_CHANCE_TABLE))),
        "greed_chance": max(0.0, min(1.0, _interp(elo, WEAK_GREED_CHANCE_TABLE))),
    }


def _effective_elo(elo):
    """Номинальное Эло -> «человеческое» (сдвиг затухает к WEAKEN_ELO_CEILING)."""
    top = float(WEAKEN_ELO_CEILING - 1)
    elo = min(top, float(elo))
    span = max(1.0, top - float(HUMAN_SCALE_FULL_BELOW))
    fade = max(0.0, min(1.0, (top - elo) / span))
    return max(float(WEAK_ELO_FLOOR), min(2300.0, elo - HUMAN_SCALE_OFFSET * fade))


def _humanize_cp(cp):
    """Слабые боты видят мат в 1 всегда, а длинные маты и огромный перевес — как «выиграно»."""
    cp = float(cp)
    if cp >= 9998.0:
        return 10000.0
    return max(-WEAK_CP_CLAMP, min(WEAK_CP_CLAMP, cp))


_PIECE_VALUE = {
    chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3,
    chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0,
}


def _tactical_complexity(board):
    """Оценка тактической остроты позиции от 0 до 1.

    Шах, взятия, шахи в запасе и подвешенные/атакованные фигуры делают позицию
    «сложной»: именно там слабые игроки ошибаются чаще, а в тихих — редко.
    """
    try:
        score = 0.0
        if board.is_check():
            score += 0.35
        legal = list(board.legal_moves)
        captures = sum(1 for m in legal if board.is_capture(m))
        checks = sum(1 for m in legal if board.gives_check(m))
        score += min(0.30, captures * 0.05)
        score += min(0.15, checks * 0.05)

        loose = 0
        for color in (board.turn, not board.turn):
            for sq, piece in board.piece_map().items():
                if piece.color != color or piece.piece_type == chess.KING:
                    continue
                attackers = board.attackers(not color, sq)
                if not attackers:
                    continue
                value = _PIECE_VALUE[piece.piece_type]
                cheapest = min(
                    _PIECE_VALUE[board.piece_type_at(a)] or 99 for a in attackers
                )
                if not board.attackers(color, sq) or cheapest < value:
                    loose += 1
        score += min(0.30, loose * 0.10)
        return max(0.0, min(1.0, score))
    except Exception:
        return 0.35


def _weak_modifiers(board, best_cp, state):
    """Множители шанса ошибок и разброса: тактика, усталость, преимущество."""
    err = 1.0
    temp = 1.0
    if board is not None:
        err *= 0.45 + 1.2 * _tactical_complexity(board)
    if state is not None:
        fatigue = max(0.0, float(state.get("fatigue", 0.0)))
        err *= 1.0 + WEAK_FATIGUE_ERROR_GAIN * fatigue
        temp *= 1.0 + WEAK_FATIGUE_TEMP_GAIN * fatigue
    # Динамика счёта: в явном выигрыше — расслабляются, в проигрыше — суетятся.
    if best_cp >= 250.0:
        k = min(1.0, (best_cp - 250.0) / 450.0)
        err *= 1.0 + 0.35 * k
        temp *= 1.0 + 0.15 * k
    elif best_cp <= -250.0:
        k = min(1.0, (-250.0 - best_cp) / 450.0)
        err *= 1.0 + 0.25 * k
        temp *= 1.0 + 0.10 * k
    lo, hi = WEAK_ERROR_MULT_RANGE
    return max(lo, min(hi, err)), temp


def _update_weak_state(state, loss, profile):
    """Накопление: неточности копят «усталость», спокойные ходы её гасят."""
    if state is None:
        return
    fatigue = float(state.get("fatigue", 0.0)) * WEAK_FATIGUE_DECAY
    inacc_cap = profile["safe_loss_cp"] * WEAK_INACCURACY_SHARE
    if loss >= profile["safe_loss_cp"]:
        fatigue += 0.7
    elif loss > max(15.0, inacc_cap * 0.5):
        fatigue += 0.25
    state["fatigue"] = min(WEAK_FATIGUE_MAX, fatigue)
    state["last_loss"] = float(loss)


def _weak_state_for(board):
    """Состояние партии для бота, который ходит сейчас. Сбрасывается в новой партии."""
    color = board.turn
    ply = board.ply()
    state = _weak_game_states.get(color)
    if state is None or ply <= 1 or ply < state.get("last_ply", 0):
        state = {"fatigue": 0.0, "last_ply": ply}
        _weak_game_states[color] = state
    state["last_ply"] = ply
    return state


# === ЗДРАВЫЙ СМЫСЛ В ДЕБЮТЕ ДЛЯ БОТОВ 1400+ ===
# Это НЕ дополнительное ослабление и не изменение модели Эло: мы только не
# разрешаем модели ошибок выбирать очевидно бессмысленный ранний выход крайней
# пешкой. На первом ходу каждой стороны (1-й ход белых / ответ чёрных) a- и
# h-пешки исключены. В последующих ранних позициях движок может разрешить такой
# ход, если он действительно близок к лучшему продолжению или уже обоснован
# развитием/теорией. После первых пяти полных ходов правило не вмешивается.
OPENING_SANITY_MIN_ELO = 1400.0
OPENING_SANITY_MAX_PLY = 9
OPENING_FLANK_PAWN_MAX_LOSS_CP = 65.0
OPENING_MINOR_DEVELOPMENT_REQUIRED = 2


def _is_flank_pawn_push(board, move):
    """True for an a- or h-pawn push, regardless of whether it advances one/two squares."""
    if board is None or move is None:
        return False
    piece = board.piece_at(move.from_square)
    return bool(
        piece
        and piece.piece_type == chess.PAWN
        and chess.square_file(move.from_square) in (0, 7)
    )


def _developed_minor_count(board, color):
    """Count surviving knights/bishops no longer on their original home squares."""
    home_rank = 0 if color == chess.WHITE else 7
    home_squares = {
        chess.square(file_index, home_rank) for file_index in (1, 2, 5, 6)
    }
    return sum(
        1 for square, piece in board.piece_map().items()
        if piece.color == color
        and piece.piece_type in (chess.KNIGHT, chess.BISHOP)
        and square not in home_squares
    )


def _opening_flank_move_suppressed(board, move, elo, loss_cp=0.0):
    """Reject objectively poor early a/h-pawn moves without changing the Elo model."""
    try:
        if float(elo) < OPENING_SANITY_MIN_ELO:
            return False
    except (TypeError, ValueError):
        return False
    if board is None or board.ply() > OPENING_SANITY_MAX_PLY:
        return False
    if not _is_flank_pawn_push(board, move):
        return False

    # An unmotivated flank-pawn opening move is not a plausible choice at 1400+.
    # Apply to both colours: Black's first reply (1...a6 / 1...h6) is covered too.
    if board.ply() <= 1:
        return True

    # Later in the opening, allow thematic/theoretical ideas when the engine says
    # they are sound. Only suppress a flank pawn that is >65 cp below best while
    # the mover has not yet developed two minor pieces.
    return (
        _developed_minor_count(board, board.turn) < OPENING_MINOR_DEVELOPMENT_REQUIRED
        and float(loss_cp) > OPENING_FLANK_PAWN_MAX_LOSS_CP
    )


def _filter_opening_sanity_candidates(board, scored, elo):
    """Filter poor early flank-pawn candidates, retaining original engine scores."""
    items = list(scored or [])
    if not items or board is None:
        return items
    try:
        best_cp = max(float(cp) for _move, cp in items if cp is not None)
    except (TypeError, ValueError):
        return items

    filtered = []
    for move, cp in items:
        if cp is None:
            continue
        try:
            loss = max(0.0, best_cp - float(cp))
        except (TypeError, ValueError):
            continue
        if not _opening_flank_move_suppressed(board, move, elo, loss):
            filtered.append((move, cp))
    return filtered


def _opening_book_profile(elo):
    """Return the rating-scaled Polyglot opening policy for this bot."""
    elo = max(400.0, min(2300.0, float(elo)))
    return {
        "max_ply": max(1, int(round(_interp(
            elo, [(row[0], row[1]) for row in OPENING_BOOK_POLICY_TABLE]
        )))),
        "chance": max(0.0, min(1.0, _interp(
            elo, [(row[0], row[2]) for row in OPENING_BOOK_POLICY_TABLE]
        ))),
        "quality_window_cp": max(20.0, _interp(
            elo, [(row[0], row[3]) for row in OPENING_BOOK_POLICY_TABLE]
        )),
    }


def _opening_book_commitment_key(board, elo):
    """Keep the initial book/no-book decision stable for each game and side."""
    try:
        root_fen = board.root().fen()
    except Exception:
        root_fen = board.fen()
    try:
        session = int(gs.game_session_id)
    except (AttributeError, TypeError, ValueError):
        session = 0
    style = str(gs.current_bot_style or "generic")
    return session, root_fen, bool(board.turn), style, int(round(float(elo)))


def _weak_book_allowed(board, elo, rng=random):
    """Use a rating-scaled, per-game book commitment instead of per-move coin flips."""
    if board is None:
        return False
    try:
        profile = _opening_book_profile(elo)
        if board.ply() >= profile["max_ply"]:
            return False
        key = _opening_book_commitment_key(board, elo)
        if key not in _opening_book_commitments:
            _opening_book_commitments[key] = rng.random() < profile["chance"]
            # Avoid an unbounded cache in long-running analysis sessions.
            if len(_opening_book_commitments) > 256:
                oldest = next(iter(_opening_book_commitments))
                _opening_book_commitments.pop(oldest, None)
        return bool(_opening_book_commitments[key])
    except (TypeError, ValueError, OverflowError):
        return False


def clear_opening_book_commitments():
    """Clear per-game opening choices (used by tests and new-game setup)."""
    _opening_book_commitments.clear()


# Заметность угрозы: ферзь под боем виден почти всегда, пешку проглядеть легко.
# Множитель шанса «недосмотра» по стоимости самой ценной атакованной фигуры.
WEAK_THREAT_SALIENCE = ((1, 1.0), (3, 0.8), (5, 0.45), (9, 0.12))


def _threat_salience(value):
    factor = WEAK_THREAT_SALIENCE[0][1]
    for threshold, mult in WEAK_THREAT_SALIENCE:
        if value >= threshold:
            factor = mult
    return factor


def _loose_pieces(board, color):
    """Фигуры `color` под реальной угрозой: без защиты или атакованы более дешёвой фигурой."""
    loose = {}
    for sq, piece in board.piece_map().items():
        if piece.color != color or piece.piece_type == chess.KING:
            continue
        attackers = board.attackers(not color, sq)
        if not attackers:
            continue
        value = _PIECE_VALUE[piece.piece_type]
        cheapest = min(_PIECE_VALUE[board.piece_type_at(a)] or 99 for a in attackers)
        if not board.attackers(color, sq) or cheapest < value:
            loose[sq] = value
    return loose


def _oversight_pool(board, unique, best_cp, profile):
    """Ходы, которые не снимают угрозу своим фигурам и реально стоят позиции.

    Потеря считается от НАСТОЯЩЕГО лучшего хода (best_cp), а не от лучшего среди
    отфильтрованных: иначе сам зевок становился бы «эталоном» и пропадал.
    """
    me = board.turn
    before = _loose_pieces(board, me)
    if not before:
        return []
    before_value = sum(before.values())
    pool = []
    for move, cp in unique.items():
        loss = max(0.0, best_cp - cp)
        if loss < OVERSIGHT_MIN_LOSS_CP or loss > profile["hard_loss_cp"]:
            continue
        after = board.copy(stack=False)
        after.push(move)
        if sum(_loose_pieces(after, me).values()) >= before_value:
            pool.append((move, loss))
    return pool


def _greed_pool(board, unique, best_cp, profile):
    """Взятия, которые выглядят выгодно, но на деле хуже лучшего хода (отравленные)."""
    floor = profile["safe_loss_cp"] * WEAK_INACCURACY_SHARE
    me = board.turn
    pool = []
    for move, cp in unique.items():
        if not board.is_capture(move):
            continue
        loss = max(0.0, best_cp - cp)
        if floor < loss <= profile["hard_loss_cp"]:
            # Жадность - это зевок пешки/фигуры, а не ферзя или ладьи: взятие,
            # после которого наш ферзь/ладья остаётся под боем, не выбирается.
            after = board.copy(stack=False)
            after.push(move)
            if max(_loose_pieces(after, me).values(), default=0) >= 5:
                continue
            pool.append((move, loss))
    return pool


def _choose_weakened_candidate(scored, elo, rng=random, board=None, style=None, state=None):
    """Выбрать правдоподобный ход движка с учётом Эло, позиции и усталости.

    `scored` — пары (ход, centipawns) с точки зрения бота. Выбор идёт по трём
    уровням: неточность (обычно), ошибка (реже) и зевок (редко). Шансы ошибки и
    зевка растут в острых позициях, при накопленной «усталости» и в явно
    выигранных/проигранных позициях. Ход за пределом hard_loss_cp не выбирается.
    `state` (необязательный) хранит память о партии и обновляется на месте.
    """
    if not scored:
        return None

    unique = {}
    for move, cp in scored:
        if move is None or cp is None:
            continue
        try:
            cp = float(cp)
        except (TypeError, ValueError):
            continue
        if move not in unique or cp > unique[move]:
            unique[move] = cp
    if not unique:
        return None

    # Keep the unrestricted engine best as the loss reference, but prevent the
    # weakening model from selecting nonsensical opening a/h-pawn pushes at 1400+.
    best_cp = max(unique.values())
    unique = dict(_filter_opening_sanity_candidates(board, list(unique.items()), elo))
    if not unique:
        # Let the caller use its normal engine fallback if every analysed root was
        # filtered (this is safer than silently restoring a rejected flank push).
        return None
    best_move = max(unique.items(), key=lambda item: item[1])[0]
    profile = _weak_move_profile(elo)
    safe_cap = profile["safe_loss_cp"]
    inacc_cap = safe_cap * WEAK_INACCURACY_SHARE

    inaccuracies, mistakes, blunders = [], [], []
    for move, cp in unique.items():
        loss = max(0.0, best_cp - cp)
        if loss <= inacc_cap:
            inaccuracies.append((move, loss))
        elif loss <= safe_cap:
            mistakes.append((move, loss))
        elif loss <= profile["hard_loss_cp"]:
            blunders.append((move, loss))
    if not inaccuracies:
        inaccuracies = [(best_move, max(0.0, best_cp - unique[best_move]))]

    error_mult, temp_mult = _weak_modifiers(board, best_cp, state)
    blunder_p = min(0.5, profile["blunder_chance"] * error_mult)
    mistake_p = min(0.6, blunder_p * WEAK_MISTAKE_RATIO)
    # Сначала «человеческие» промахи: недосмотр угрозы и жадность. Их шанс растёт
    # в острых позициях и при усталости, как и у обычных ошибок.
    pool = None
    if board is not None:
        fatigue = max(0.0, float((state or {}).get("fatigue", 0.0)))
        human = (0.5 + _tactical_complexity(board)) * (1.0 + WEAK_FATIGUE_ERROR_GAIN * fatigue)
        threats = _loose_pieces(board, board.turn)
        salience = _threat_salience(max(threats.values())) if threats else 0.0
        blind_p = min(WEAK_BLIND_MAX, profile["blind_chance"] * human * salience)
        greed_p = min(0.5, profile["greed_chance"] * human)
        human_roll = rng.random()
        if human_roll < blind_p:
            candidates = _oversight_pool(board, unique, best_cp, profile)
            if candidates:
                pool = candidates
        elif human_roll < blind_p + greed_p:
            candidates = _greed_pool(board, unique, best_cp, profile)
            if candidates:
                pool = candidates

    if pool is None:
        roll = rng.random()
        if blunders and roll < blunder_p:
            pool = blunders
        elif mistakes and roll < blunder_p + mistake_p:
            pool = mistakes
        else:
            pool = inaccuracies

    temperature = max(1.0, profile["temperature"] * temp_mult)
    adjusted = []
    for move, loss in pool:
        style_bonus = move_preference_bonus(board, move, style) if board is not None else 0.0
        adjusted.append((move, max(0.0, loss - style_bonus)))
    min_adjusted_loss = min(loss for _, loss in adjusted)
    weights = [
        math.exp(-min(700.0, (loss - min_adjusted_loss) / temperature))
        for _, loss in adjusted
    ]
    chosen = rng.choices([move for move, _ in pool], weights=weights, k=1)[0]
    _update_weak_state(state, max(0.0, best_cp - unique[chosen]), profile)
    return chosen


def _reset_engine_to_full_strength(engine, supported_options):
    """Свои ограничения не должны накладываться на встроенные ограничения движка."""
    cfg = {}
    if "UCI_LimitStrength" in supported_options:
        cfg["UCI_LimitStrength"] = False
    if "Skill Level" in supported_options:
        cfg["Skill Level"] = 20
    if cfg:
        try:
            engine.configure(cfg)
        except Exception:
            pass


def _clear_engine_hash(engine, supported_options):
    """Forget everything searched before this move.

    The transposition table is shared by every search on this engine process.
    Deep analysis of the previous position leaves deep entries for the positions
    right after it, and even a depth-1 "800 Elo" bot then reads those deep
    scores and plays like a much stronger engine. Call under gs.engine_lock.
    """
    try:
        if "Clear Hash" in supported_options:
            engine.configure({"Clear Hash": None})
    except Exception:
        pass


def _weakened_move(engine, board, elo, move_time, supported_options, style=None):
    """Выбрать ход с плавной, контролируемой потерей качества. Вызывать под lock."""
    legal = list(board.legal_moves)
    if not legal:
        return None
    if len(legal) == 1:
        return legal[0]

    _reset_engine_to_full_strength(engine, supported_options)
    profile = _weak_move_profile(elo)
    move_time = max(0.05, float(move_time))
    # Кандидаты оцениваются достаточно глубоко, чтобы потеря хода была настоящей;
    # слабость задаёт модель выбора, а не «близорукий» поиск.
    limit = chess.engine.Limit(
        depth=max(profile["depth"], WEAK_REFERENCE_DEPTH), time=move_time
    )

    try:
        infos = _analyse(engine, board, limit, multipv=min(WEAK_MULTIPV, len(legal)))
        if not isinstance(infos, list):
            infos = [infos]
        scored = []
        for info in infos:
            pv = info.get("pv")
            score = info.get("score")
            if not pv or pv[0] not in legal or score is None:
                continue
            cp = score.pov(board.turn).score(mate_score=10000)
            if cp is None:
                continue
            scored.append((pv[0], _humanize_cp(cp)))

        move = _choose_weakened_candidate(
            scored, elo, board=board, style=style, state=_weak_state_for(board)
        )
        if move in legal:
            return move
        raise RuntimeError("движок не вернул легальные кандидаты MultiPV")

    except Exception as exc:
        # При сбое MultiPV не подменяем анализ случайным ходом: сначала просим
        # движок вернуть обычный лучший ход в ограниченном безопасном поиске.
        print(f"[Bot Core]> MultiPV недоступен ({exc}); выполняю резервный поиск.")
        try:
            result = _play(engine, 
                board,
                chess.engine.Limit(depth=max(2, min(6, profile["depth"])), time=min(move_time, 1.2)),
            )
            if result.move in legal:
                return result.move
        except Exception as fallback_exc:
            print(f"[Bot Core]> Резервный поиск тоже не удался: {fallback_exc}")
        return legal[0]


def _try_personal_repertoire_move(engine, board, profile, reference_infos=None, elo=None):
    """Return a sound personal-book move, or None to continue normal engine play.

    Must be called while holding ``gs.engine_lock``. The opening index only
    supplies candidate moves; unrestricted engine analysis remains the quality
    reference, so a deviation or a strategically dubious line cannot trap a bot.
    """
    if not profile:
        return None
    candidates = repertoire_candidates(board, profile)
    if not candidates:
        return None

    candidate_moves = [item["move"] for item in candidates]
    if elo is not None and float(elo) >= OPENING_SANITY_MIN_ELO and board.ply() <= 1:
        candidate_moves = [
            move for move in candidate_moves
            if not _is_flank_pawn_push(board, move)
        ]
    if not candidate_moves:
        return None
    try:
        limit = chess.engine.Limit(depth=9, time=0.18)
        if reference_infos is None:
            reference_infos = _analyse(engine, board, limit, multipv=1)
        reference_list = reference_infos if isinstance(reference_infos, list) else [reference_infos]
        reference_cps = []
        for info in reference_list:
            if not isinstance(info, dict) or info.get("score") is None:
                continue
            cp = info["score"].pov(board.turn).score(mate_score=10000)
            if cp is not None:
                reference_cps.append(float(cp))
        if not reference_cps:
            return None
        best_cp = max(reference_cps)

        repertoire_infos = _analyse(engine, 
            board,
            limit,
            multipv=len(candidate_moves),
            root_moves=candidate_moves,
        )
        if not isinstance(repertoire_infos, list):
            repertoire_infos = [repertoire_infos]
        scores = {}
        for info in repertoire_infos:
            if not isinstance(info, dict):
                continue
            pv = info.get("pv") or []
            score = info.get("score")
            if not pv or pv[0] not in candidate_moves or score is None:
                continue
            cp = score.pov(board.turn).score(mate_score=10000)
            if cp is not None:
                scores[pv[0]] = float(cp)

        if elo is not None:
            scores = dict(_filter_opening_sanity_candidates(board, list(scores.items()), elo))
        chosen = select_repertoire_move(board, profile, scores, float(best_cp))
        if chosen is not None:
            print(f"[Opening/{profile}] Selected {chosen.uci()} from the personal repertoire.")
        return chosen
    except Exception as exc:
        # Some UCI bridges/engine builds do not support a constrained MultiPV
        # request. A repertoire failure must never prevent the normal search.
        print(f"[Opening/{profile}] Repertoire search skipped: {exc}")
        return None


def _try_polyglot_book_move(engine, board, elo):
    """Choose a legal Polyglot continuation, checked against a fresh engine search.

    All configured .bin files are considered by opening_book.py. The rating
    policy controls both how far a bot follows the database and how much
    engine-evaluation loss it is willing to accept for a theoretical move.
    Must be called while holding ``gs.engine_lock``.
    """
    if board is None:
        return None
    try:
        policy = _opening_book_profile(elo)
        candidates = book_move_candidates(board, max_ply=policy["max_ply"])
        if not candidates:
            return None
        candidates = candidates[:OPENING_BOOK_MAX_CANDIDATES]
        candidate_by_move = {item["move"]: item for item in candidates}
        candidate_moves = list(candidate_by_move)
        if float(elo) >= OPENING_SANITY_MIN_ELO:
            candidate_moves = [move for move in candidate_moves if not (
                board.ply() <= OPENING_SANITY_MAX_PLY and _is_flank_pawn_push(board, move)
            )]
        if not candidate_moves:
            return None

        limit = chess.engine.Limit(
            depth=OPENING_BOOK_SEARCH_DEPTH,
            time=OPENING_BOOK_SEARCH_TIME,
        )
        reference = _analyse(engine, board, limit, multipv=1)
        reference_list = reference if isinstance(reference, list) else [reference]
        best_scores = []
        for info in reference_list:
            if not isinstance(info, dict) or info.get("score") is None:
                continue
            cp = info["score"].pov(board.turn).score(mate_score=10000)
            if cp is not None:
                best_scores.append(float(cp))
        if not best_scores:
            return None
        best_cp = max(best_scores)

        analysed = _analyse(
            engine, board, limit,
            multipv=len(candidate_moves), root_moves=candidate_moves,
        )
        analysed = analysed if isinstance(analysed, list) else [analysed]
        scored = {}
        for info in analysed:
            if not isinstance(info, dict):
                continue
            pv = info.get("pv") or []
            score = info.get("score")
            if not pv or pv[0] not in candidate_by_move or score is None:
                continue
            cp = score.pov(board.turn).score(mate_score=10000)
            if cp is None:
                continue
            gap = max(0.0, best_cp - float(cp))
            if gap <= policy["quality_window_cp"]:
                scored[pv[0]] = (float(cp), gap)

        if float(elo) >= OPENING_SANITY_MIN_ELO:
            safe = {
                move for move, _cp in _filter_opening_sanity_candidates(
                    board, [(move, data[0]) for move, data in scored.items()], float(elo)
                )
            }
            scored = {move: data for move, data in scored.items() if move in safe}
        if not scored:
            return None

        pool, weights = [], []
        temperature = max(22.0, policy["quality_window_cp"] * 0.55)
        for move, (_cp, gap) in scored.items():
            book_data = candidate_by_move[move]
            book_weight = max(1.0, float(book_data["weight"]))
            consensus = 1.0 + min(3, max(0, int(book_data.get("support", 1)) - 1)) * 0.08
            quality_weight = math.exp(-min(700.0, gap / temperature))
            pool.append(move)
            weights.append(math.sqrt(book_weight) * consensus * quality_weight)
        chosen = random.choices(pool, weights=weights, k=1)[0]
        print(
            f"[Opening/Polyglot] Elo {float(elo):.0f}: selected {chosen.uci()} "
            f"({len(scored)} sound book candidate(s), limit {policy['max_ply']} plies)."
        )
        return chosen
    except Exception as exc:
        print(f"[Opening/Polyglot] Book search skipped: {exc}")
        return None


def _style_preferred_engine_move(engine, board, style, move_time, elo=None):
    """Pick a character-favoured move only from a tight near-best MultiPV set."""
    if style not in ("gaster", "jdh"):
        return None
    legal = list(board.legal_moves)
    if len(legal) < 2:
        return legal[0] if legal else None
    try:
        infos = _analyse(engine, 
            board,
            chess.engine.Limit(time=max(0.08, min(0.28, float(move_time) * 0.12)), depth=10),
            multipv=min(8, len(legal)),
        )
        if not isinstance(infos, list):
            infos = [infos]
        scored = []
        for info in infos:
            pv = info.get("pv") or []
            score = info.get("score")
            if not pv or pv[0] not in legal or score is None:
                continue
            cp = score.pov(board.turn).score(mate_score=10000)
            if cp is not None:
                scored.append((pv[0], float(cp)))
        if not scored:
            return None
        if elo is not None:
            scored = _filter_opening_sanity_candidates(board, scored, elo)
        if not scored:
            return None
        best_cp = max(cp for _, cp in scored)
        window = 28.0 if style == "gaster" else 48.0
        shortlist = [(move, cp) for move, cp in scored if best_cp - cp <= window]
        if not shortlist:
            shortlist = [max(scored, key=lambda item: item[1])]
        return max(
            shortlist,
            key=lambda item: item[1] + move_preference_bonus(board, item[0], style),
        )[0]
    except Exception as exc:
        print(f"[Bot Style/{style}] Preference search skipped: {exc}")
        return None


def bot_gaster_move():
    if gs.engine and gs.current_bot_persona:
        with gs.engine_lock:   #type: ignore
            try:
                supported_options = gs.engine.options
            except Exception:
                supported_options = {}

            depth_cap = None
            persona = gs.current_bot_persona
            is_full_strength = bool(persona.get("is_true_form") or persona.get("max_strength"))
            target_elo = persona.get("elo")
            skill = persona.get("skill")
            # Старые Gaster-персоны задавались только через Skill Level. Для
            # определения профиля переводим их в ту же шкалу Эло, не меняя
            # способ настройки сильных (выше 2300) персон.
            profile_elo = target_elo
            if profile_elo is None and skill is not None:
                profile_elo = skill_to_elo(skill)
            controlled_errors = (
                not is_full_strength
                and profile_elo is not None
                and profile_elo < WEAKEN_ELO_CEILING
                and (persona.get("weaken") or skill is not None or target_elo is not None)
            )

            if not is_full_strength:
                _clear_engine_hash(gs.engine, supported_options)

            # Contempt раньше применялся ПОСЛЕ слабого хода, до которого функция
            # уже успевала выйти. Теперь стиль реально влияет на сам поиск.
            if "contempt" in persona and "Contempt" in supported_options:
                try:
                    gs.engine.configure({"Contempt": persona["contempt"]})
                except Exception:
                    pass

            if is_full_strength:
                # Restore both options: otherwise a previous easy/custom bot can
                # leave Skill Level below 20 even after strength limiting is disabled.
                _reset_engine_to_full_strength(gs.engine, supported_options)
            elif controlled_errors:
                try:
                    # Personal-repertoire quality checks must not inherit an
                    # older UCI_Elo/Skill Level setting from another bot.
                    _reset_engine_to_full_strength(gs.engine, supported_options)
                    if _weak_book_allowed(gs.board, profile_elo):
                        repertoire_move = _try_personal_repertoire_move(
                            gs.engine, gs.board.copy(), gs.current_bot_style,
                            elo=profile_elo,
                        )
                        if repertoire_move is not None:
                            return repertoire_move
                        polyglot_move = _try_polyglot_book_move(
                            gs.engine, gs.board.copy(), profile_elo
                        )
                        if polyglot_move is not None:
                            return polyglot_move
                    return _weakened_move(
                        gs.engine, gs.board, profile_elo,
                        persona.get("time", 0.5), supported_options,
                        style=gs.current_bot_style,
                    )
                except Exception as exc:
                    print(f"[Gaster Core]> Ошибка контролируемого ослабления: {exc}")
                    legal = list(gs.board.legal_moves)
                    if not legal:
                        return None
                    try:
                        fallback = _play(gs.engine, gs.board, chess.engine.Limit(depth=5, time=0.35))
                        if fallback.move in legal:
                            return fallback.move
                    except Exception:
                        pass
                    return legal[0]
            else:
                target_elo = persona.get("elo")
                elo_opt = supported_options.get("UCI_Elo") if hasattr(supported_options, "get") else None
                elo_min = getattr(elo_opt, "min", None) if elo_opt else None
                elo_max = getattr(elo_opt, "max", None) if elo_opt else None

                cfg = {}
                if (
                    target_elo is not None
                    and "UCI_LimitStrength" in supported_options
                    and "UCI_Elo" in supported_options
                    and elo_min is not None
                    and target_elo >= elo_min
                ):
      
                    clamped_elo = max(elo_min, min(elo_max if elo_max is not None else target_elo, target_elo))
                    cfg["UCI_LimitStrength"] = True
                    cfg["UCI_Elo"] = clamped_elo
                else:
                    if "UCI_LimitStrength" in supported_options:
                        cfg["UCI_LimitStrength"] = False
                    if "Skill Level" in supported_options:
                        cfg["Skill Level"] = gs.current_bot_persona["skill"]

                if cfg:
                    try: gs.engine.configure(cfg)
                    except Exception: pass

            if profile_elo is None:
                profile_elo = 2300.0
            if _weak_book_allowed(gs.board, profile_elo):
                repertoire_move = _try_personal_repertoire_move(
                    gs.engine, gs.board.copy(), gs.current_bot_style,
                    elo=profile_elo,
                )
                if repertoire_move is not None:
                    return repertoire_move
                polyglot_move = _try_polyglot_book_move(
                    gs.engine, gs.board.copy(), profile_elo
                )
                if polyglot_move is not None:
                    return polyglot_move

            if not is_full_strength:
                style_move = _style_preferred_engine_move(
                    gs.engine, gs.board.copy(), gs.current_bot_style,
                    gs.current_bot_persona.get("time", 0.5),
                    elo=profile_elo,
                )
                if style_move is not None:
                    return style_move

            try:
                limit_kwargs = {"time": gs.current_bot_persona["time"]}
                if depth_cap is not None:
                    limit_kwargs["depth"] = depth_cap#type: ignore
                result = _play(gs.engine, gs.board, chess.engine.Limit(**limit_kwargs))#type: ignore
                return result.move
            except Exception as e:
                print(f"[Gaster Core]> Ошибка движка при выборе хода: {e}")
                legal = list(gs.board.legal_moves)
                if not legal:
                    return None
                try:
                    fallback = _play(gs.engine, gs.board, chess.engine.Limit(depth=5, time=0.35))
                    if fallback.move in legal:
                        return fallback.move
                except Exception:
                    pass
                return legal[0]
    else:
        legal = list(gs.board.legal_moves)
        return random.choice(legal) if legal else None

def activate_true_form_engine():
    if gs.engine_reckless:
        gs.engine = gs.engine_reckless
        print("[Система]> Смена движка: Reckless активирован.")
        return

    print("[Система]> Reckless.exe недоступен — форсирую максимальную силу текущего движка для True Form.")
    if not gs.engine:
        return
    try:
        with gs.engine_lock:#type: ignore
            try:
                supported_options = gs.engine.options
            except Exception:
                supported_options = {}
            cfg = {}
            if "UCI_LimitStrength" in supported_options:
                cfg["UCI_LimitStrength"] = False
            if "Skill Level" in supported_options:
                cfg["Skill Level"] = 20
            if "Contempt" in supported_options:
                cfg["Contempt"] = 300
            if cfg:
                gs.engine.configure(cfg)
    except Exception as e:
        print(f"[Система]> Не удалось форсировать усиление движка: {e}")

def skill_to_elo(skill):
    """Переводит Skill Level движка (0-20) в примерный рейтинг Эло по SKILL_TO_ELO_TABLE."""
    idx = max(0, min(len(SKILL_TO_ELO_TABLE) - 1, int(round(skill))))
    return SKILL_TO_ELO_TABLE[idx]

def elo_tier_info(elo):
    """Возвращает (метка, цвет) понятного уровня силы для данного примерного Эло."""
    for threshold, label, color in CUSTOM_BOT_ELO_TIERS:
        if elo < threshold:
            return label, color
    last = CUSTOM_BOT_ELO_TIERS[-1]
    return last[1], last[2]

def difficulty_preset_label(skill):
    """Название пресета сложности, если текущий skill точно совпадает с одним из них, иначе 'Custom'."""
    for preset in CUSTOM_DIFFICULTY_PRESETS:
        if preset["skill"] == skill:
            return preset["name"]
    return "Custom"

def style_preset_label(contempt):
    """Название пресета стиля игры, если текущий contempt точно совпадает с одним из них, иначе 'Custom'."""
    for preset in CUSTOM_STYLE_PRESETS:
        if preset["contempt"] == contempt:
            return preset["name"]
    return "Custom"

def time_preset_label(move_time):
    """Название пресета скорости хода, если текущее время примерно совпадает с одним из них, иначе 'Custom'."""
    for preset in CUSTOM_TIME_PRESETS:
        if abs(preset["time"] - move_time) < 0.01:
            return preset["name"]
    return "Custom"


def _custom_profile_key(side=None):
    """Возвращает ключ профиля Custom Bot для редактора или стороны партии."""
    if side in (chess.WHITE, "white", "w", "White", "WHITE"):
        return "white"
    if side in (chess.BLACK, "black", "b", "Black", "BLACK"):
        return "black"
    if gs.bot_vs_bot:
        return "white" if gs.board.turn == chess.WHITE else "black"
    return "white"


def save_custom_bot_profile(side=None):
    """Сохраняет текущий буфер настроек в независимый профиль выбранной стороны."""
    key = _custom_profile_key(side if side is not None else gs.custom_settings_side)
    profile = gs.custom_bot_profiles.setdefault(key, {})
    profile.update({
        "engine": gs.custom_bot_engine,
        "skill": gs.custom_bot_skill,
        "time": gs.custom_bot_time,
        "contempt": gs.custom_bot_contempt,
        "diff_preset_index": gs.custom_bot_diff_preset_index,
        "style_preset_index": gs.custom_bot_style_preset_index,
        "time_preset_index": gs.custom_bot_time_preset_index,
    })


def load_custom_bot_profile(side="white"):
    """Загружает в существующие переменные редактора профиль Белых или Чёрных."""
    key = _custom_profile_key(side)
    profile = gs.custom_bot_profiles.get(key, {})
    gs.custom_settings_side = key
    gs.custom_bot_engine = profile.get("engine", "stockfish")
    gs.custom_bot_skill = int(profile.get("skill", 10))
    gs.custom_bot_time = float(profile.get("time", 1.0))
    gs.custom_bot_contempt = int(profile.get("contempt", 0))
    gs.custom_bot_diff_preset_index = int(profile.get("diff_preset_index", 3))
    gs.custom_bot_style_preset_index = int(profile.get("style_preset_index", 2))
    gs.custom_bot_time_preset_index = int(profile.get("time_preset_index", 2))

def apply_difficulty_preset(index):
    """Применяет пресет сложности по индексу (с зацикливанием по списку)."""
    index = index % len(CUSTOM_DIFFICULTY_PRESETS)
    gs.custom_bot_diff_preset_index = index
    gs.custom_bot_skill = CUSTOM_DIFFICULTY_PRESETS[index]["skill"]
    save_custom_bot_profile()

def apply_style_preset(index):
    """Применяет пресет стиля игры по индексу (с зацикливанием по списку)."""
    index = index % len(CUSTOM_STYLE_PRESETS)
    gs.custom_bot_style_preset_index = index
    gs.custom_bot_contempt = CUSTOM_STYLE_PRESETS[index]["contempt"]
    save_custom_bot_profile()

def apply_time_preset(index):
    """Применяет пресет скорости хода по индексу (с зацикливанием по списку)."""
    index = index % len(CUSTOM_TIME_PRESETS)
    gs.custom_bot_time_preset_index = index
    gs.custom_bot_time = CUSTOM_TIME_PRESETS[index]["time"]
    save_custom_bot_profile()

def nudge_difficulty(delta):
    """Точечная подстройка Skill Level на delta (0-20), не привязана к пресетам."""
    gs.custom_bot_skill = max(0, min(20, gs.custom_bot_skill + delta))
    for i, preset in enumerate(CUSTOM_DIFFICULTY_PRESETS):
        if preset["skill"] == gs.custom_bot_skill:
            gs.custom_bot_diff_preset_index = i
            break
    save_custom_bot_profile()

def nudge_style(delta):
    """Точечная подстройка Contempt на delta, не привязана к пресетам."""
    gs.custom_bot_contempt = max(-300, min(300, gs.custom_bot_contempt + delta))
    for i, preset in enumerate(CUSTOM_STYLE_PRESETS):
        if preset["contempt"] == gs.custom_bot_contempt:
            gs.custom_bot_style_preset_index = i
            break
    save_custom_bot_profile()

def nudge_time(delta):
    """Точечная подстройка времени на ход на delta секунд, не привязана к пресетам."""
    gs.custom_bot_time = round(max(0.1, min(15.0, gs.custom_bot_time + delta)), 1)
    for i, preset in enumerate(CUSTOM_TIME_PRESETS):
        if abs(preset["time"] - gs.custom_bot_time) < 0.01:
            gs.custom_bot_time_preset_index = i
            break
    save_custom_bot_profile()

def prepare_custom_bot_persona(side=None):
    """Подготавливает Custom Bot по профилю нужной стороны, не смешивая настройки."""
    gs.current_bot_style = None
    key = _custom_profile_key(side)
    profile = gs.custom_bot_profiles.get(key, {})
    engine_name = profile.get("engine", "stockfish")
    target_engine = gs.engine_reckless if engine_name == "reckless" else gs.engine_stockfish
    if target_engine is not None:
        gs.engine = target_engine
    else:
        gs.engine = gs.engine_stockfish or gs.engine_reckless or gs.engine

    skill = max(0, min(20, int(profile.get("skill", gs.custom_bot_skill))))
    move_time = max(0.1, min(15.0, float(profile.get("time", gs.custom_bot_time))))
    contempt = max(-300, min(300, int(profile.get("contempt", gs.custom_bot_contempt))))
    elo = skill_to_elo(skill)
    diff_label = difficulty_preset_label(skill)
    style_label = style_preset_label(contempt)

    gs.current_bot_persona = {
        "name": f"Custom {key.title()} ({diff_label} / {style_label})",
        "skill": skill,
        "time": move_time,
        "contempt": contempt,
        "elo": elo,
        "weaken": True,   # слабые уровни ослабляются вручную (см. _weakened_move)
        "max_strength": skill >= 20,
    }


def prepare_character_persona(bot_id, side=None):
    """Bind a character's stable chess identity to one technical persona."""
    if bot_id == 1:
        style = "gaster"
        choices = BOT_PERSONAS
        fallback = {"name": "Gaster", "skill": 17, "time": 1.0, "contempt": 0}
    elif bot_id == 2:
        style = "jdh"
        choices = JDH_PERSONAS
        fallback = {"name": "JDH", "skill": 17, "time": 1.0, "contempt": 0}
    elif bot_id == 5:
        style = "selels"
        choices = None
        fallback = {"name": "Selels", "skill": 12, "time": SELELS_MOVE_TIME,
                    "contempt": 55, "elo": SELELS_ELO}
    else:
        gs.current_bot_style = None
        return gs.current_bot_persona

    gs.current_bot_style = style
    if (bot_id == 1 and gs.gaster_true_form_active):
        # True Form is a permanent phase of this match, not a fresh random draw.
        if not isinstance(gs.current_bot_persona, dict):
            gs.current_bot_persona = {
                "name": "GASTER TRUE FORM", "skill": 20,
                "time": TRUE_FORM_MOVE_TIME, "contempt": 0,
                "is_true_form": True, "character_style": "gaster",
            }
        else:
            gs.current_bot_persona["character_style"] = "gaster"
            gs.current_bot_persona["is_true_form"] = True
        return gs.current_bot_persona
    if (isinstance(gs.current_bot_persona, dict)
            and gs.current_bot_persona.get("character_style") == style):
        return gs.current_bot_persona

    persona = dict(random.choice(choices)) if choices else dict(fallback)
    persona["character_style"] = style
    gs.current_bot_persona = persona
    return persona


def prepare_bot_vs_bot_persona(bot_id, side):
    """Выбирает движок и персону для конкретного бота в автоматическом матче."""
    key = _custom_profile_key(side)
    gs.active_match_bot_id = bot_id
    if bot_id == 3:
        prepare_custom_bot_persona(key)
        return

    # Keep a distinct technical persona per bot and side for the whole match.
    gs.engine = gs.engine_stockfish or gs.engine_reckless or gs.engine
    cache_key = f"{int(bot_id)}:{'white' if side == chess.WHITE else 'black'}"
    cached = gs.bot_vs_bot_personas.get(cache_key)
    if cached is None:
        if bot_id == 1:
            cached = dict(random.choice(BOT_PERSONAS))
            cached["character_style"] = "gaster"
        elif bot_id == 2:
            cached = dict(random.choice(JDH_PERSONAS))
            cached["character_style"] = "jdh"
        elif bot_id == 5:
            cached = {
                "name": "Selels", "skill": 12, "time": SELELS_MOVE_TIME,
                "contempt": 55, "elo": SELELS_ELO, "character_style": "selels",
            }
        else:
            cached = {"name": "Fallback Bot", "skill": 10, "time": 0.5, "contempt": 0}
        gs.bot_vs_bot_personas[cache_key] = dict(cached)
    gs.current_bot_persona = dict(cached)
    gs.current_bot_style = cached.get("character_style") or {
        1: "gaster", 2: "jdh", 5: "selels"
    }.get(bot_id)


def bot_jevil_move():
    """Jevil's controlled-chaos move: choose randomly among sound engine candidates."""
    legal = list(gs.board.legal_moves)
    if not legal:
        return None
    if len(legal) == 1:
        return legal[0]

    engine = gs.engine or gs.engine_stockfish or gs.engine_reckless
    if engine is None:
        return random.choice(legal)

    try:
        with gs.engine_lock:  # type: ignore[arg-type]
            try:
                supported_options = engine.options
            except Exception:
                supported_options = {}
            _reset_engine_to_full_strength(engine, supported_options)
            # Jevil has no selectable Elo tier; a modest 1100-Elo book profile
            # gives him basic opening structure, then his chaos picker takes over.
            if _weak_book_allowed(gs.board, 1100):
                book_move = _try_polyglot_book_move(engine, gs.board.copy(), 1100)
                if book_move is not None:
                    return book_move
            infos = _analyse(engine, 
                gs.board,
                chess.engine.Limit(depth=6, time=0.36),
                multipv=min(8, len(legal)),
            )
        if not isinstance(infos, list):
            infos = [infos]

        scored = []
        for info in infos:
            pv = info.get("pv")
            score = info.get("score")
            if not pv or score is None or pv[0] not in legal:
                continue
            cp = score.pov(gs.board.turn).score(mate_score=10000)
            cp = max(-5000.0, min(5000.0, float(cp)))
            scored.append((pv[0], cp))
        if not scored:
            raise RuntimeError("Stockfish returned no MultiPV candidates")

        best_cp = max(cp for _, cp in scored)
        # Most candidates stay within 250 centipawns of the best line. On rare
        # turns a wider window is allowed so Jevil can produce a surprising move.
        window = 470.0 if random.random() < 0.10 else 320.0
        shortlist = [(move, cp) for move, cp in scored if best_cp - cp <= window]
        if not shortlist:
            shortlist = [max(scored, key=lambda item: item[1])]
        temperature = 125.0
        weights = [max(0.015, pow(2.718281828, -(best_cp - cp) / temperature))
                   for _, cp in shortlist]
        return random.choices([move for move, _ in shortlist], weights=weights, k=1)[0]
    except Exception as exc:
        print(f"[Jevil Core]> MultiPV failed; using safe legal fallback: {exc}")
        # On engine failure, retain legality and avoid breaking the match loop.
        return random.choice(legal)


def _selels_hunt_priority(board, move):
    """Rank a legal move by safe-looking pressure it creates on enemy material.

    Captures are always considered. Quiet moves are included when they create
    a new attack, overload/remove a defender, or improve the attack/defence
    balance on an enemy non-king piece. Engine scoring filters poisoned ideas.
    """
    if move not in board.legal_moves:
        return 0.0

    mover = board.turn
    enemy = not mover
    after = board.copy()
    after.push(move)
    priority = 0.0
    if move.promotion is not None:
        priority += 18.0

    if board.is_capture(move):
        victim = board.piece_at(move.to_square)
        if board.is_en_passant(move):
            victim_value = float(PIECE_VALUES[chess.PAWN])
        else:
            victim_value = float(PIECE_VALUES.get(victim.piece_type, 0)) if victim else 0.0
        attacker = board.piece_at(move.from_square)
        attacker_value = float(PIECE_VALUES.get(attacker.piece_type, 0)) if attacker else 0.0
        priority += 10.0 + victim_value * 3.0 + max(0.0, victim_value - attacker_value) * 2.0

    # Look for a new attack produced by the move, including discovered attacks
    # and forks. Attacks that remain adequately defended do not get a bonus.
    for square, piece in after.piece_map().items():
        if piece.color != enemy or piece.piece_type == chess.KING:
            continue
        current_attackers = set(after.attackers(mover, square))
        if not current_attackers:
            continue
        previous_piece = board.piece_at(square)
        previous_attackers = (
            set(board.attackers(mover, square))
            if previous_piece is not None and previous_piece.color == enemy
            else set()
        )
        previous_defenders = (
            set(board.attackers(enemy, square))
            if previous_piece is not None and previous_piece.color == enemy
            else set()
        )
        new_attackers = current_attackers - previous_attackers
        defenders = set(after.attackers(enemy, square))
        became_vulnerable = (
            len(current_attackers) > len(defenders)
            and len(previous_attackers) <= len(previous_defenders)
        )
        defender_pressure = len(previous_defenders) - len(defenders)
        if not new_attackers and not became_vulnerable and defender_pressure <= 0:
            continue
        target_value = float(PIECE_VALUES.get(piece.piece_type, 0))
        if len(current_attackers) > len(defenders):
            priority += target_value * 4.0 + (8.0 if not defenders else 3.0)
        else:
            # Even a defended target is worth examining: the move may create a
            # fork, overload the defender, or make a later capture possible.
            priority += target_value * 1.5 + 1.0

    if after.is_check():
        priority += 2.0
    return priority


def _selels_hunt_root_moves(board, legal, priorities=None):
    """Return a bounded, ordered list of captures and concrete new threats."""
    ranked = []
    for move in legal:
        priority = (
            priorities[move] if priorities is not None and move in priorities
            else _selels_hunt_priority(board, move)
        )
        if priority > 0.0:
            ranked.append((priority, move))
    ranked.sort(key=lambda item: (item[0], item[1].uci()), reverse=True)
    return [move for _, move in ranked[:max(1, int(SELELS_HUNT_MAX_ROOT_MOVES))]]


def bot_selels_move(board=None, engine=None, analyse=None, lock=None):
    """Play near 2000 Elo while explicitly searching for enemy material targets."""
    # Партии с часами передают свою доску, движок и анализ с расчётом времени.
    board = (gs.board if board is None else board).copy()
    analyse = analyse or _analyse
    lock = lock or gs.engine_lock
    legal = list(board.legal_moves)
    if not legal:
        return None
    if len(legal) == 1:
        return legal[0]

    # Prefer Stockfish for its calibrated strength controls; fall back to the
    # currently selected engine if the dedicated process is unavailable.
    engine = engine or gs.engine_stockfish or gs.engine or gs.engine_reckless
    if engine is None:
        return legal[0]

    hunt_priority = {move: _selels_hunt_priority(board, move) for move in legal}
    hunt_moves = _selels_hunt_root_moves(board, legal, hunt_priority)
    # Все жертвы обязательно проверяются движком, даже если не попали в топ.
    offers = {m: move_judge.sacrifice_value(board, m, min_net=1) for m in legal}
    sacrifices = sorted((m for m in legal if offers[m]), key=offers.get, reverse=True)[:8]
    hunt_moves = list(dict.fromkeys(sacrifices + list(hunt_moves)))
    infos = []
    hunt_infos = []
    repertoire_move = None

    try:
        with lock:  #type: ignore[arg-type]
            try:
                supported_options = engine.options
            except Exception:
                supported_options = {}

            _clear_engine_hash(engine, supported_options)
            # UCI_Elo / Skill Level влияют только на bestmove из play(), а Selels
            # выбирает ход по оценкам analyse(), которые от них не зависят.
            # Поэтому движок держим на полной силе, а нужные ~2000 Эло задаём
            # ограничением глубины и моделью ошибок (_choose_weakened_candidate).
            _reset_engine_to_full_strength(engine, supported_options)
            cfg = {}
            selels_profile = _weak_move_profile(SELELS_ELO)
            main_depth = max(1, min(int(SELELS_SEARCH_DEPTH), selels_profile["depth"])) \
                if SELELS_ERROR_MODEL else int(SELELS_SEARCH_DEPTH)
            hunt_depth = max(1, min(int(SELELS_HUNT_SEARCH_DEPTH), main_depth))
            if "Contempt" in supported_options:
                # A modest attacking preference, not enough to override sound play.
                cfg["Contempt"] = 55
            if cfg:
                engine.configure(cfg)

            # General search preserves strategic moves; targeted root search makes
            # sure captures/forks/new attacks are not lost behind the MultiPV cap.
            if _weak_book_allowed(board, SELELS_ELO):
                repertoire_move = _try_personal_repertoire_move(
                    engine, board, gs.current_bot_style, elo=SELELS_ELO
                )
                if repertoire_move is not None:
                    return repertoire_move
                polyglot_move = _try_polyglot_book_move(
                    engine, board, SELELS_ELO
                )
                if polyglot_move is not None:
                    return polyglot_move
            infos = analyse(engine, 
                board,
                chess.engine.Limit(time=SELELS_MOVE_TIME, depth=main_depth),
                multipv=min(SELELS_MULTIPV, len(legal)),
            )
            if hunt_moves:
                try:
                    hunt_infos = analyse(engine, 
                        board,
                        chess.engine.Limit(
                            time=SELELS_HUNT_SEARCH_TIME,
                            depth=hunt_depth,
                        ),
                        multipv=len(hunt_moves),
                        root_moves=hunt_moves,
                    )
                except Exception as hunt_exc:
                    # Older/limited UCI bridges may reject root_moves; the main
                    # search remains valid and the bot can still complete its turn.
                    print(f"[Selels Hunt]> Targeted search unavailable: {hunt_exc}")
                    hunt_infos = []

        if not isinstance(infos, list):
            infos = [infos]
        if not isinstance(hunt_infos, list):
            hunt_infos = [hunt_infos]

        # Ход, которого нет в топ-N основного поиска, по определению не лучше
        # N-го хода основного поиска. Поэтому оценка такого хода из более
        # мелкого hunt-поиска ограничивается этим «полом», иначе приманка с
        # завышенной оценкой раздувает best_cp и искажает все пороги.
        main_scores = []
        for info in infos:
            if isinstance(info, dict) and info.get("pv") and info.get("score") is not None:
                main_cp = info["score"].pov(board.turn).score(mate_score=10000)
                if main_cp is not None:
                    main_scores.append(float(main_cp))
        requested_pv = min(SELELS_MULTIPV, len(legal))
        main_floor = (
            min(main_scores)
            if main_scores and len(main_scores) >= requested_pv and len(legal) > requested_pv
            else None
        )

        candidate_map = {}
        tagged_infos = [(i, False) for i in infos] + [(i, True) for i in hunt_infos]
        for info, from_hunt in tagged_infos:
            if not isinstance(info, dict):
                continue
            pv = info.get("pv") or []
            score = info.get("score")
            if not pv or score is None or pv[0] not in legal:
                continue
            cp = score.pov(board.turn).score(mate_score=10000)
            if cp is None:
                continue
            cp = max(-10000.0, min(10000.0, float(cp)))
            move = pv[0]
            if from_hunt and move not in candidate_map and main_floor is not None:
                cp = min(cp, main_floor)
            after = board.copy()
            after.push(move)

            sacrifice = False
            try:
                sacrifice = bool(move_judge.sacrifice_value(board, move, min_net=1))
            except Exception:
                sacrifice = False

            priority = hunt_priority.get(move, 0.0)
            bonus = 7.0 if after.is_check() else 0.0
            bonus += move_preference_bonus(board, move, "selels")
            # Reward a clean high-value capture, but let the engine decide whether
            # the exchange is actually sound.
            if board.is_capture(move):
                victim = board.piece_at(move.to_square)
                if board.is_en_passant(move):
                    victim_value = 1.0
                else:
                    victim_value = float(PIECE_VALUES.get(victim.piece_type, 0)) if victim else 0.0
                attacker = board.piece_at(move.from_square)
                attacker_value = float(PIECE_VALUES.get(attacker.piece_type, 0)) if attacker else 0.0
                bonus += max(0.0, victim_value - attacker_value) * 3.0

            # Hunting is a preference, not a tactical override: bounded bonus and
            # a separate evaluation window keep Selels from chasing poisoned bait.
            aggression = max(0.0, min(1.0, float(SELELS_AGGRESSION)))
            hunt_bonus = min(
                float(SELELS_HUNT_PRIORITY_MAX_CP), priority * 0.55
            ) * aggression
            bonus += hunt_bonus
            candidate = (move, cp, cp + bonus, sacrifice, priority)
            previous = candidate_map.get(move)
            if previous is None:
                candidate_map[move] = candidate
            else:
                # Merge duplicate roots: the deeper main-search score wins; a
                # verified sacrifice found in either PV is kept.
                selected = previous
                candidate_map[move] = (
                    selected[0], selected[1], selected[2],
                    bool(previous[3] or candidate[3]),
                    max(previous[4], candidate[4]),
                )

        candidates = list(candidate_map.values())
        if not candidates:
            raise RuntimeError("Stockfish returned no legal Selels candidates")
        safe_candidate_moves = {
            move for move, _cp in _filter_opening_sanity_candidates(
                board, [(item[0], item[1]) for item in candidates], SELELS_ELO
            )
        }
        candidates = [item for item in candidates if item[0] in safe_candidate_moves]
        if not candidates:
            raise RuntimeError("Opening sanity guard filtered all Selels candidates")
        weak_state = _weak_state_for(board) if SELELS_ERROR_MODEL else None

        best_cp = max(item[1] for item in candidates)
        aggression = max(0.0, min(1.0, float(SELELS_AGGRESSION)))
        winning = best_cp >= SELELS_SAC_WINNING_CP

        def _sacrifice_allowed(item):
            """Креативная жертва: проверена в PV и не выпускает победу / не губит позицию."""
            if not item[3]:
                return False
            if winning:
                # В выигранной позиции «почти лучший ход» не нужен: годится любая
                # жертва, после которой остаётся уверенный плюс. При форсированном
                # мате отказываться от него можно только ради другого мата.
                if best_cp >= SELELS_SAC_MATE_CP:
                    return item[1] >= SELELS_SAC_MATE_CP
                return item[1] >= SELELS_SAC_KEEP_WINNING_CP
            loss = best_cp - item[1]
            floor = min(SELELS_SAC_MIN_ACTUAL_CP, best_cp - SELELS_SAC_MAX_LOSS_CP)
            return loss <= SELELS_SAC_MAX_LOSS_CP and item[1] >= floor

        allowed_sacrifices = [item for item in candidates if _sacrifice_allowed(item)]
        if allowed_sacrifices and aggression > 0.0:
            chance = min(1.0, aggression + (SELELS_SAC_WIN_BOOST if winning else 0.0))
            if random.random() < chance:
                # Среди допустимых жертв берём самую «здоровую» с охотничьим бонусом.
                # Жертва фигуры или качества важнее пешечной.
                sacrifice_choice = max(
                    allowed_sacrifices,
                    key=lambda item: item[2] + 40 * min(3, offers.get(item[0], 0)))
                print(
                    f"[Selels Hunt]> Choosing verified sacrifice {sacrifice_choice[0]} "
                    f"({best_cp - sacrifice_choice[1]:.0f} cp from best, "
                    f"{'winning' if winning else 'creative'})."
                )
                _update_weak_state(weak_state, 0.0, _weak_move_profile(SELELS_ELO))
                return sacrifice_choice[0]

        # The ordinary hunting shortlist includes both tactical captures and
        # quiet moves that create a verified pressure target, but stays near-best.
        shortlist = [
            item for item in candidates
            if item[1] >= best_cp - SELELS_HUNT_WINDOW_CP
        ]
        shortlist = shortlist or [max(candidates, key=lambda item: item[1])]
        choice = max(shortlist, key=lambda item: item[2])
        if SELELS_ERROR_MODEL:
            # Охотничий бонус уже входит в item[2], поэтому охота сохраняется,
            # а ошибки уровня ~SELELS_ELO добавляются поверх неё.
            by_move = {item[0]: item for item in candidates}
            picked = _choose_weakened_candidate(
                [(item[0], item[2]) for item in candidates],
                SELELS_ELO, board=board, state=weak_state,
            )
            if picked in by_move:
                choice = by_move[picked]
        if choice[4] > 0.0:
            print(
                f"[Selels Hunt]> Targeting enemy material with {choice[0]} "
                f"(pressure {choice[4]:.0f}, {best_cp - choice[1]:.0f} cp from best)."
            )
        return choice[0]

    except Exception as exc:
        print(f"[Selels Core]> Search failed; using a safe legal fallback: {exc}")
        try:
            with lock:  #type: ignore[arg-type]
                result = _play(engine, board, chess.engine.Limit(time=0.8, depth=12))
            if result.move in legal:
                return result.move
        except Exception:
            pass
        return legal[0]


def start_selels_move_thread():
    """Run Selels's multi-PV tactical search without blocking the game UI."""
    return _start_move_worker(bot_selels_move, "Selels Core")


def start_jevil_move_thread():
    """Start Jevil's engine analysis off the UI thread."""
    return _start_move_worker(bot_jevil_move, "Jevil Core")

def make_bot_move():
    if gs.board.is_game_over(): return
    
    if gs.selected_bot == 1:
        prepare_character_persona(1)
        move = bot_gaster_move()
    elif gs.selected_bot == 2:
        prepare_character_persona(2)
        move = bot_gaster_move()
    elif gs.selected_bot == 3:
        # --- ЛОГИКА 3-ГО БОТА ---
        prepare_custom_bot_persona()
        move = bot_gaster_move()
    elif gs.selected_bot == 4:
        move = bot_jevil_move()
    elif gs.selected_bot == 5:
        prepare_character_persona(5)
        move = bot_selels_move()
    else:
        legal = list(gs.board.legal_moves)
        move = random.choice(legal) if legal else None

    if move:
        san_move = gs.board.san(move)
        is_capture = gs.board.is_capture(move)
        color_str = "White" if gs.board.turn == chess.WHITE else "Black"
        
        if gs.selected_bot == 1:
            bot_name = "Gaster"
        elif gs.selected_bot == 2:
            bot_name = "JDH"
        elif gs.selected_bot == 3:
            bot_name = "Custom Bot"
        elif gs.selected_bot == 4:
            bot_name = "Jevil"
        elif gs.selected_bot == 5:
            bot_name = "Selels"
        else:
            bot_name = "Bot"
            
        gs.board.push(move)
        
        gs.move_history.append(f"{bot_name} ({color_str}): {san_move}")
        gs.history_scroll_offset = max(0, len(gs.move_history) - 14)
        
        if gs.board.is_check() and gs.SOUNDS["check"]: gs.SOUNDS["check"].play()
        elif is_capture and gs.SOUNDS["capture"]: gs.SOUNDS["capture"].play()
        elif gs.SOUNDS["move"]: gs.SOUNDS["move"].play()

def start_gaster_think_thread():
    global _think_worker_generation
    think_result.clear()
    _think_worker_generation += 1
    generation = _think_worker_generation
    session_id = gs.game_session_id
    board_fen = gs.board.fen()
    last_m = gs.board.move_stack[-1] if gs.board.move_stack else "e2e4"
    prompt = f"Игрок походил {last_m}. Твоя реакция?"

    def worker():
        try:
            phrase = gaster_brain.generate_anomalous_speech(prompt) if (gaster_brain and random.random() < 0.0666) else None
        except Exception:
            phrase = None
        if (generation == _think_worker_generation
                and session_id == gs.game_session_id
                and board_fen == gs.board.fen()):
            think_result["phrase"] = phrase

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    return thread


def _start_move_worker(move_callable, label):
    """Publish a worker result only if its match and exact board are still current."""
    global _move_worker_generation
    move_result.clear()
    _move_worker_generation += 1
    generation = _move_worker_generation
    session_id = gs.game_session_id
    board_fen = gs.board.fen()

    def worker():
        if (generation != _move_worker_generation
                or session_id != gs.game_session_id
                or board_fen != gs.board.fen()):
            return
        try:
            move = move_callable()
        except Exception as exc:
            move = None
            print(f"[{label}] Move thread failed: {exc}")

        if (generation != _move_worker_generation
                or session_id != gs.game_session_id
                or board_fen != gs.board.fen()):
            return
        move_result["move"] = move
        if move is None:
            print(f"[{label}] Engine returned no move; legal recovery will be used.")

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    return thread


def start_gaster_move_thread():
    bot_id = gs.active_match_bot_id if gs.bot_vs_bot else gs.selected_bot
    move_callable = bot_selels_move if bot_id == 5 else bot_gaster_move
    return _start_move_worker(move_callable, "Bot Core")

def start_player_autoplay_thread():
    gs.player_auto_result.clear()

    def worker():
        # Keep the entire SF Auto turn responsive, including time spent waiting
        # for the shared engine lock (for example while the eval bar is working).
        deadline = time.monotonic() + 1.0
        eng = gs.engine_stockfish or gs.engine_reckless or gs.engine
        board_snapshot = gs.board.copy()
        legal_moves = list(board_snapshot.legal_moves)
        if not eng or not legal_moves:
            gs.player_auto_result["move"] = None
            return

        lock = gs.engine_lock
        acquired = False
        try:
            if lock is not None:
                acquired = lock.acquire(timeout=0.10)
            if not acquired:
                # Do not leave Auto Play waiting behind a long analysis task.
                gs.player_auto_result["move"] = legal_moves[0]
                return

            try:
                supported_options = eng.options
            except Exception:
                supported_options = {}
            _reset_engine_to_full_strength(eng, supported_options)

            remaining = deadline - time.monotonic()
            if remaining <= 0.08:
                gs.player_auto_result["move"] = legal_moves[0]
                return
            # Leave a small margin for UCI communication and move delivery.
            search_time = min(0.85, max(0.05, PLAYER_AUTO_TIME), remaining - 0.05)
            result = _play(eng, board_snapshot, chess.engine.Limit(time=search_time))  # type: ignore
            gs.player_auto_result["move"] = result.move if result.move in legal_moves else legal_moves[0]
        except Exception:
            gs.player_auto_result["move"] = legal_moves[0]
        finally:
            if acquired:
                lock.release()

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    return t
