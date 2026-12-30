"""Оценка качества хода: факты о доске + оценки одного общего поиска.

Все cp/wp - с точки зрения ходившего. wp: ожидаемый результат 0..100.
"""
import chess

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5,
          chess.QUEEN: 9, chess.KING: 0}

# Потеря wp (пункты) -> категория
BANDS = ((2.0, "Excellent"), (5.0, "Good"), (10.0, "Inaccuracy"), (20.0, "Mistake"))
ORDER = ["Excellent", "Good", "Inaccuracy", "Mistake", "Blunder"]


def _value(board, square):
    piece = board.piece_at(square)
    return VALUES[piece.piece_type] if piece else 0


def _captured(board, move):
    if board.is_en_passant(move):
        return 1
    gain = _value(board, move.to_square) if board.is_capture(move) else 0
    if move.promotion:
        gain += VALUES[move.promotion] - 1
    return gain


def see(board, square):
    """Сколько материала выигрывает сторона с ходом разменом на поле square."""
    takers = [m for m in board.legal_moves if m.to_square == square and board.is_capture(m)]
    if not takers:
        return 0
    move = min(takers, key=lambda m: VALUES[board.piece_at(m.from_square).piece_type] or 100)
    gain = _captured(board, move)
    board.push(move)
    gain -= see(board, square)
    board.pop()
    return max(0, gain)


def _best_gain(board, skip=None):
    """Лучший размен для стороны с ходом: (выигрыш, поле)."""
    squares = {m.to_square for m in board.legal_moves if board.is_capture(m)} - {skip}
    return max(((see(board, s), s) for s in squares), default=(0, None))


def offered(board, move):
    """(чистый отданный материал, стоимость отдаваемой фигуры) после хода."""
    mine = board.turn
    won = _captured(board, move)
    after = board.copy(stack=False)
    after.push(move)
    best = (0, 0)
    for square in {m.to_square for m in after.legal_moves if after.is_capture(m)}:
        piece = after.piece_at(square)
        if piece is None or piece.color != mine:
            continue
        net = see(after, square) - won
        if net <= best[0]:
            continue
        # Если после взятия мы сразу отыгрываем столько же в другом месте,
        # это размен, а не жертва.
        taker = min((m for m in after.legal_moves if m.to_square == square),
                    key=lambda m: VALUES[after.piece_at(m.from_square).piece_type] or 100)
        after.push(taker)
        back = _best_gain(after, skip=square)[0]
        after.pop()
        if back < net:
            best = (net, VALUES[piece.piece_type])
    return best


def sacrifice_value(board, move, min_net=2):
    """Размер добровольной жертвы (0, если жертвы нет).

    min_net=2: качество или фигура за пешку; min_net=1 считает и пешечный гамбит.
    """
    net, piece = offered(board, move)
    if net < min_net or (min_net >= 2 and piece < 3):
        return 0
    # Добровольность: был хотя бы один ход, не отдающий материал.
    if all(offered(board, other)[0] >= min_net for other in board.legal_moves if other != move):
        return 0
    return net


def _is_obvious(board, move):
    """Ход, который найдёт любой: размен назад, взятие незащищённого, почти единственный."""
    if board.legal_moves.count() <= 1 or (board.is_check() and board.legal_moves.count() <= 2):
        return True
    if board.move_stack and board.is_capture(move):
        last = board.pop()
        recapture = board.is_capture(last) and last.to_square == move.to_square
        board.push(last)
        if recapture:
            return True
    if board.is_capture(move):
        after = board.copy(stack=False)
        after.push(move)
        if see(after, move.to_square) == 0 and _captured(board, move) >= 3:
            return True
    return False


def judge(board, move, *, best_move, best_wp, actual_wp, second_wp=None,
          mate_before=None, mate_after=None, is_book=False):
    """Вернуть название категории."""
    board = board.copy()
    after = board.copy()
    after.push(move)
    if after.is_checkmate():
        return "Best"

    loss = max(0.0, best_wp - actual_wp)
    is_best = move == best_move or loss <= 0.5
    mate_in_one = any(after.gives_check(m) and _mates(after, m) for m in after.legal_moves)
    allows_mate = mate_after is not None and mate_after < 0 and not (
        mate_before is not None and mate_before < 0)
    if allows_mate or (mate_in_one and best_wp > 3):
        return "Blunder"
    missed_mate = (mate_before is not None and mate_before > 0
                   and not (mate_after is not None and mate_after > 0))

    if is_book and loss <= 10 and not missed_mate:
        return "Book"

    net = offered(board, move)[0]
    if (loss <= 2.0 and not missed_mate and board.legal_moves.count() > 1
            and actual_wp >= 45 and (second_wp is None or second_wp < 90)
            and sacrifice_value(board, move)):
        return "Brilliant"

    if (is_best and loss <= 1.0 and second_wp is not None and best_wp - second_wp >= 9.0
            and 20 <= actual_wp <= 97 and not _is_obvious(board, move)):
        return "Great"

    if is_best and not missed_mate:
        return "Best"

    category = next((name for limit, name in BANDS if loss <= limit), "Blunder")
    level = ORDER.index(category)

    # Зевок материала: движок подтверждает потерю, а ход отдаёт фигуру.
    hung = net >= 2 and (best_move is None or net - offered(board, best_move)[0] >= 2)
    if hung and loss > 5:
        level = max(level, 4 if net >= 5 or loss > 10 else 3)
    if missed_mate:
        level = max(level, 1 if actual_wp >= 90 else 2)
    # Позиция остаётся решённой: мелочи не раздуваем.
    if (best_wp >= 97 and actual_wp >= 93) or (best_wp <= 4):
        level = min(level, 2)

    # Miss: был шанс получить большой перевес, он упущен, но сами ничего не отдали.
    forcing = best_move is not None and (
        board.is_capture(best_move) or board.gives_check(best_move))
    if (level >= 3 or missed_mate) and not hung and best_wp >= 70 and 35 <= actual_wp and forcing:
        return "Miss"
    return ORDER[level]


def _mates(board, move):
    board.push(move)
    result = board.is_checkmate()
    board.pop()
    return result
