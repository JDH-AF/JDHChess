"""Game Review: история, анимации и итоговая статистика."""
import math
import random
import pygame
import chess
from src.core import game_state as gs
from src.core.settings import *
from src.chess.geometry import get_board_coords, get_board_theme_colors
from src.audio.assets import (
    font_emoji, font_emoji_small, font_chess_hist,
    FONT_REVIEW_TITLE, FONT_REVIEW_HEADER, FONT_REVIEW_LABEL, FONT_REVIEW_VALUE,
    FONT_REVIEW_BTN, FONT_REVIEW_MOVE, FONT_REVIEW_SMALL, FONT_REVIEW_NAV,
    FONT_REVIEW_RESULT, FONT_REVIEW_MOVE_BIG, FONT_REVIEW_SMALL_BIG, FONT_REVIEW_NAV_BIG,
)
from src.interface.render_menu import draw_atmospheric_background
from src.chess.move_evaluator import ChessMoveEvaluator
from src.chess.review_policy import should_draw_best_move_arrow
from src.interface.eval_bar import draw_evaluation_bar
# Единая формула рейтинга живёт в ChessMoveEvaluator (раньше брали из calculate,
# и правки оценки не доходили до итогового экрана).
estimate_game_rating = ChessMoveEvaluator.estimate_game_rating

# Reuse the tall off-screen canvas between frames. Allocating a 1200 x 1780
# surface on every frame creates avoidable memory churn while scrolling review.
_review_content_surface = None


def _get_review_content_surface():
    global _review_content_surface
    size = (WIN_W, REVIEW_CONTENT_H)
    if _review_content_surface is None or _review_content_surface.get_size() != size:
        _review_content_surface = pygame.Surface(size)
    return _review_content_surface


def _get_decision_board(rec, rec_idx):
    """Return the position before the selected move, where its best move is legal."""
    if rec is None:
        return chess.Board()
    fen_before = rec.get("fen_before")
    if fen_before:
        return chess.Board(fen_before)
    # Compatibility with reviews created by older versions of the app.
    if rec_idx > 0 and rec_idx - 1 < len(gs.full_move_records):
        return chess.Board(gs.full_move_records[rec_idx - 1]["fen"])
    return chess.Board()


def _draw_review_arrow(target_surf, board_x, board_y, sq_size, move, color, width=None):
    """Draw a chess-move arrow beneath the pieces on the review board."""
    if move is None:
        return
    start_col, start_row = get_board_coords(move.from_square)
    end_col, end_row = get_board_coords(move.to_square)
    start = (
        board_x + start_col * sq_size + sq_size // 2,
        board_y + start_row * sq_size + sq_size // 2,
    )
    end = (
        board_x + end_col * sq_size + sq_size // 2,
        board_y + end_row * sq_size + sq_size // 2,
    )
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if length < 1:
        return

    ux, uy = dx / length, dy / length
    head_len = max(7, int(sq_size * 0.27))
    head_half_width = max(4, int(sq_size * 0.17))
    tip = end
    base = (end[0] - ux * head_len, end[1] - uy * head_len)
    perp = (-uy, ux)
    left = (int(base[0] + perp[0] * head_half_width), int(base[1] + perp[1] * head_half_width))
    right = (int(base[0] - perp[0] * head_half_width), int(base[1] - perp[1] * head_half_width))
    shaft_end = (int(base[0] - ux * 2), int(base[1] - uy * 2))
    shaft_width = width if width is not None else max(2, sq_size // 9)

    pygame.draw.line(target_surf, color, start, shaft_end, shaft_width)
    pygame.draw.polygon(target_surf, color, [tip, left, right])


def make_empty_move_stats():
    return {
        color: {
            "counts": {name: 0 for name, _, _ in REVIEW_ROWS},
            "acc_sum": 0.0,
            "acc_count": 0,
            "cpl_sum": 0.0,
            "w_sum": 0.0,
            "sample_count": 0,
            "classified_count": 0,
            "excluded_forced": 0,
            "unscored_count": 0,
            "game_accuracy": None,
        }
        for color in (chess.WHITE, chess.BLACK)
    }
def get_review_mouse_pos():
    mx, my = pygame.mouse.get_pos()
    return (mx, my + gs.review_scroll_offset)

# Compatibility alias for the accidental old typo.
getget_review_mouse_pos = get_review_mouse_pos
def _board_at_review_ply(ply_index):
    """Return the board AFTER ``ply_index`` moves (0 means the initial setup)."""
    if ply_index <= 0 or not gs.full_move_records:
        return chess.Board()
    idx = min(ply_index, len(gs.full_move_records)) - 1
    return chess.Board(gs.full_move_records[idx]["fen"])


def set_review_ply(new_idx):
    """Select a ply; animate the move to the resulting (post-move) position."""
    new_idx = max(0, min(new_idx, len(gs.full_move_records)))
    if new_idx == gs.review_ply_index:
        return

    old_idx = gs.review_ply_index
    step = new_idx - old_idx
    source_board = _board_at_review_ply(old_idx)
    target_board = _board_at_review_ply(new_idx)

    gs.review_ply_index = new_idx
    gs.review_effect_ply = new_idx
    gs.review_effect_start = pygame.time.get_ticks()
    gs.review_animating = False
    gs.review_arrows_wait = False
    gs.review_anim_piece = None
    gs.review_anim_start_sq = None
    gs.review_anim_end_sq = None
    gs.review_anim_skip_sq = None
    gs.review_anim_progress = 0.0

    # A board index is the number of moves already played. Moving from 0 -> 1
    # must animate White's first move too (e.g. a2 -> a3), not just change the
    # move label. The animated record is the move between the two board states.
    if gs.full_move_records and abs(step) == 1:
        rec_idx = min(old_idx, new_idx)
        if 0 <= rec_idx < len(gs.full_move_records):
            move = gs.full_move_records[rec_idx].get("move")
            if move:
                if step > 0:
                    start_sq, end_sq = move.from_square, move.to_square
                else:
                    start_sq, end_sq = move.to_square, move.from_square

                # Animate the actual piece from the source board. The target
                # board is already the final position, so hide the piece at the
                # landing square until the sprite arrives. Comparison arrows are
                # drawn only after update_review_animation exposes the landing.
                piece = source_board.piece_at(start_sq)
                if piece is not None:
                    gs.review_anim_piece = piece
                    gs.review_anim_start_sq = start_sq
                    gs.review_anim_end_sq = end_sq
                    gs.review_anim_skip_sq = end_sq
                    gs.review_anim_progress = 0.0
                    gs.review_animating = True

                # Both arrows describe the decision made in the position before
                # this move, even though the visible board is the position after it.
                decision_board = source_board if step > 0 else target_board
                board_after_move = target_board if step > 0 else source_board
                is_capture = decision_board.is_capture(move)
                is_check = board_after_move.is_check()
                if is_check and gs.SOUNDS.get("check"):
                    gs.SOUNDS["check"].play()
                elif is_capture and gs.SOUNDS.get("capture"):
                    gs.SOUNDS["capture"].play()
                elif gs.SOUNDS.get("move"):
                    gs.SOUNDS["move"].play()

def update_review_animation(dt):
    """Advance the slide animation; reveal move arrows one frame after landing."""
    if gs.review_animating:
        gs.review_anim_progress += dt * REVIEW_ANIM_SPEED
        if gs.review_anim_progress >= 1.0:
            gs.review_anim_progress = 1.0
            gs.review_animating = False
            gs.review_arrows_wait = True
    elif gs.review_arrows_wait:
        # The previous frame already drew the landed piece with no arrows.
        gs.review_arrows_wait = False

def draw_brilliant_pulse(target_surf, cx, cy, sq_size, color):
    """Пульсирующее свечение клетки под фигурой, принесённой в жертву на
    гениальном ходе (Brilliant): дышащая заливка + расходящиеся волной кольца."""
    t = pygame.time.get_ticks()

    breathe = (math.sin(t * 0.006) + 1) / 2   # 0..1 мягкое "дыхание" клетки
    fill_alpha = int(80 + breathe * 90)
    fill_size = sq_size + int(breathe * 8)
    fill_surf = pygame.Surface((fill_size, fill_size), pygame.SRCALPHA)
    fill_surf.fill((*color, fill_alpha))
    target_surf.blit(fill_surf, (cx - fill_size // 2, cy - fill_size // 2), special_flags=pygame.BLEND_RGBA_ADD)

def get_review_screen_effects():
    """Возвращает (dx, dy, flash_alpha) для текущего экрана Game Review:
    дрожание всего экрана + короткая красная вспышка при просмотре хода-зевка (Blunder)."""
    if gs.review_effect_ply != gs.review_ply_index:
        return 0, 0, 0
    _, _, rec, _ = get_review_board_state()
    if not rec or rec["cat"] != "Blunder":
        return 0, 0, 0

    elapsed = pygame.time.get_ticks() - gs.review_effect_start
    dx = dy = 0
    if elapsed < REVIEW_SHAKE_DURATION:
        decay = 1.0 - (elapsed / REVIEW_SHAKE_DURATION)
        seed = elapsed * 0.05
        dx = int(math.sin(seed * 7.3) * REVIEW_SHAKE_MAGNITUDE * decay)
        dy = int(math.cos(seed * 5.1) * REVIEW_SHAKE_MAGNITUDE * decay)

    flash_alpha = 0
    if elapsed < REVIEW_FLASH_DURATION:
        flash_alpha = int(110 * (1.0 - elapsed / REVIEW_FLASH_DURATION))

    return dx, dy, flash_alpha

def get_review_board_state():
    if gs.review_ply_index <= 0 or not gs.full_move_records:
        return chess.Board(), None, None, -1
    idx = min(gs.review_ply_index, len(gs.full_move_records)) - 1
    rec = gs.full_move_records[idx]
    return chess.Board(rec["fen"]), rec["move"], rec, idx

def _review_eval_bar_state():
    """Return (White POV pawns, White WDL %, actual mate sign) for this board.

    The WDL value is taken from the same ``wp_white`` sample used by the graph,
    so the side bar cannot drift or flip simply because it re-converts CP using
    a different formula or chooses a differently-oriented record.
    """
    records = gs.full_move_records
    ply = max(0, min(gs.review_ply_index, len(records)))

    def usable(record):
        if not record or record.get("neutral") or record.get("evaluation_pending"):
            return False
        quality = record.get("analysis_quality", "deep")
        return quality in ("deep", "preliminary")

    def read_result(record, cp_key, wp_key, mate_key, sign_key):
        if not usable(record):
            return None
        try:
            cp = float(record[cp_key])
            wp_white = float(record[wp_key])
        except (KeyError, TypeError, ValueError):
            return None
        color = record.get("color")
        cp_white = cp if color == chess.WHITE else -cp
        if cp_key == "actual_cp":
            cp_white = float(record.get("cp_white", cp_white))
        # The mate flag is taken only from Stockfish's real UCI score. Its
        # CP-equivalent sign has already been converted to White's POV above,
        # including the MateGiven / Mate(0) edge case.
        mate_sign = (1 if cp_white >= 0.0 else -1) if record.get(mate_key) else None
        return cp_white / 100.0, max(0.0, min(100.0, wp_white)), mate_sign

    # At review ply N, the graph's Nth point is the evaluation of the position
    # after move N. Use precisely that sample for the board-side evaluation.
    if ply > 0:
        value = read_result(
            records[ply - 1], "actual_cp", "wp_white", "is_m_after", "m_after"
        )
        if value is not None:
            return value

    # Fall back to the next move's root score if the last-move sample is pending.
    if ply < len(records):
        current = records[ply]
        try:
            cp = float(current["best_cp"])
            wp = float(current["best_wp"])
        except (KeyError, TypeError, ValueError):
            return None, None, None
        cp_white = cp if current.get("color") == chess.WHITE else -cp
        mate_sign = (1 if cp_white >= 0.0 else -1) if current.get("is_m_before") else None
        wp_white = wp if current.get("color") == chess.WHITE else 100.0 - wp
        if usable(current):
            return cp_white / 100.0, max(0.0, min(100.0, wp_white)), mate_sign

    return (0.0, 50.0, None) if ply == 0 else (None, None, None)

def draw_review_board(panel_rect, opp_name):
    """Рисует небольшую доску с текущей позицией, стрелки Prev/Next и подпись хода."""

    display_board, last_move, rec, rec_idx = get_review_board_state()
    decision_board = _get_decision_board(rec, rec_idx)

    label_text = "Position After Move" if rec is not None else "Starting Position"
    label_surf = FONT_REVIEW_LABEL.render(label_text, True, (160, 160, 170))
    gs.screen.blit(label_surf, (panel_rect.centerx - label_surf.get_width() // 2, panel_rect.y + 2))#type: ignore

    content_w = 56 + 8 + REVIEW_SQ_SIZE * 8 + 8 + 36
    start_x = panel_rect.centerx - content_w // 2
    board_y = panel_rect.y + 24
    board_x = start_x + 56 + 8
    board_size = REVIEW_SQ_SIZE * 8

    # --- доска ---
    light, dark = get_board_theme_colors()
    for sq in chess.SQUARES:
        c, r = get_board_coords(sq)
        is_light = (chess.square_rank(sq) + chess.square_file(sq)) % 2 != 0
        color = light if is_light else dark
        pygame.draw.rect(gs.screen, color, pygame.Rect(board_x + c * REVIEW_SQ_SIZE, board_y + r * REVIEW_SQ_SIZE, REVIEW_SQ_SIZE, REVIEW_SQ_SIZE))#type: ignore

    if last_move:
        if rec is not None:
            hl_color = rec["col"]
            hl_alpha = 140 if rec["cat"] in ("Brilliant", "Great") else 75
        else:
            hl_color = (255, 255, 150)
            hl_alpha = 60
        for sq in [last_move.from_square, last_move.to_square]:
            c, r = get_board_coords(sq)
            surf = pygame.Surface((REVIEW_SQ_SIZE, REVIEW_SQ_SIZE), pygame.SRCALPHA)
            surf.fill((*hl_color, hl_alpha))
            gs.screen.blit(surf, (board_x + c * REVIEW_SQ_SIZE, board_y + r * REVIEW_SQ_SIZE))#type: ignore

        if rec is not None and rec["cat"] == "Brilliant":
            c, r = get_board_coords(last_move.to_square)
            pulse_cx = board_x + c * REVIEW_SQ_SIZE + REVIEW_SQ_SIZE // 2
            pulse_cy = board_y + r * REVIEW_SQ_SIZE + REVIEW_SQ_SIZE // 2
            draw_brilliant_pulse(gs.screen, pulse_cx, pulse_cy, REVIEW_SQ_SIZE, hl_color)

    is_check = display_board.is_check()
    king_sq = display_board.king(display_board.turn) if is_check else None

    for sq in chess.SQUARES:
        if gs.review_animating and sq == gs.review_anim_skip_sq:
            continue
        piece = display_board.piece_at(sq)
        if piece:
            c, r = get_board_coords(sq)
            x = board_x + c * REVIEW_SQ_SIZE
            y = board_y + r * REVIEW_SQ_SIZE

            if is_check and sq == king_sq:
                glitch_surf = pygame.Surface((REVIEW_SQ_SIZE, REVIEW_SQ_SIZE), pygame.SRCALPHA)
                glitch_surf.fill((255, 0, 0, random.randint(40, 120)))#type: ignore
                gs.screen.blit(glitch_surf, (x, y))#type: ignore
                x += random.randint(-3, 3)
                y += random.randint(-3, 3)

            gs.screen.blit(gs.REVIEW_PIECE_IMAGES[piece.symbol()], (x, y))#type: ignore

    if gs.review_animating and gs.review_anim_piece and gs.review_anim_start_sq is not None and gs.review_anim_end_sq is not None:
        t = (1 - math.cos(gs.review_anim_progress * math.pi)) / 2
        sc, sr = get_board_coords(gs.review_anim_start_sq)
        ec, er = get_board_coords(gs.review_anim_end_sq)
        anim_start_x = board_x + sc * REVIEW_SQ_SIZE
        anim_start_y = board_y + sr * REVIEW_SQ_SIZE
        anim_end_x = board_x + ec * REVIEW_SQ_SIZE
        anim_end_y = board_y + er * REVIEW_SQ_SIZE
        cur_x = round(anim_start_x + (anim_end_x - anim_start_x) * t)
        cur_y = round(anim_start_y + (anim_end_y - anim_start_y) * t)
        gs.screen.blit(gs.REVIEW_PIECE_IMAGES[gs.review_anim_piece.symbol()], (cur_x, cur_y))#type: ignore

    # Never draw arrows over a moving sprite. Keep a clean landing frame first.
    if rec is not None and not gs.review_animating and not gs.review_arrows_wait:
        best_move = rec.get("best_move")
        if last_move and last_move != best_move:
            _draw_review_arrow(gs.screen, board_x, board_y, REVIEW_SQ_SIZE, last_move, (236, 150, 72))
        if should_draw_best_move_arrow(rec, last_move, decision_board):
            _draw_review_arrow(gs.screen, board_x, board_y, REVIEW_SQ_SIZE, best_move, (95, 220, 125))

    board_rect = pygame.Rect(board_x, board_y, board_size, board_size)
    pygame.draw.rect(gs.screen, (60, 60, 70), board_rect, width=1)#type: ignore

    # --- кружок-бейдж категории хода на клетке назначения (как на chess.com) ---
    if rec is not None:
        c, r = get_board_coords(last_move.to_square) #type: ignore
        badge_r = 9
        badge_cx = board_x + c * REVIEW_SQ_SIZE + REVIEW_SQ_SIZE
        badge_cy = board_y + r * REVIEW_SQ_SIZE
        pygame.draw.circle(gs.screen, (24, 24, 28), (badge_cx, badge_cy), badge_r + 2)#type: ignore
        pygame.draw.circle(gs.screen, rec["col"], (badge_cx, badge_cy), badge_r)#type: ignore
        badge_emoji = font_emoji_small.render(rec["emoji"], True, (255, 255, 255))
        gs.screen.blit(badge_emoji, (badge_cx - badge_emoji.get_width() // 2, badge_cy - badge_emoji.get_height() // 2))#type: ignore

    # --- кнопки навигации ---
    arrow_y = board_y + board_size // 2 - 18
    prev_rect = pygame.Rect(start_x, arrow_y, 36, 36)
    next_rect = pygame.Rect(board_x + board_size + 8, arrow_y, 36, 36)
    gs.review_prev_rect = prev_rect
    gs.review_next_rect = next_rect

    mouse_pos = pygame.mouse.get_pos()
    can_prev = gs.review_ply_index > 0
    can_next = gs.review_ply_index < len(gs.full_move_records)

    for rect, enabled, glyph in [(prev_rect, can_prev, "◀"), (next_rect, can_next, "▶")]:
        is_hover = enabled and rect.collidepoint(mouse_pos)
        bg = COLOR_BTN_HOVER if is_hover else COLOR_BTN
        if not enabled:
            bg = (35, 35, 40)
        pygame.draw.rect(gs.screen, bg, rect, border_radius=8)#type: ignore
        txt_col = (230, 230, 235) if enabled else (80, 80, 88)
        g_surf = FONT_REVIEW_NAV.render(glyph, True, txt_col)
        gs.screen.blit(g_surf, (rect.centerx - g_surf.get_width() // 2, rect.centery - g_surf.get_height() // 2))#type: ignore

    # --- подпись текущего хода ---
    info_y = board_y + board_size + 8
    if rec is None:
        move_line = FONT_REVIEW_MOVE.render("Starting position", True, (200, 200, 205))
        gs.screen.blit(move_line, (panel_rect.centerx - move_line.get_width() // 2, info_y))#type: ignore
    else:
        move_no = rec_idx // 2 + 1
        prefix = f"{move_no}." if rec["color"] == chess.WHITE else f"{move_no}..."
        text_surf = FONT_REVIEW_MOVE.render(f"{prefix} {rec['san']}", True, rec["col"])
        emoji_surf = font_emoji.render(rec["emoji"], True, rec["col"])
        gap = 6
        total_w = emoji_surf.get_width() + gap + text_surf.get_width()
        line_x = panel_rect.centerx - total_w // 2
        emoji_y = info_y + (text_surf.get_height() - emoji_surf.get_height()) // 2
        gs.screen.blit(emoji_surf, (line_x, emoji_y))#type: ignore
        gs.screen.blit(text_surf, (line_x + emoji_surf.get_width() + gap, info_y))#type: ignore

        who = "You" if rec["color"] == gs.player_color else opp_name
        cat_text = CAT_LABELS.get(rec["cat"], rec["cat"])
        sub_line = FONT_REVIEW_SMALL.render(f"{who} — {cat_text}", True, (170, 170, 180))
        gs.screen.blit(sub_line, (panel_rect.centerx - sub_line.get_width() // 2, info_y + 20))#type: ignore

def draw_domination_chart(panel_rect, white_name, black_name):
    """Draw a readable White-POV expected-score curve over the game."""
    label_surf = FONT_REVIEW_LABEL.render(
        "Position Evaluation · White winning chances", True, (160, 160, 170)
    )
    gs.screen.blit(
        label_surf,
        (panel_rect.centerx - label_surf.get_width() // 2, panel_rect.y + 2),
    )  # type: ignore

    # Reserve space for axis labels and a compact two-player average legend.
    chart_top = panel_rect.y + 30
    chart_bottom = panel_rect.bottom - 34
    frame_rect = pygame.Rect(
        panel_rect.x + 12,
        chart_top,
        panel_rect.width - 24,
        max(30, chart_bottom - chart_top),
    )
    plot_rect = pygame.Rect(
        frame_rect.x + 34,
        frame_rect.y + 10,
        frame_rect.width - 44,
        frame_rect.height - 28,
    )

    pygame.draw.rect(gs.screen, (18, 18, 22), frame_rect, border_radius=6)  # type: ignore
    pygame.draw.rect(gs.screen, (60, 60, 70), frame_rect, width=1, border_radius=6)  # type: ignore

    records = gs.full_move_records
    n = len(records)
    if n == 0:
        msg = FONT_REVIEW_SMALL.render("No data yet", True, (150, 150, 160))
        gs.screen.blit(
            msg,
            (plot_rect.centerx - msg.get_width() // 2,
             plot_rect.centery - msg.get_height() // 2),
        )  # type: ignore
        return

    # Y-axis is always White's expected score: 100% = White is winning,
    # 50% = equal, 0% = Black is winning. Missing evaluations stay as gaps.
    for pct in (0, 25, 50, 75, 100):
        y = plot_rect.bottom - round(plot_rect.height * pct / 100.0)
        grid_color = (105, 105, 116) if pct == 50 else (48, 48, 57)
        pygame.draw.line(
            gs.screen, grid_color, (plot_rect.left, y), (plot_rect.right, y),
            1 if pct == 50 else 1,
        )  # type: ignore
        tick = FONT_REVIEW_SMALL.render(str(pct), True, (125, 125, 138))
        gs.screen.blit(tick, (frame_rect.x + 5, y - tick.get_height() // 2))  # type: ignore

    # Start at an equal position, then plot the evaluation after each ply.
    # This prevents the old chart from rendering a stack of adjacent 100%-wide
    # black/white columns, which looked like arbitrary vertical stripes.
    points = [(0, 50.0)]
    valid_values = []
    for i, rec in enumerate(records):
        is_valid = (
            not rec.get("evaluation_pending")
            and not rec.get("neutral")
            and rec.get("analysis_quality") in ("preliminary", "deep")
            and rec.get("wp_white") is not None
        )
        if not is_valid:
            points.append((i + 1, None))
            continue
        try:
            wp_white = max(0.0, min(100.0, float(rec["wp_white"])))
        except (TypeError, ValueError):
            points.append((i + 1, None))
            continue
        valid_values.append(wp_white)
        points.append((i + 1, wp_white))

    def point_xy(index, value):
        x_ratio = index / max(1, n)
        x = plot_rect.left + round(plot_rect.width * x_ratio)
        y = plot_rect.bottom - round(plot_rect.height * value / 100.0)
        return x, y

    prev_point = point_xy(*points[0])
    prev_valid = True
    for index, value in points[1:]:
        if value is None:
            prev_valid = False
            continue
        current_point = point_xy(index, value)
        if prev_valid:
            segment_color = (225, 225, 232) if value >= 50.0 else (232, 157, 96)
            pygame.draw.aaline(gs.screen, segment_color, prev_point, current_point)  # type: ignore
            # A second pass gives the line enough visual weight at this size.
            pygame.draw.line(gs.screen, segment_color, prev_point, current_point, 2)  # type: ignore
        prev_point = current_point
        prev_valid = True

    # Mark a sparse subset of evaluated positions without cluttering the curve.
    if valid_values:
        step = max(1, n // 18)
        for index, value in points[1:]:
            if value is None or (index % step) != 0 and index != n:
                continue
            pygame.draw.circle(gs.screen, (235, 235, 240), point_xy(index, value), 2)  # type: ignore

    # Simple move/ply axis labels.
    left_tick = FONT_REVIEW_SMALL.render("Start", True, (125, 125, 138))
    right_tick = FONT_REVIEW_SMALL.render("End", True, (125, 125, 138))
    gs.screen.blit(left_tick, (plot_rect.left, plot_rect.bottom + 2))  # type: ignore
    gs.screen.blit(
        right_tick,
        (plot_rect.right - right_tick.get_width(), plot_rect.bottom + 2),
    )  # type: ignore

    if not valid_values:
        msg = FONT_REVIEW_SMALL.render(
            "Waiting for completed evaluations", True, (150, 150, 160)
        )
        gs.screen.blit(
            msg,
            (plot_rect.centerx - msg.get_width() // 2,
             plot_rect.centery - msg.get_height() // 2),
        )  # type: ignore

    white_pct = sum(valid_values) / len(valid_values) if valid_values else 50.0
    black_pct = 100.0 - white_pct

    legend_y = frame_rect.bottom + 7
    white_sq = pygame.Rect(frame_rect.x + 4, legend_y, 10, 10)
    pygame.draw.rect(gs.screen, (232, 232, 236), white_sq, border_radius=2)  # type: ignore
    pygame.draw.rect(gs.screen, (90, 90, 100), white_sq, width=1, border_radius=2)  # type: ignore
    white_txt = FONT_REVIEW_SMALL.render(f"{white_name} avg {white_pct:.0f}%", True, (200, 200, 210))
    gs.screen.blit(white_txt, (white_sq.right + 5, legend_y - 3))  # type: ignore

    black_txt = FONT_REVIEW_SMALL.render(
        f"{black_name} avg {black_pct:.0f}%", True, (200, 200, 210)
    )
    black_sq = pygame.Rect(frame_rect.right - 14, legend_y, 10, 10)
    pygame.draw.rect(gs.screen, (40, 40, 46), black_sq, border_radius=2)  # type: ignore
    pygame.draw.rect(gs.screen, (90, 90, 100), black_sq, width=1, border_radius=2)  # type: ignore
    gs.screen.blit(black_txt, (black_sq.left - 5 - black_txt.get_width(), legend_y - 3))  # type: ignore

def draw_review_board_big(panel_rect, opp_name):
    """Большая доска с позицией ПОСЛЕ выбранного хода и стрелками сравнения."""

    display_board, last_move, rec, rec_idx = get_review_board_state()
    decision_board = _get_decision_board(rec, rec_idx)

    label_text = "Position After Move" if rec is not None else "Starting Position"
    label_surf = FONT_REVIEW_LABEL.render(label_text, True, (160, 160, 170))
    gs.screen.blit(label_surf, (panel_rect.centerx - label_surf.get_width() // 2, panel_rect.y + 2))#type: ignore

    sq = REVIEW_BIG_SQ_SIZE
    arrow_w = 48
    gap = 16
    board_y = panel_rect.y + 32
    board_size = sq * 8
    # Keep the board centered; place the eval bar immediately to its left and
    # move the previous button left of the bar so the controls never overlap.
    board_x = panel_rect.centerx - board_size // 2
    bar_rect = pygame.Rect(board_x - 8 - EVAL_BAR_WIDTH, board_y, EVAL_BAR_WIDTH, board_size)
    prev_x = bar_rect.x - 8 - arrow_w

    # The review bar is independent from live-game move classification, but it
    # uses the same White-POV score conversion, colours, scale and layout logic.
    if gs.review_eval_bar_enabled:
        bar_eval, bar_wp, bar_mate_sign = _review_eval_bar_state()
        draw_evaluation_bar(
            gs.screen, bar_rect, bar_eval, gs.player_color,
            white_probability=bar_wp,
            mate_sign=bar_mate_sign,
        )  # type: ignore[arg-type]

    # A dedicated toggle is visible even when the bar is hidden.
    toggle_rect = pygame.Rect(panel_rect.right - 145, panel_rect.y + 2, 128, 24)
    gs.review_eval_toggle_rect = toggle_rect
    toggle_hover = toggle_rect.collidepoint(get_review_mouse_pos())
    toggle_bg = (42, 86, 56) if gs.review_eval_bar_enabled else (42, 42, 50)
    if toggle_hover:
        toggle_bg = (58, 108, 70) if gs.review_eval_bar_enabled else (62, 62, 74)
    pygame.draw.rect(gs.screen, toggle_bg, toggle_rect, border_radius=6)
    toggle_border = (95, 200, 120) if gs.review_eval_bar_enabled else (75, 75, 88)
    pygame.draw.rect(gs.screen, toggle_border, toggle_rect, width=1, border_radius=6)
    toggle_text = FONT_REVIEW_SMALL.render(
        f"Eval Bar: {'ON' if gs.review_eval_bar_enabled else 'OFF'}", True,
        (180, 255, 194) if gs.review_eval_bar_enabled else (175, 175, 185),
    )
    gs.screen.blit(toggle_text, (toggle_rect.centerx - toggle_text.get_width() // 2,
                                 toggle_rect.centery - toggle_text.get_height() // 2))

    light, dark = get_board_theme_colors()
    for square in chess.SQUARES:
        c, r = get_board_coords(square)
        is_light = (chess.square_rank(square) + chess.square_file(square)) % 2 != 0
        color = light if is_light else dark
        pygame.draw.rect(gs.screen, color, pygame.Rect(board_x + c * sq, board_y + r * sq, sq, sq))#type: ignore

    if last_move:
        if rec is not None:
            hl_color = rec["col"]
            hl_alpha = 140 if rec["cat"] in ("Brilliant", "Great") else 75
        else:
            hl_color = (255, 255, 150)
            hl_alpha = 60
        for square in [last_move.from_square, last_move.to_square]:
            c, r = get_board_coords(square)
            surf = pygame.Surface((sq, sq), pygame.SRCALPHA)
            surf.fill((*hl_color, hl_alpha))
            gs.screen.blit(surf, (board_x + c * sq, board_y + r * sq))#type: ignore

        if rec is not None and rec["cat"] == "Brilliant":
            c, r = get_board_coords(last_move.to_square)
            pulse_cx = board_x + c * sq + sq // 2
            pulse_cy = board_y + r * sq + sq // 2
            draw_brilliant_pulse(gs.screen, pulse_cx, pulse_cy, sq, hl_color)

    # The visible board is after the played move. Both comparison arrows come
    # from the same pre-move decision position: green = best, amber = played.
    is_check = display_board.is_check()
    king_sq = display_board.king(display_board.turn) if is_check else None

    for square in chess.SQUARES:
        if gs.review_animating and square == gs.review_anim_skip_sq:
            continue
        piece = display_board.piece_at(square)
        if piece:
            c, r = get_board_coords(square)
            x = board_x + c * sq
            y = board_y + r * sq

            if is_check and square == king_sq:
                glitch_surf = pygame.Surface((sq, sq), pygame.SRCALPHA)
                glitch_surf.fill((255, 0, 0, random.randint(40, 120)))
                gs.screen.blit(glitch_surf, (x, y))#type: ignore
                x += random.randint(-4, 4)
                y += random.randint(-4, 4)

            gs.screen.blit(gs.REVIEW_BIG_PIECE_IMAGES[piece.symbol()], (x, y))#type: ignore

    if gs.review_animating and gs.review_anim_piece and gs.review_anim_start_sq is not None and gs.review_anim_end_sq is not None:
        t = (1 - math.cos(gs.review_anim_progress * math.pi)) / 2
        sc, sr = get_board_coords(gs.review_anim_start_sq)
        ec, er = get_board_coords(gs.review_anim_end_sq)
        anim_start_x = board_x + sc * sq
        anim_start_y = board_y + sr * sq
        anim_end_x = board_x + ec * sq
        anim_end_y = board_y + er * sq
        cur_x = round(anim_start_x + (anim_end_x - anim_start_x) * t)
        cur_y = round(anim_start_y + (anim_end_y - anim_start_y) * t)
        gs.screen.blit(gs.REVIEW_BIG_PIECE_IMAGES[gs.review_anim_piece.symbol()], (cur_x, cur_y))#type: ignore

    # The piece must land before comparison arrows become visible.
    if rec is not None and not gs.review_animating and not gs.review_arrows_wait:
        best_move = rec.get("best_move")
        if last_move and last_move != best_move:
            _draw_review_arrow(gs.screen, board_x, board_y, sq, last_move, (236, 150, 72), width=8)
        if should_draw_best_move_arrow(rec, last_move, decision_board):
            _draw_review_arrow(gs.screen, board_x, board_y, sq, best_move, (95, 220, 125), width=8)

    board_rect = pygame.Rect(board_x, board_y, board_size, board_size)
    pygame.draw.rect(gs.screen, (60, 60, 70), board_rect, width=1)#type: ignore

    if rec is not None:
        c, r = get_board_coords(last_move.to_square) #type: ignore
        badge_r = 15
        badge_cx = board_x + c * sq + sq
        badge_cy = board_y + r * sq
        pygame.draw.circle(gs.screen, (24, 24, 28), (badge_cx, badge_cy), badge_r + 3)#type: ignore
        pygame.draw.circle(gs.screen, rec["col"], (badge_cx, badge_cy), badge_r)#type: ignore
        badge_emoji = font_emoji.render(rec["emoji"], True, (255, 255, 255))
        gs.screen.blit(badge_emoji, (badge_cx - badge_emoji.get_width() // 2, badge_cy - badge_emoji.get_height() // 2))#type: ignore

    arrow_y = board_y + board_size // 2 - arrow_w // 2
    prev_rect = pygame.Rect(prev_x, arrow_y, arrow_w, arrow_w)
    next_rect = pygame.Rect(board_x + board_size + gap, arrow_y, arrow_w, arrow_w)
    gs.review_prev_rect = prev_rect
    gs.review_next_rect = next_rect

    mouse_pos = get_review_mouse_pos()
    can_prev = gs.review_ply_index > 0
    can_next = gs.review_ply_index < len(gs.full_move_records)

    for rct, enabled, glyph in [(prev_rect, can_prev, "◀"), (next_rect, can_next, "▶")]:
        is_hover = enabled and rct.collidepoint(mouse_pos)
        bg = COLOR_BTN_HOVER if is_hover else COLOR_BTN
        if not enabled:
            bg = (35, 35, 40)
        pygame.draw.rect(gs.screen, bg, rct, border_radius=10)#type: ignore
        txt_col = (230, 230, 235) if enabled else (80, 80, 88)
        g_surf = FONT_REVIEW_NAV_BIG.render(glyph, True, txt_col)
        gs.screen.blit(g_surf, (rct.centerx - g_surf.get_width() // 2, rct.centery - g_surf.get_height() // 2))#type: ignore

    info_y = board_y + board_size + 14
    if rec is None:
        move_line = FONT_REVIEW_MOVE_BIG.render("Starting position", True, (200, 200, 205))
        gs.screen.blit(move_line, (panel_rect.centerx - move_line.get_width() // 2, info_y))#type: ignore
    else:
        move_no = rec_idx // 2 + 1
        prefix = f"{move_no}." if rec["color"] == chess.WHITE else f"{move_no}..."
        text_surf = FONT_REVIEW_MOVE_BIG.render(f"{prefix} {rec['san']}", True, rec["col"])
        emoji_surf = font_emoji.render(rec["emoji"], True, rec["col"])
        gap2 = 8
        total_w = emoji_surf.get_width() + gap2 + text_surf.get_width()
        line_x = panel_rect.centerx - total_w // 2
        emoji_y = info_y + (text_surf.get_height() - emoji_surf.get_height()) // 2
        gs.screen.blit(emoji_surf, (line_x, emoji_y))#type: ignore
        gs.screen.blit(text_surf, (line_x + emoji_surf.get_width() + gap2, info_y))#type: ignore

        who = "You" if rec["color"] == gs.player_color else opp_name
        cat_text = CAT_LABELS.get(rec["cat"], rec["cat"])
        sub_line = FONT_REVIEW_SMALL_BIG.render(f"{who} — {cat_text}", True, (170, 170, 180))
        gs.screen.blit(sub_line, (panel_rect.centerx - sub_line.get_width() // 2, info_y + 30))#type: ignore

    best_san = rec.get("best_san") if rec is not None else None
    if rec is not None and rec.get("evaluation_pending"):
        best_line = FONT_REVIEW_SMALL_BIG.render("Engine is analyzing this move...", True, (190, 190, 205))
    elif best_san:
        played_san = rec.get("san", "—")
        if rec.get("cat") == "Best" and rec.get("move") != rec.get("best_move"):
            best_text = f"Best-equivalent: {played_san}  |  Engine top pick: {best_san}"
        else:
            best_text = f"Engine top pick: {best_san}  |  Played: {played_san}"
        best_line = FONT_REVIEW_SMALL_BIG.render(
            best_text, True, (115, 225, 140),
        )
    elif rec is not None:
        best_line = FONT_REVIEW_SMALL_BIG.render("Best move unavailable for this position", True, (170, 170, 180))
    else:
        best_line = FONT_REVIEW_SMALL_BIG.render("Select a move to see the engine's best alternative", True, (170, 170, 180))
    gs.screen.blit(best_line, (panel_rect.centerx - best_line.get_width() // 2, info_y + 50))#type: ignore

    comment_text = rec.get("comment", "") if rec is not None else ""
    if comment_text:
        # Opening-aware coach comments include theory, strategic purpose, and
        # tactical consequences. Keep enough room to show the expanded text.
        max_comment_width = max(240, panel_rect.width - 80)
        words = comment_text.split()
        comment_lines = []
        current_line = ""
        for word in words:
            candidate = f"{current_line} {word}".strip()
            if current_line and FONT_REVIEW_SMALL.size(candidate)[0] > max_comment_width:
                comment_lines.append(current_line)
                current_line = word
            else:
                current_line = candidate
        if current_line:
            comment_lines.append(current_line)
        max_lines = 6
        if len(comment_lines) > max_lines:
            comment_lines = comment_lines[:max_lines]
            last = comment_lines[-1]
            while last and FONT_REVIEW_SMALL.size(last + "…")[0] > max_comment_width:
                last = last.rsplit(" ", 1)[0] if " " in last else ""
            comment_lines[-1] = (last + "…") if last else "…"
        line_h = FONT_REVIEW_SMALL.get_linesize()
        comment_x = panel_rect.x + 40
        comment_y = info_y + 72
        for i, text_line in enumerate(comment_lines):
            comment_surf = FONT_REVIEW_SMALL.render(text_line, True, (200, 200, 210))
            gs.screen.blit(comment_surf, (comment_x, comment_y + i * line_h))#type: ignore

def _draw_review_progress_widget(target_surf):
    """Show live quick/deep review progress without covering the review content."""
    if not gs.review_analysis_started:
        return

    done, total = getattr(gs, "review_analysis_progress", (0, 0))
    phase = str(getattr(gs, "review_analysis_phase", "Idle") or "Idle")
    refining = bool(getattr(gs, "review_analysis_refining", False))
    failed = phase in ("Engine unavailable", "Analysis stopped", "Analysis unavailable")
    complete = phase == "Complete" and not refining

    if complete:
        heading = "DEEP REVIEW COMPLETE"
        status_color = (105, 205, 130)
        ratio = 1.0
    elif failed:
        heading = "DEEP REVIEW UNAVAILABLE"
        status_color = (225, 155, 95)
        ratio = (done / total) if total else 0.0
    elif phase == "Deep analysis":
        heading = "DEEP REVIEW"
        status_color = (75, 190, 220)
        ratio = (done / total) if total else 0.0
    else:
        heading = "PREPARING DEEP REVIEW"
        status_color = (150, 165, 190)
        # This is explicitly the quick/preparation phase, not the deep pass.
        ratio = (done / total) if total else 0.0

    panel_w, panel_h = 360, 66
    panel = pygame.Rect(16, 10, panel_w, panel_h)
    pygame.draw.rect(target_surf, (24, 26, 34), panel, border_radius=10)
    pygame.draw.rect(target_surf, (68, 74, 88), panel, width=1, border_radius=10)

    heading_surf = FONT_REVIEW_SMALL.render(heading, True, status_color)
    target_surf.blit(heading_surf, (panel.x + 11, panel.y + 7))

    if total > 0:
        counter = f"{min(done, total)}/{total}"
        pct = int(max(0.0, min(1.0, ratio)) * 100)
        counter_surf = FONT_REVIEW_SMALL.render(f"{counter}  ·  {pct}%", True, (215, 216, 225))
    else:
        counter_surf = FONT_REVIEW_SMALL.render("Waiting for positions", True, (185, 188, 198))
    target_surf.blit(counter_surf, (panel.right - counter_surf.get_width() - 11, panel.y + 7))

    bar = pygame.Rect(panel.x + 11, panel.y + 29, panel_w - 22, 8)
    pygame.draw.rect(target_surf, (52, 55, 66), bar, border_radius=4)
    fill_w = max(0, min(bar.w, int(bar.w * max(0.0, min(1.0, ratio)))))
    if fill_w:
        fill = pygame.Rect(bar.x, bar.y, fill_w, bar.h)
        pygame.draw.rect(target_surf, status_color, fill, border_radius=4)

    active = list(getattr(gs, "review_analysis_active_moves", {}).values())
    active.sort(key=lambda item: int(item.get("ply_index", 0)))
    if active:
        labels = []
        for item in active[:2]:
            ply = max(0, int(item.get("ply_index", 0)))
            move_no = ply // 2 + 1
            prefix = f"{move_no}." if ply % 2 == 0 else f"{move_no}..."
            labels.append(f"{prefix} {item.get('san', '?')}")
        extra = len(active) - len(labels)
        active_text = "Analyzing: " + " / ".join(labels)
        if extra > 0:
            active_text += f"  +{extra} more"
    elif complete:
        active_text = "All moves have been checked"
    elif failed:
        active_text = "Check the console for the engine error"
    elif phase == "Deep analysis":
        active_text = "Stockfish workers are preparing the next position..."
    else:
        active_text = "Quick pass is preparing the deep review..."

    available_w = panel_w - 22
    while active_text and FONT_REVIEW_SMALL.size(active_text)[0] > available_w:
        active_text = active_text[:-2] + "…"
    active_surf = FONT_REVIEW_SMALL.render(active_text, True, (175, 178, 190))
    target_surf.blit(active_surf, (panel.x + 11, panel.y + 43))


def draw_game_review():

    if not gs.review_analysis_done:
        draw_atmospheric_background()

        title_surf = FONT_REVIEW_TITLE.render("Game Review", True, (235, 235, 240))
        gs.screen.blit(title_surf, (WIN_W // 2 - title_surf.get_width() // 2, 16))#type: ignore

        center_h = WIN_H // 2
        done, total = gs.review_analysis_progress
        msg = "Analyzing game..."
        msg_surf = FONT_REVIEW_HEADER.render(msg, True, (200, 200, 210))
        gs.screen.blit(msg_surf, (WIN_W // 2 - msg_surf.get_width() // 2, center_h - 30))#type: ignore

        bar_w, bar_h = 400, 16
        bar_rect = pygame.Rect(WIN_W // 2 - bar_w // 2, center_h + 10, bar_w, bar_h)
        pygame.draw.rect(gs.screen, (45, 45, 52), bar_rect, border_radius=8)#type: ignore
        ratio = (done / total) if total else 0.0
        fill_rect = pygame.Rect(bar_rect.x, bar_rect.y, int(bar_w * ratio), bar_h)
        pygame.draw.rect(gs.screen, (110, 170, 110), fill_rect, border_radius=8)#type: ignore
        pygame.draw.rect(gs.screen, (80, 80, 90), bar_rect, width=1, border_radius=8)#type: ignore
        return

    real_screen = gs.screen
    content_surf = _get_review_content_surface()
    gs.screen = content_surf

    draw_atmospheric_background()

    title_surf = FONT_REVIEW_TITLE.render("Game Review", True, (235, 235, 240))
    gs.screen.blit(title_surf, (WIN_W // 2 - title_surf.get_width() // 2, 16))

    # Summary columns always follow the actual board colors: White on the left,
    # Black on the right. The YOU/Bot labels therefore swap when the player is Black.
    if gs.bot_vs_bot:
        bot_names = {1: "Gaster", 2: "JDH", 3: "Custom Bot", 4: "Jevil", 5: "Selels"}
        white_name = bot_names.get(gs.bot_vs_bot_bots.get("white", 3), "White Bot")
        black_name = bot_names.get(gs.bot_vs_bot_bots.get("black", 1), "Black Bot")
        you_name = white_name
        opp_name = black_name
    else:
        if gs.selected_bot == 1:
            opp_name = "GASTER" if gs.gaster_true_form_active else "Gaster"
        elif gs.selected_bot == 2:
            opp_name = "JDH"
        elif gs.selected_bot == 4:
            opp_name = "Jevil"
        elif gs.selected_bot == 5:
            opp_name = "Selels"
        else:
            opp_name = "Bot"
        you_name = "YOU"
        white_name = you_name if gs.player_color == chess.WHITE else opp_name
        black_name = you_name if gs.player_color == chess.BLACK else opp_name

    white_stats = gs.move_stats[chess.WHITE]  # type: ignore[index]
    black_stats = gs.move_stats[chess.BLACK]  # type: ignore[index]
    white_sum = ChessMoveEvaluator.summarize_side(white_stats)
    black_sum = ChessMoveEvaluator.summarize_side(black_stats)
    white_acc, black_acc = white_sum["accuracy"], black_sum["accuracy"]
    white_rating, black_rating = white_sum["rating"], black_sum["rating"]

    def fmt_acc(value):
        return "-" if value is None else f"{value:.1f}%"

    def fmt_rating(value, calibrated=False):
        if value is None:
            return "-"
        # The current default table is provisional until the bundled
        # Stockfish UCI_Elo calibration workflow is run for this engine build.
        return str(value) if calibrated else f"≈{value}"

    col_w = 260
    left_x = WIN_W // 2 - col_w - 30
    right_x = WIN_W // 2 + 30

    left_hdr = FONT_REVIEW_HEADER.render(white_name, True, (230, 230, 235))
    right_hdr = FONT_REVIEW_HEADER.render(black_name, True, (230, 230, 235))
    gs.screen.blit(left_hdr, (left_x + col_w // 2 - left_hdr.get_width() // 2, 80))
    gs.screen.blit(right_hdr, (right_x + col_w // 2 - right_hdr.get_width() // 2, 80))

    # Match result badges stay attached to the White/Black columns as well.
    if gs.game_result_text == "DRAW":
        white_badge = black_badge = ("DRAW", "🤝", (190, 190, 100))
    elif gs.bot_vs_bot and gs.game_result_text == "MATCH STOPPED":
        white_badge = black_badge = ("STOP", "⏹", (175, 175, 190))
    else:
        if gs.bot_vs_bot:
            white_won = gs.board.result() == "1-0"
        else:
            player_won = gs.game_result_text == "YOU WIN"
            white_won = player_won if gs.player_color == chess.WHITE else not player_won
        white_badge = ("WIN", "🏆", (95, 220, 120)) if white_won else ("LOST", "💀", (225, 80, 80))
        black_badge = ("LOST", "💀", (225, 80, 80)) if white_won else ("WIN", "🏆", (95, 220, 120))

    def draw_result_badge(center_x, y, badge):
        text, emoji, color = badge
        emoji_surf = font_emoji.render(emoji, True, color)
        text_surf = FONT_REVIEW_RESULT.render(text, True, color)
        gap = 6
        total_w = emoji_surf.get_width() + gap + text_surf.get_width()
        bx = center_x - total_w // 2
        gs.screen.blit(emoji_surf, (bx, y - 2))#type: ignore
        gs.screen.blit(text_surf, (bx + emoji_surf.get_width() + gap, y + 2))#type: ignore

    draw_result_badge(left_x + col_w // 2, 56, white_badge)
    draw_result_badge(right_x + col_w // 2, 56, black_badge)

    def draw_stat_box(x, y, w, h, value_text, highlight):
        rect = pygame.Rect(x, y, w, h)
        bg = (235, 235, 235) if highlight else (55, 55, 62)
        txt_col = (20, 20, 20) if highlight else (230, 230, 235)
        pygame.draw.rect(gs.screen, bg, rect, border_radius=8)#type: ignore
        vs = FONT_REVIEW_VALUE.render(value_text, True, txt_col)
        gs.screen.blit(vs, (rect.centerx - vs.get_width() // 2, rect.centery - vs.get_height() // 2))#type: ignore

    # Keep the result screen focused: Accuracy is the only top-line metric.
    metric_w = 150
    for center_x, acc_value, highlight in (
        (left_x + col_w // 2, white_acc, white_name == "YOU"),
        (right_x + col_w // 2, black_acc, black_name == "YOU"),
    ):
        acc_label = FONT_REVIEW_LABEL.render("Accuracy", True, (160, 160, 170))
        acc_x = center_x - metric_w // 2
        gs.screen.blit(acc_label, (center_x - acc_label.get_width() // 2, 108))
        draw_stat_box(acc_x, 128, metric_w, 36, fmt_acc(acc_value), highlight)

    y = 170
    row_h = 20
    for cat_name, emoji, cat_color in REVIEW_ROWS:
        lbl_surf = FONT_REVIEW_LABEL.render(cat_name, True, (185, 185, 195))
        gs.screen.blit(lbl_surf, (WIN_W // 2 - 175, y + 1))

        white_n = white_stats["counts"][cat_name]
        black_n = black_stats["counts"][cat_name]

        white_surf = FONT_REVIEW_LABEL.render(str(white_n), True, cat_color)
        black_surf = FONT_REVIEW_LABEL.render(str(black_n), True, cat_color)
        gs.screen.blit(white_surf, (left_x + col_w - 40 - white_surf.get_width() // 2, y))
        gs.screen.blit(black_surf, (right_x + 40 - black_surf.get_width() // 2, y))

        badge_cx = WIN_W // 2
        badge_cy = y + lbl_surf.get_height() // 2
        badge_r = 10
        pygame.draw.circle(gs.screen, cat_color, (badge_cx, badge_cy), badge_r)
        icon_surf = font_emoji_small.render(emoji, True, (255, 255, 255))
        gs.screen.blit(icon_surf, (badge_cx - icon_surf.get_width() // 2, badge_cy - icon_surf.get_height() // 2))

        y += row_h

    y += 6
    pygame.draw.line(gs.screen, (60, 60, 70), (WIN_W // 2 - 260, y), (WIN_W // 2 + 260, y), 1)
    y += 14

    rating_label = FONT_REVIEW_LABEL.render("Performance", True, (160, 160, 170))
    gs.screen.blit(rating_label, (WIN_W // 2 - rating_label.get_width() // 2, y))
    y += 22
    draw_stat_box(
        left_x + col_w // 2 - 70, y, 140, 36,
        fmt_rating(white_rating, white_sum.get("rating_calibrated", False)),
        white_name == "YOU",
    )
    draw_stat_box(
        right_x + col_w // 2 - 70, y, 140, 36,
        fmt_rating(black_rating, black_sum.get("rating_calibrated", False)),
        black_name == "YOU",
    )
    y += 36

    # === НИЖНЯЯ ЗОНА: слева история ходов, справа мини-доска с навигацией ===
    section_top = y + 26
    section_h = 300
    left_panel = pygame.Rect(60, section_top, 500, section_h)
    right_panel = pygame.Rect(590, section_top, 500, section_h)

    # --- история ходов ---
    hist_title = FONT_REVIEW_LABEL.render("Move History", True, (160, 160, 170))
    gs.screen.blit(hist_title, (left_panel.centerx - hist_title.get_width() // 2, left_panel.y - 22))

    hist_rect = left_panel
    gs.review_history_rect = hist_rect
    pygame.draw.rect(gs.screen, (26, 26, 31), hist_rect, border_radius=8)
    pygame.draw.rect(gs.screen, (60, 60, 70), hist_rect, width=1, border_radius=8)

    row_h2 = 21
    visible_rows = max(1, hist_rect.height // row_h2)
    total_pairs = (len(gs.full_move_records) + 1) // 2
    max_scroll = max(0, total_pairs - visible_rows)
    gs.review_history_scroll = max(0, min(gs.review_history_scroll, max_scroll))

    gs.review_history_row_rects = []
    prev_clip = gs.screen.get_clip()
    gs.screen.set_clip(hist_rect)
    for row_i in range(visible_rows):
        pair_idx = gs.review_history_scroll + row_i
        if pair_idx >= total_pairs:
            break
        w_idx = pair_idx * 2
        b_idx = w_idx + 1
        ry = hist_rect.y + 6 + row_i * row_h2

        num_surf = font_chess_hist.render(f"{pair_idx + 1}.", True, (130, 130, 140))
        gs.screen.blit(num_surf, (hist_rect.x + 12, ry))

        w_rec = gs.full_move_records[w_idx]
        w_surf = font_chess_hist.render(w_rec["san"], True, w_rec["col"])
        w_move_rect = pygame.Rect(hist_rect.x + 55, ry, 200, row_h2)
        if gs.review_ply_index == w_idx + 1:
            pygame.draw.rect(gs.screen, (55, 55, 65), w_move_rect, border_radius=4)
        gs.screen.blit(w_surf, (hist_rect.x + 55, ry))
        gs.review_history_row_rects.append((w_move_rect, w_idx + 1))

        if b_idx < len(gs.full_move_records):
            b_rec = gs.full_move_records[b_idx]
            b_surf = font_chess_hist.render(b_rec["san"], True, b_rec["col"])
            b_move_rect = pygame.Rect(hist_rect.x + 265, ry, 200, row_h2)
            if gs.review_ply_index == b_idx + 1:
                pygame.draw.rect(gs.screen, (55, 55, 65), b_move_rect, border_radius=4)
            gs.screen.blit(b_surf, (hist_rect.x + 265, ry))
            gs.review_history_row_rects.append((b_move_rect, b_idx + 1))
    gs.screen.set_clip(prev_clip)

    if total_pairs > visible_rows:
        sb_x = hist_rect.right - 10
        sb_h_total = hist_rect.height - 12
        visible_ratio = visible_rows / total_pairs
        thumb_h = max(16, int(sb_h_total * visible_ratio))
        scroll_ratio = gs.review_history_scroll / max_scroll if max_scroll else 0
        thumb_y = hist_rect.y + 6 + scroll_ratio * (sb_h_total - thumb_h)
        pygame.draw.rect(gs.screen, (90, 90, 105), (sb_x, thumb_y, 4, thumb_h), border_radius=2)

    # --- диаграмма доминации (на одном уровне с историей ходов) ---
    pygame.draw.rect(gs.screen, (26, 26, 31), right_panel, border_radius=16)
    pygame.draw.rect(gs.screen, (60, 60, 70), right_panel, width=1, border_radius=8)
    draw_domination_chart(right_panel, white_name, black_name)

    # === доска на всю ширину экрана, под диаграммой и историей ходов ===
    board_section_top = section_top + section_h + 34
    board_panel = pygame.Rect(60, board_section_top, WIN_W - 120, REVIEW_BOARD_PANEL_H)
    pygame.draw.rect(gs.screen, (26, 26, 31), board_panel, border_radius=16)
    pygame.draw.rect(gs.screen, (60, 60, 70), board_panel, width=1, border_radius=8)
    draw_review_board_big(board_panel, opp_name)

    btn_w, btn_h = 260, 44
    btn_rect = pygame.Rect(WIN_W // 2 - btn_w // 2, board_panel.bottom + 18, btn_w, btn_h)
    gs.review_continue_rect = btn_rect
    is_hover = btn_rect.collidepoint(get_review_mouse_pos())
    pygame.draw.rect(gs.screen, (90, 170, 90) if is_hover else (70, 140, 70), btn_rect, border_radius=10)
    btn_txt = FONT_REVIEW_BTN.render("Continue", True, (255, 255, 255))
    gs.screen.blit(btn_txt, (btn_rect.centerx - btn_txt.get_width() // 2, btn_rect.centery - btn_txt.get_height() // 2))

    # --- переносим на настоящий экран только видимую (с учётом прокрутки) часть ---
    gs.screen = real_screen
    max_scroll = max(0, REVIEW_CONTENT_H - WIN_H)
    gs.review_scroll_offset = max(0, min(gs.review_scroll_offset, max_scroll))
    visible_area = pygame.Rect(0, gs.review_scroll_offset, WIN_W, WIN_H)

    # тряска экрана + красная вспышка при просмотре хода-зевка (Blunder)
    shake_dx, shake_dy, flash_alpha = get_review_screen_effects()
    if shake_dx or shake_dy:
        gs.screen.fill(COLOR_MENU_BG)   # заливаем фон, чтобы дрожание не оставляло "мусор" по краям кадра#type: ignore
    gs.screen.blit(content_surf, (shake_dx, shake_dy), area=visible_area)#type: ignore

    if flash_alpha > 0:
        flash_surf = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        flash_surf.fill((210, 40, 40, flash_alpha))
        gs.screen.blit(flash_surf, (0, 0))#type: ignore

    # Keep deep-review status pinned to the window rather than the scrollable
    # content canvas, so users can see progress while browsing the board/history.
    _draw_review_progress_widget(gs.screen)

    if max_scroll > 0:
        sb_x = WIN_W - 9
        sb_h_total = WIN_H - 20
        visible_ratio = WIN_H / REVIEW_CONTENT_H
        thumb_h = max(30, int(sb_h_total * visible_ratio))
        scroll_ratio = gs.review_scroll_offset / max_scroll
        thumb_y = 10 + scroll_ratio * (sb_h_total - thumb_h)
        pygame.draw.rect(gs.screen, (45, 45, 52), (sb_x - 1, 10, 6, sb_h_total), border_radius=3)#type: ignore
        pygame.draw.rect(gs.screen, (140, 140, 155), (sb_x, thumb_y, 4, thumb_h), border_radius=2)#type: ignore

# Совместимость со старым внутренним именем.
_review_mouse_pos = get_review_mouse_pos
