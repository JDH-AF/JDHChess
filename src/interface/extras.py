"""Мелочи игрового экрана: координаты, материал, премув, подсказка."""
import atexit
import threading

import chess
import chess.engine
import pygame

from src.core import game_state as gs
from src.core import settings
from src.core.settings import BOARD_X, BOARD_Y, BOARD_WIDTH, SQ_SIZE
from src.chess.geometry import get_board_coords, get_board_theme_colors
from src.audio.assets import font_eval_num

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
START = {chess.PAWN: 8, chess.KNIGHT: 2, chess.BISHOP: 2, chess.ROOK: 2, chess.QUEEN: 1}
HINT_TIME = 1.0


def _square_rect(square):
    column, row = get_board_coords(square)
    return pygame.Rect(BOARD_X + column * SQ_SIZE, BOARD_Y + row * SQ_SIZE, SQ_SIZE, SQ_SIZE)


# --- Координаты ---------------------------------------------------------
def draw_coordinates():
    light, dark = get_board_theme_colors()
    for square in chess.SQUARES:
        column, row = get_board_coords(square)
        rect = _square_rect(square)
        # Цвет текста - цвет соседней клетки, чтобы читалось на любой теме.
        is_light = (chess.square_rank(square) + chess.square_file(square)) % 2 != 0
        color = dark if is_light else light
        if column == 0:
            text = font_eval_num.render(str(chess.square_rank(square) + 1), True, color)
            gs.screen.blit(text, (rect.x + 2, rect.y + 1))
        if row == 7:
            text = font_eval_num.render("abcdefgh"[chess.square_file(square)], True, color)
            gs.screen.blit(text, (rect.right - text.get_width() - 2,
                                  rect.bottom - text.get_height()))


# --- Материал -----------------------------------------------------------
def material_summary(board, color):
    """(взятые стороной color фигуры соперника, её перевес в пешках)."""
    taken = []
    for piece_type, count in START.items():
        lost = count - len(board.pieces(piece_type, not color))
        taken += [piece_type] * max(0, lost)
    balance = sum(value * (len(board.pieces(t, color)) - len(board.pieces(t, not color)))
                  for t, value in VALUES.items())
    return taken, balance


def draw_material():
    """Как на chess.com: сверху взятое соперником, снизу - вами."""
    if not gs.evaluate_moves:
        return
    rows = ((not gs.player_color, BOARD_Y - 27), (gs.player_color, BOARD_Y + BOARD_WIDTH + 7))
    for color, y in rows:
        taken, balance = material_summary(gs.board, color)
        x, previous = BOARD_X, None
        if taken:
            kinds = len(set(taken))
            width = 20 + 9 * (len(taken) - kinds) + 17 * (kinds - 1)
            pygame.draw.rect(gs.screen, (120, 120, 132),
                             (BOARD_X - 3, y - 1, width + 6, 22), border_radius=5)
        for piece_type in taken:
            symbol = chess.Piece(piece_type, not color).symbol()
            icon = pygame.transform.smoothscale(gs.PIECE_IMAGES[symbol], (20, 20))
            if previous is not None:
                x += 9 if piece_type == previous else 17     # одинаковые внахлёст
            gs.screen.blit(icon, (x, y))
            previous = piece_type
        if balance > 0:
            text = font_eval_num.render(f"+{balance}", True, (205, 205, 215))
            gs.screen.blit(text, (x + (24 if taken else 0), y + 4))


# --- Премув -------------------------------------------------------------
def clear_premove():
    gs.premove = gs.premove_from = None


def premove_click(square):
    """Клик по доске, пока ходит соперник."""
    piece = gs.board.piece_at(square)
    own = piece is not None and piece.color == gs.player_color
    source = gs.premove_from
    gs.premove = None
    if source is None:
        gs.premove_from = square if own else None
    elif square == source:
        gs.premove_from = None
    elif own and square not in gs.board.attacks(source):
        gs.premove_from = square                     # выбрали другую фигуру
    else:                                            # в т.ч. премув на свою (взятие в ответ)
        gs.premove, gs.premove_from = (source, square), None


def take_premove():
    """Ход из премува, если он стал законным; премув расходуется в любом случае."""
    if gs.premove is None:
        if gs.premove_from is not None:              # начали выбирать - продолжим обычным ходом
            gs.selected_square, gs.premove_from = gs.premove_from, None
        return None
    source, target = gs.premove
    clear_premove()
    move = chess.Move(source, target)
    piece = gs.board.piece_at(source)
    if piece and piece.piece_type == chess.PAWN and chess.square_rank(target) in (0, 7):
        move.promotion = chess.QUEEN
    return move if move in gs.board.legal_moves else None


def draw_premove():
    squares = list(gs.premove or ())
    if gs.premove_from is not None:
        squares.append(gs.premove_from)
    for square in squares:
        shade = pygame.Surface((SQ_SIZE, SQ_SIZE), pygame.SRCALPHA)
        shade.fill((220, 60, 60, 110))
        gs.screen.blit(shade, _square_rect(square))


# --- Подсказка ----------------------------------------------------------
_engine = None
_lock = threading.Lock()


def request_hint():
    """Посчитать лучший ход отдельным движком, не мешая ботам."""
    fen = gs.board.fen()
    if gs.hint_fen == fen:
        return
    gs.hint_fen, gs.hint_move = fen, None
    gs.game_sf_auto_used = True              # партия с подсказками не идёт в рейтинг
    board = gs.board.copy()

    def worker():
        global _engine
        try:
            with _lock:
                if _engine is None:
                    _engine = chess.engine.SimpleEngine.popen_uci(settings.STOCKFISH_PATH)
                result = _engine.play(board, chess.engine.Limit(time=HINT_TIME))
            if gs.hint_fen == fen:
                gs.hint_move = result.move
        except Exception as exc:
            print(f"[Hint]> {exc}")
            gs.hint_fen = None

    threading.Thread(target=worker, daemon=True).start()


def shutdown():
    global _engine
    engine, _engine = _engine, None
    if engine is not None:
        try:
            engine.quit()
        except Exception:
            pass


atexit.register(shutdown)


def draw_hint():
    if gs.hint_move is None or gs.hint_fen != gs.board.fen():
        return
    start = pygame.Vector2(_square_rect(gs.hint_move.from_square).center)
    end = pygame.Vector2(_square_rect(gs.hint_move.to_square).center)
    direction = (end - start).normalize()
    side = pygame.Vector2(-direction.y, direction.x)
    neck = end - direction * 18
    layer = pygame.Surface(gs.screen.get_size(), pygame.SRCALPHA)
    color = (90, 220, 120, 200)
    pygame.draw.line(layer, color, start, neck, 9)
    pygame.draw.polygon(layer, color, (end, neck + side * 13, neck - side * 13))
    gs.screen.blit(layer, (0, 0))
