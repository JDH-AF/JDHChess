"""Отрисовка шахматной доски и правой панели."""
import math
import random
import chess
import pygame
from src.core import game_state as gs
from src.core.settings import *
from src.chess.geometry import get_board_coords, get_board_theme_colors
from src.audio.assets import (
    get_glyph_surface, font_emoji, font_ui, font_ui_bold, font_chess_hist,
    font_eval_num, FONT_PANEL_BTN,
)
from src.core.game_actions import can_take_back
from src.interface.eval_bar import draw_evaluation_bar
def draw_eval_bar():
    """Draw the shared evaluation bar for the current live-game score."""
    bar_rect = pygame.Rect(EVAL_BAR_X, BOARD_Y, EVAL_BAR_WIDTH, BOARD_WIDTH)
    draw_evaluation_bar(
        gs.screen, bar_rect, gs.current_eval, gs.player_color,
        white_probability=gs.current_eval_wp,
        mate_sign=gs.current_eval_mate_sign,
    )  # type: ignore[arg-type]


def draw_right_panel():
    panel_rect = pygame.Rect(RIGHT_PANEL_X, BOARD_Y, RIGHT_PANEL_W, BOARD_WIDTH)
    pygame.draw.rect(gs.screen, COLOR_PANEL_BG, panel_rect, border_radius=8)#type: ignore
    pygame.draw.rect(gs.screen, (60, 60, 70), panel_rect, width=2, border_radius=8)#type: ignore

    if gs.selected_bot == 4:
        # Jevil chess mode deliberately exposes only one control: leave the match.
        gs.back_rect = None
        gs.resign_rect = None
        gs.sf_toggle_rect = None
        gs.eval_toggle_rect = None
        history_title = font_ui_bold.render("Jevil's Moves:", True, (195, 170, 230))
        gs.screen.blit(history_title, (RIGHT_PANEL_X + 17, BOARD_Y + 18))  # type: ignore[arg-type]
        visible_lines = max(1, (BOARD_WIDTH - 112) // 23)
        start_idx = max(0, min(gs.history_scroll_offset, max(0, len(gs.move_history) - visible_lines)))
        for i, move_text in enumerate(gs.move_history[start_idx:start_idx + visible_lines]):
            move_color = (225, 218, 240) if "White" in move_text else (176, 157, 204)
            move_surf = font_chess_hist.render(move_text, True, move_color)
            # Fit long rows inside the narrow panel without changing the move text.
            if move_surf.get_width() > RIGHT_PANEL_W - 30:
                move_surf = pygame.transform.smoothscale(
                    move_surf, (RIGHT_PANEL_W - 30, move_surf.get_height())
                )
            gs.screen.blit(move_surf, (RIGHT_PANEL_X + 15, BOARD_Y + 52 + i * 23))  # type: ignore[arg-type]

        exit_rect = pygame.Rect(RIGHT_PANEL_X + 15, BOARD_Y + BOARD_WIDTH - 52,
                                RIGHT_PANEL_W - 30, 34)
        gs.jevil_exit_rect = exit_rect
        hovered = exit_rect.collidepoint(pygame.mouse.get_pos())
        bg = (73, 42, 91) if hovered else (48, 31, 62)
        border = (211, 174, 255) if hovered else (130, 98, 158)
        pygame.draw.rect(gs.screen, bg, exit_rect, border_radius=5)  # type: ignore[arg-type]
        pygame.draw.rect(gs.screen, border, exit_rect, width=2, border_radius=5)  # type: ignore[arg-type]
        label = FONT_PANEL_BTN.render("Exit Match", True, (241, 226, 255))
        gs.screen.blit(label, label.get_rect(center=exit_rect.center))  # type: ignore[arg-type]
        return

    gs.jevil_exit_rect = None
    eval_box = pygame.Rect(RIGHT_PANEL_X + 15, BOARD_Y + 15, RIGHT_PANEL_W - 30, 45)
    pygame.draw.rect(gs.screen, (20, 20, 24), eval_box, border_radius=6)#type: ignore
    pygame.draw.rect(gs.screen, gs.last_move_classification["color"], eval_box, width=2, border_radius=6)#type: ignore
    
    eval_text = font_ui_bold.render(gs.last_move_classification["text"], True, gs.last_move_classification["color"])
    gs.screen.blit(eval_text, (eval_box.x + 12, eval_box.y + 11))#type: ignore
    
    if gs.last_move_classification.get("emoji"):
        emoji_surf = font_emoji.render(gs.last_move_classification["emoji"], True, gs.last_move_classification["color"])
        gs.screen.blit(emoji_surf, (eval_box.x + 12 + eval_text.get_width() + 5, eval_box.y + 11))#type: ignore
        
    hist_title = font_ui.render("Moves History:", True, (160, 160, 170))
    gs.screen.blit(hist_title, (RIGHT_PANEL_X + 18, BOARD_Y + 75))#type: ignore

    hist_start_y = BOARD_Y + 100
    start_idx = gs.history_scroll_offset
    end_idx = start_idx + 12
    display_moves = gs.move_history[start_idx:end_idx]
    
    for i, m_text in enumerate(display_moves):
        col = (220, 220, 220) if "White" in m_text else (170, 170, 190)
        t_surf = font_chess_hist.render(f"{start_idx + i + 1}. {m_text}", True, col)
        gs.screen.blit(t_surf, (RIGHT_PANEL_X + 20, hist_start_y + (i * 22)))#type: ignore
        
    if len(gs.move_history) > 12:
        sb_x = RIGHT_PANEL_X + RIGHT_PANEL_W - 12
        sb_h_total = 12 * 22
        pygame.draw.line(gs.screen, (50, 50, 60), (sb_x, hist_start_y), (sb_x, hist_start_y + sb_h_total), 2)#type: ignore
        
        visible_ratio = 10 / len(gs.move_history)
        thumb_h = max(18, int(sb_h_total * visible_ratio))
        scroll_ratio = gs.history_scroll_offset / (len(gs.move_history) - 12)
        thumb_y = hist_start_y + scroll_ratio * (sb_h_total - thumb_h)
        
        pygame.draw.rect(gs.screen, (100, 100, 120), (sb_x - 2, thumb_y, 4, thumb_h), border_radius=2)#type: ignore

    cfg_y = BOARD_Y + BOARD_WIDTH - 105
    pygame.draw.line(gs.screen, (60, 60, 70), (RIGHT_PANEL_X + 15, cfg_y - 15), (RIGHT_PANEL_X + RIGHT_PANEL_W - 15, cfg_y - 15), 1)#type: ignore
    
    cfg_title = font_ui.render("Settings:", True, (120, 120, 130))
    gs.screen.blit(cfg_title, (RIGHT_PANEL_X + 18, cfg_y - 10))#type: ignore

    btn_w = (RIGHT_PANEL_W - 45) // 2
    back_enabled = can_take_back()
    
    btn_labels = [
        "Back",
        "Stop Match" if gs.bot_vs_bot else "Resign",
        "Hint",
        f"Eval: {'ON' if gs.evaluate_moves else 'OFF'}"
    ]
    
    for idx, label in enumerate(btn_labels):
        row = idx // 2
        col = idx % 2
        bx = RIGHT_PANEL_X + 15 + col * (btn_w + 15)
        by = cfg_y + 15 + row * 40
        brect = pygame.Rect(bx, by, btn_w, 30)
        
        if label == "Hint":
            gs.sf_toggle_rect = brect
            active = gs.hint_fen == gs.board.fen()
            bg = (40, 90, 55) if active else (45, 45, 55)
            border = (95, 200, 120) if active else (110, 110, 160)
            txt_col = (170, 255, 190) if active else (205, 205, 225)
        elif "Eval" in label:
            gs.eval_toggle_rect = brect
            bg = (40, 90, 55) if gs.evaluate_moves else (45, 45, 55)
            border = (95, 200, 120) if gs.evaluate_moves else (70, 70, 80)
            txt_col = (170, 255, 190) if gs.evaluate_moves else (140, 140, 150)
        elif "Resign" in label or "Stop Match" in label:
            gs.resign_rect = brect
            bg = (90, 35, 35)
            border = (180, 60, 60)
            txt_col = (255, 180, 180)
        elif "Back" in label:
            gs.back_rect = brect
            if back_enabled:
                bg = (45, 45, 65)
                border = (110, 110, 160)
                txt_col = (205, 205, 225)
            else:
                bg = (32, 32, 36)
                border = (50, 50, 55)
                txt_col = (90, 90, 95)
        else:
            bg, border, txt_col = (45, 45, 55), (70, 70, 80), (140, 140, 150)
            
        pygame.draw.rect(gs.screen, bg, brect, border_radius=4)#type: ignore
        pygame.draw.rect(gs.screen, border, brect, 1, border_radius=4)#type: ignore
        
        bsurf = FONT_PANEL_BTN.render(label, True, txt_col)
        gs.screen.blit(bsurf, (brect.centerx - bsurf.get_width()//2, brect.centery - bsurf.get_height()//2))#type: ignore

def draw_board():
    light, dark = get_board_theme_colors()
    for sq in chess.SQUARES:
        c, r = get_board_coords(sq)
        is_light = (chess.square_rank(sq) + chess.square_file(sq)) % 2 != 0
        color = light if is_light else dark
        pygame.draw.rect(gs.screen, color, pygame.Rect(BOARD_X + c * SQ_SIZE, BOARD_Y + r * SQ_SIZE, SQ_SIZE, SQ_SIZE))#type: ignore

def draw_board_border():
    frame_rect = pygame.Rect(BOARD_X - 6, BOARD_Y - 6, BOARD_WIDTH + 12, BOARD_WIDTH + 12)

    if gs.selected_bot == 1:
        # --- GASTER: серая, "плывущая" аномальная обводка ---
        t = pygame.time.get_ticks() * 0.001
        for i in range(4):
            phase = t + i * 0.85
            wobble_x = math.sin(phase * 1.3) * (3 + i)
            wobble_y = math.cos(phase * 1.1) * (3 + i)
            alpha = int(55 + 45 * math.sin(phase * 0.9 + i * 1.7))
            alpha = max(15, min(120, alpha))
            width = 2 + (i % 2)

            r = frame_rect.inflate(i * 7, i * 7)
            layer = pygame.Surface((r.width + 20, r.height + 20), pygame.SRCALPHA)
            layer_rect = pygame.Rect(10, 10, r.width, r.height)
            pygame.draw.rect(layer, (*COLOR_LIGHT_GASTER, alpha), layer_rect, width=width, border_radius=10)
            gs.screen.blit(layer, (r.x - 10 + wobble_x, r.y - 10 + wobble_y))#type: ignore

        # тонкая устойчивая базовая линия, чтобы доска не "терялась"
        pygame.draw.rect(gs.screen, (*COLOR_LIGHT_GASTER, 90), frame_rect, width=2, border_radius=8)#type: ignore

    elif gs.selected_bot == 2:
        # --- JDH: золотая обводка в стиле барокко ---
        gold_dark = (120, 88, 15)
        gold = (212, 175, 55)
        gold_light = (255, 226, 140)

        pygame.draw.rect(gs.screen, gold_dark, frame_rect.inflate(8, 8), width=2, border_radius=10)#type: ignore
        pygame.draw.rect(gs.screen, gold, frame_rect.inflate(2, 2), width=5, border_radius=9)#type: ignore
        pygame.draw.rect(gs.screen, gold_light, frame_rect.inflate(-6, -6), width=1, border_radius=6)#type: ignore

        # орнаментальные акценты по углам, в духе барочной лепнины
        corners = [frame_rect.topleft, frame_rect.topright, frame_rect.bottomleft, frame_rect.bottomright]
        for (cx, cy) in corners:
            pygame.draw.circle(gs.screen, gold, (cx, cy), 7)#type: ignore
            pygame.draw.circle(gs.screen, gold_light, (cx, cy), 7, width=1)#type: ignore
            pygame.draw.circle(gs.screen, gold_dark, (cx, cy), 3)#type: ignore

        # маленькие завитки-акценты по центру каждой стороны рамки
        mid_points = [
            (frame_rect.centerx, frame_rect.top),
            (frame_rect.centerx, frame_rect.bottom),
            (frame_rect.left, frame_rect.centery),
            (frame_rect.right, frame_rect.centery),
        ]
        for (mx, my) in mid_points:
            pygame.draw.circle(gs.screen, gold_light, (mx, my), 4)#type: ignore
            pygame.draw.circle(gs.screen, gold_dark, (mx, my), 4, width=1)#type: ignore

    elif gs.selected_bot == 4:
        # Jevil: layered violet frame with small angular corner marks.
        violet_dark = (73, 48, 100)
        violet = (173, 137, 214)
        violet_light = (221, 200, 245)
        pygame.draw.rect(gs.screen, violet_dark, frame_rect.inflate(8, 8), width=2, border_radius=8)  # type: ignore[arg-type]
        pygame.draw.rect(gs.screen, violet, frame_rect.inflate(2, 2), width=4, border_radius=6)  # type: ignore[arg-type]
        pygame.draw.rect(gs.screen, violet_light, frame_rect.inflate(-5, -5), width=1, border_radius=4)  # type: ignore[arg-type]
        for cx, cy in (frame_rect.topleft, frame_rect.topright, frame_rect.bottomleft, frame_rect.bottomright):
            pygame.draw.circle(gs.screen, violet_light, (cx, cy), 4)  # type: ignore[arg-type]
    else:
        # --- Custom Bot: невзрачная статичная обводка, без анимаций и эффектов ---
        pygame.draw.rect(gs.screen, COLOR_BORDER_CLASSIC, frame_rect, width=2, border_radius=4)#type: ignore

def draw_last_move_highlight():
    if gs.board.move_stack:
        last_move = gs.board.peek()
        for sq in [last_move.from_square, last_move.to_square]:
            c, r = get_board_coords(sq)
            surf = pygame.Surface((SQ_SIZE, SQ_SIZE), pygame.SRCALPHA)
            surf.fill((255, 255, 150, 50)) 
            gs.screen.blit(surf, (BOARD_X + c * SQ_SIZE, BOARD_Y + r * SQ_SIZE))#type: ignore

def draw_highlight():
    if gs.selected_square is not None:
        c, r = get_board_coords(gs.selected_square)
        surf = pygame.Surface((SQ_SIZE, SQ_SIZE), pygame.SRCALPHA)
        surf.fill(COLOR_HIGHLIGHT)
        gs.screen.blit(surf, (BOARD_X + c * SQ_SIZE, BOARD_Y + r * SQ_SIZE))#type: ignore

def _piece_surface(piece):
    if gs.selected_bot == 4:
        return gs.JEVIL_PIECE_IMAGES.get(piece.symbol(), gs.PIECE_IMAGES[piece.symbol()])
    return gs.PIECE_IMAGES[piece.symbol()]

def draw_pieces():
    is_check = gs.board.is_check()
    king_sq = gs.board.king(gs.board.turn) if is_check else None

    for sq in chess.SQUARES:
        if (gs.gaster_animating or gs.player_animating) and gs.gaster_anim_move and sq == gs.gaster_anim_move.from_square:
            continue

        piece = gs.board.piece_at(sq)
        if piece:
            c, r = get_board_coords(sq)
            x = BOARD_X + c * SQ_SIZE
            y = BOARD_Y + r * SQ_SIZE

            if is_check and sq == king_sq:
                x += random.randint(-4, 4)
                y += random.randint(-4, 4)
                glitch_surf = pygame.Surface((SQ_SIZE, SQ_SIZE), pygame.SRCALPHA)
                glitch_surf.fill((255, 0, 0, random.randint(40, 120)))
                gs.screen.blit(glitch_surf, (BOARD_X + c * SQ_SIZE, BOARD_Y + r * SQ_SIZE))#type: ignore

            gs.screen.blit(_piece_surface(piece), (x, y))#type: ignore

def draw_move_animation():
    if not (gs.gaster_animating or gs.player_animating) or not gs.gaster_anim_piece: return
    
    t = (1 - math.cos(gs.gaster_anim_progress * math.pi)) / 2
    cur_x = gs.gaster_anim_start_pos[0] + (gs.gaster_anim_end_pos[0] - gs.gaster_anim_start_pos[0]) * t
    cur_y = gs.gaster_anim_start_pos[1] + (gs.gaster_anim_end_pos[1] - gs.gaster_anim_start_pos[1]) * t
    
    gs.screen.blit(_piece_surface(gs.gaster_anim_piece), (cur_x, cur_y))#type: ignore
    
    if gs.gaster_animating and gs.selected_bot == 1 and gs.gaster_anim_hand in gs.GASTER_IMAGES:
        img = gs.GASTER_IMAGES[gs.gaster_anim_hand]
        hand_x = cur_x + SQ_SIZE//2 - img.get_width()//2
        hand_y = cur_y + SQ_SIZE//2 - img.get_height()//2 - 15
        
        ticks = pygame.time.get_ticks()
        float_y = math.sin(ticks * 0.01) * 2
        gs.screen.blit(img, (hand_x, hand_y + float_y))#type: ignore
