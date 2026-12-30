"""Главный цикл приложения. Здесь нет игровой логики/рисования — только маршрутизация событий и состояний."""
import sys
import random
import pygame
import chess
from src.core import game_state as gs
from src.core.settings import *
from src.core.runtime import initialize, load_engines, quit_engines, set_fullscreen

# main_loop.py можно запускать напрямую: runtime должен быть готов до импорта assets/audio.
initialize()
print("[Boot]> Pygame runtime initialized.")

from src.audio.audio import *
from src.audio import assets
assets.initialize_assets()
print("[Boot]> Assets initialized.")
from src.audio.assets import *
from src.chess.geometry import *
from src.characters.dialogue import *
from src.ai.bots import *
from src.core import timed_game
from src.interface import extras
from src.characters.gaster_form import gaster_track_turn
from src.ai.analysis import *
from src.interface.review import *
from src.core.game_actions import *
from src.interface.custom_ui import *
from src.interface.render_board import *
from src.interface.render_top import *
from src.interface.render_characters import *
from src.interface.render_menu import *
from src.core.progress import load_progress, record_finished_game
from src.characters.jevil_battle import start_battle, update_battle, draw_battle, handle_battle_event
load_progress()

print("[Boot]> UI/game modules imported.")

# Engines are started only after all pygame-dependent modules are ready.
load_engines()
print("[Boot]> Chess engines initialized.")

# analysis worker must be running even when main_loop.py is used directly.
if gs.move_stats is None:
    gs.move_stats = make_empty_move_stats()
start_eval_worker()
print("[Boot]> Evaluation worker started.")


def _move_evaluation_pending():
    """Боты не ждут оценку хода: она короткая и идёт своим движком."""
    return False

def run():

    while True:
        dt = gs.clock.tick(FPS)   #type: ignore
        for event in pygame.event.get():
            if event.type == pygame.KEYDOWN:
                alt_enter = event.key == pygame.K_RETURN and bool(event.mod & pygame.KMOD_ALT)
                if event.key == pygame.K_F11 or alt_enter:
                    set_fullscreen()
                    continue

            if event.type == pygame.QUIT:
                quit_engines()
                pygame.quit()
                sys.exit()

            if gs.current_state == STATE_MENU:
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if gs.btn1_rect and gs.btn1_rect.collidepoint(event.pos):
                        gs.current_state = STATE_CATALOG

            elif gs.current_state == STATE_CATALOG:
                if gs.format_pick is not None and event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    gs.format_pick = None

                if gs.show_custom_settings and event.type == pygame.MOUSEWHEEL:
                    # Прокрутка колеса мыши над блоком пресета (сложность/стиль/скорость) -
                    # быстрое переключение пресета без наведения на маленькие стрелки.
                    handle_custom_settings_scroll(event.y, pygame.mouse.get_pos())

                if gs.show_custom_settings and event.type == pygame.KEYDOWN:
                    # Клавиатурные шорткаты для кастомного бота: ←/→ сложность, ↑/↓ стиль.
                    if event.key == pygame.K_RIGHT:
                        apply_difficulty_preset(gs.custom_bot_diff_preset_index + 1)
                    elif event.key == pygame.K_LEFT:
                        apply_difficulty_preset(gs.custom_bot_diff_preset_index - 1)
                    elif event.key == pygame.K_UP:
                        apply_style_preset(gs.custom_bot_style_preset_index + 1)
                    elif event.key == pygame.K_DOWN:
                        apply_style_preset(gs.custom_bot_style_preset_index - 1)
                    elif event.key == pygame.K_RETURN:
                        save_custom_bot_profile()
                        if not gs.bot_vs_bot:
                            load_custom_bot_profile("white")
                        gs.show_custom_settings = False
                        start_new_game(3)

                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if gs.show_custom_settings:
                        # Пока открыто окно настроек кастомного бота - клик идёт только в него,
                        # клики по каталогу за ним игнорируются.
                        was_open = gs.show_custom_settings
                        handle_custom_settings_click(event.pos)
                        if was_open and not gs.show_custom_settings:
                            # Игрок нажал "ИГРАТЬ" - запускаем партию с выбранными настройками.
                            start_new_game(3)
                    else:
                        clicked_bot_id = None
                        if gs.format_pick is not None:
                            clicked_bot_id = timed_game.picker_click(event.pos)
                        else:
                            for bot_id, rect in gs.catalog_rects.items():
                                if rect.collidepoint(event.pos):
                                    gs.format_pick = bot_id   # сначала выбор формата
                                    break

                        if clicked_bot_id == 3:
                            # Для кастомного бота сперва открываем окно настроек,
                            # партия стартует только после нажатия "ИГРАТЬ".
                            gs.selected_bot = 3
                            load_custom_bot_profile("white")
                            gs.show_custom_settings = True
                        elif clicked_bot_id is not None:
                            start_new_game(clicked_bot_id)
            elif gs.current_state == STATE_GAME:
                is_game_ended = timed_game.game_ended()
                if is_game_ended and gs.selected_bot != 4:
                    record_finished_game()

                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if gs.selected_bot == 4 and gs.jevil_exit_rect and gs.jevil_exit_rect.collidepoint(event.pos):
                        # Explicitly leaving the chess match bypasses the boss battle.
                        gs.current_state = STATE_CATALOG
                        gs.selected_bot = None
                        gs.jevil_exit_rect = None
                        gs.current_phrase = ""
                        gs.is_typing = False
                        gs.game_result_text = ""
                        gs.player_resigned = False
                        gs.gaster_turn_state = "IDLE"
                        gs.gaster_animating = False
                        gs.player_animating = False
                        gs.stockfish_autoplay = False
                        gs.jevil_battle_started = False
                        gs.jevil_battle_won = False
                        gs.jevil_chess_checkmated = False
                        continue
                    if is_game_ended:
                        if gs.selected_bot == 4:
                            # Jevil matches open Game Review after the boss battle; the
                            # dedicated transition below starts the battle first.
                            continue
                        gs.current_state = STATE_REVIEW
                        gs.selected_square = None
                        gs.review_scroll_offset = 0
                        # Keep the evaluation bar visible by default in Review,
                        # independently from whether live move evaluation was enabled.
                        gs.review_eval_bar_enabled = True
                        if not gs.review_analysis_started:
                            gs.review_analysis_started = True
                            start_full_game_analysis()
                        continue

                if event.type == pygame.MOUSEWHEEL:
                    mx, my = pygame.mouse.get_pos()
                    if RIGHT_PANEL_X <= mx <= WIN_W:
                        gs.history_scroll_offset -= event.y
                        visible_history = max(1, (BOARD_WIDTH - 112) // 23) if gs.selected_bot == 4 else 12
                        max_scroll = max(0, len(gs.move_history) - visible_history)
                        gs.history_scroll_offset = max(0, min(gs.history_scroll_offset, max_scroll))
                    
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if gs.selected_bot != 4 and not gs.bot_vs_bot and gs.sf_toggle_rect and gs.sf_toggle_rect.collidepoint(event.pos):
                        if gs.board.turn == gs.player_color and not is_game_ended and not gs.player_animating:
                            extras.request_hint()
                    elif gs.selected_bot != 4 and gs.eval_toggle_rect and gs.eval_toggle_rect.collidepoint(event.pos):
                        gs.evaluate_moves = not gs.evaluate_moves
                        if gs.evaluate_moves:
                            queue_current_position_evaluation()
                        else:
                            gs.last_move_classification = {"text": "Eval Disabled", "emoji": "🚫", "color": (150, 150, 150)}
                    elif gs.selected_bot != 4 and gs.resign_rect and gs.resign_rect.collidepoint(event.pos) and not is_game_ended:
                        gs.player_resigned = True
                    elif gs.selected_bot != 4 and gs.back_rect and gs.back_rect.collidepoint(event.pos) and can_take_back():
                        take_back()

                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
                    extras.clear_premove()

                # Пока ходит соперник (или ещё едет ваша фигура) клики ставят премув.
                if (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and not gs.bot_vs_bot
                        and not is_game_ended
                        and (gs.board.turn != gs.player_color or gs.gaster_animating)
                        and BOARD_X <= event.pos[0] < BOARD_X + BOARD_WIDTH
                        and BOARD_Y <= event.pos[1] < BOARD_Y + BOARD_WIDTH):
                    square = get_square_from_mouse(*event.pos)
                    if square is not None:
                        extras.premove_click(square)
                    continue

                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and not gs.bot_vs_bot and gs.board.turn == gs.player_color and not is_game_ended and not gs.player_animating and not gs.gaster_animating and not gs.stockfish_autoplay:
                    mx, my = event.pos
                    if BOARD_X <= mx < BOARD_X + BOARD_WIDTH and BOARD_Y <= my < BOARD_Y + BOARD_WIDTH:
                        sq = get_square_from_mouse(mx, my)
                        if sq is not None:
                            piece = gs.board.piece_at(sq)
                        
                            if gs.selected_square is None:
                                if piece and piece.color == gs.player_color: gs.selected_square = sq
                            else:
                                rank_idx = chess.square_rank(sq)
                                promo = chess.QUEEN if (gs.board.piece_at(gs.selected_square) and gs.board.piece_at(gs.selected_square).piece_type == chess.PAWN and ((gs.player_color == chess.WHITE and rank_idx == 7) or (gs.player_color == chess.BLACK and rank_idx == 0))) else None #type: ignore
                                move = chess.Move(gs.selected_square, sq, promotion=promo)

                                if move in gs.board.legal_moves:
                                    finish_player_move(move)
                                    gs.selected_square = None
                                else:
                                    gs.selected_square = sq if piece and piece.color == gs.player_color else None

            elif gs.current_state == STATE_JEVIL_BATTLE:
                handle_battle_event(event)

            elif gs.current_state == STATE_REVIEW:
                if event.type == pygame.MOUSEWHEEL:
                    raw_mx, raw_my = pygame.mouse.get_pos()
                    content_my = raw_my + gs.review_scroll_offset
                    if gs.review_history_rect and gs.review_history_rect.collidepoint(raw_mx, content_my):
                        gs.review_history_scroll -= event.y
                        gs.review_history_scroll = max(0, gs.review_history_scroll)
                    else:
                        gs.review_scroll_offset -= event.y * 60
                        max_scroll = max(0, REVIEW_CONTENT_H - WIN_H)
                        gs.review_scroll_offset = max(0, min(gs.review_scroll_offset, max_scroll))

                if event.type == pygame.KEYDOWN and gs.review_analysis_done:
                    if event.key in (pygame.K_LEFT, pygame.K_a):
                        set_review_ply(gs.review_ply_index - 1)
                    elif event.key in (pygame.K_RIGHT, pygame.K_d):
                        set_review_ply(gs.review_ply_index + 1)
                    elif event.key == pygame.K_HOME:
                        set_review_ply(0)
                    elif event.key == pygame.K_END:
                        set_review_ply(len(gs.full_move_records))

                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    click_pos = (event.pos[0], event.pos[1] + gs.review_scroll_offset)
                    if gs.review_analysis_done and gs.review_eval_toggle_rect and gs.review_eval_toggle_rect.collidepoint(click_pos):
                        gs.review_eval_bar_enabled = not gs.review_eval_bar_enabled
                    elif gs.review_analysis_done and gs.review_continue_rect and gs.review_continue_rect.collidepoint(click_pos):
                        gs.current_state = STATE_CATALOG
                        gs.game_result_text = ""
                        gs.selected_bot = None
                        gs.player_resigned = False
                        gs.review_scroll_offset = 0
                    elif gs.review_analysis_done and gs.review_prev_rect and gs.review_prev_rect.collidepoint(click_pos):
                        set_review_ply(gs.review_ply_index - 1)
                    elif gs.review_analysis_done and gs.review_next_rect and gs.review_next_rect.collidepoint(click_pos):
                        set_review_ply(gs.review_ply_index + 1)
                    elif gs.review_analysis_done:
                        for row_rect, ply_idx in gs.review_history_row_rects:
                            if row_rect.collidepoint(click_pos):
                                set_review_ply(ply_idx)
                                break

        if gs.current_state == STATE_GAME:
            timed_game.update_clock()
            if (gs.board.turn == gs.player_color and not gs.bot_vs_bot and not timed_game.game_ended()
                    and not gs.player_animating and not gs.gaster_animating):
                premove = extras.take_premove()
                if premove is not None:
                    gs.selected_square = None
                    finish_player_move(premove)

        # Any completed Jevil chess game flows directly into the battle, even if
        # Jevil won the chess game. Only the explicit Exit Match button skips it.
        if (gs.current_state == STATE_GAME and gs.selected_bot == 4
                and (timed_game.game_ended())
                and not gs.jevil_battle_started):
            record_finished_game()
            outcome = gs.board.outcome(claim_draw=True)
            # Jevil matches transition straight into the boss fight before the
            # normal game-over renderer runs, so persist the chess result here for
            # the Game Review screen shown after the battle.
            if timed_game.flagged():
                won = timed_game.winner_on_time()
                gs.game_result_text = "DRAW" if won is None else ("YOU WIN" if won == gs.player_color else "YOU LOST")
            elif gs.player_resigned:
                gs.game_result_text = "YOU RESIGNED"
            elif outcome is not None and outcome.winner is None:
                gs.game_result_text = "DRAW"
            elif outcome is not None and outcome.winner == gs.player_color:
                gs.game_result_text = "YOU WIN"
            else:
                gs.game_result_text = "YOU LOST"
            gs.jevil_chess_checkmated = bool(
                not gs.player_resigned and gs.board.is_checkmate() and outcome is not None
                and outcome.winner == gs.player_color
            )
            start_battle()
            gs.current_state = STATE_JEVIL_BATTLE

        if gs.current_state == STATE_MENU:
            play_screen_music("menu")
            gs.btn1_rect = draw_menu()
        elif gs.current_state == STATE_CATALOG:
            play_screen_music("catalog")
            gs.catalog_rects = draw_catalog()
            if gs.show_custom_settings:
                draw_custom_settings(gs.screen, custom_settings_font)
            timed_game.draw_format_picker()
        elif gs.current_state == STATE_GAME:
            if gs.bot_vs_bot:
                play_screen_music("versus", volume=BOT_THEME_MUSIC_VOLUME)
            elif gs.selected_bot == 1:
                play_screen_music("gaster", volume=BOT_THEME_MUSIC_VOLUME)
            elif gs.selected_bot == 2:
                play_screen_music("jdh", volume=BOT_THEME_MUSIC_VOLUME)
            elif gs.selected_bot == 5:
                play_screen_music("selels", volume=BOT_THEME_MUSIC_VOLUME)
            elif gs.selected_bot == 4:
                play_screen_music("jevil", volume=BOT_THEME_MUSIC_VOLUME)
            else:
                play_screen_music("custom", volume=BOT_THEME_MUSIC_VOLUME)
            is_game_ended = timed_game.game_ended()
            gs.screen.fill(COLOR_MENU_BG)#type: ignore
            update_dialogue(dt)
            draw_top_panel()
        
            draw_gaster_behind_board()
            draw_jdh_behind_board()
            draw_ai_behind_board()
            draw_selels_behind_board()
            draw_jevil_behind_board()
            if gs.evaluate_moves and gs.selected_bot != 4:
                draw_eval_bar()
            draw_board()
            draw_board_border()
            draw_last_move_highlight()
            draw_highlight()
            extras.draw_premove()
            draw_pieces()
            extras.draw_coordinates()
            draw_move_animation()
            extras.draw_hint()
            extras.draw_material()
            draw_right_panel()

            if gs.player_animating:
                gs.gaster_anim_progress += dt * 0.004
                if gs.gaster_anim_progress >= 1.0:
                    gs.gaster_anim_progress = 1.0
                    gs.player_animating = False
                
                    san_move = gs.board.san(gs.gaster_anim_move) # type: ignore
                    is_cap = gs.board.is_capture(gs.gaster_anim_move) # type: ignore
                    color_str = "White" if gs.board.turn == chess.WHITE else "Black"
                    fen_before = gs.board.fen()  # позиция ДО хода — нужна для корректной оценки

                    gs.board.push(gs.gaster_anim_move) # type: ignore
                    gs.move_history.append(f"You ({color_str}): {san_move}")
                    gs.history_scroll_offset = max(0, len(gs.move_history) - 12)
                
                    if gs.board.is_check() and gs.SOUNDS["check"]: gs.SOUNDS["check"].play()
                    elif is_cap and gs.SOUNDS["capture"]: gs.SOUNDS["capture"].play()
                    elif gs.SOUNDS["move"]: gs.SOUNDS["move"].play()
                
                    if gs.selected_bot != 4 and gs.evaluate_moves:
                        gs.eval_task_queue.append({
                            "kind": "move",
                            "fen_before": fen_before,
                            "root_fen": gs.board.root().fen(),
                            "moves_before_uci": [move.uci() for move in gs.board.move_stack[:-1]],
                            "move": gs.gaster_anim_move,
                            "san": san_move,
                            "color": not gs.board.turn,
                            "ply_count": len(gs.move_history),
                            "session_id": gs.game_session_id,
                            "eval_generation": gs.live_eval_generation,
                        })
                        # Put a quick current-position preview ahead of the
                        # slower played-move classification.  The worker skips
                        # deep refinement while that classification is queued.
                        queue_current_position_evaluation()
                
                    if gs.selected_bot in (1, 2, 3, 4, 5) and not is_game_ended:
                        gs.gaster_turn_state = "THINKING"

            elif gs.bot_vs_bot and not is_game_ended and not gs.player_animating:
                # Оба цвета управляются ИИ: профиль и движок выбираются отдельно
                # перед каждым ходом, а затем ход проходит через общую анимацию.
                if gs.gaster_turn_state in ("IDLE", "THINKING"):
                    side_key = "white" if gs.board.turn == chess.WHITE else "black"
                    bot_id = gs.bot_vs_bot_bots.get(side_key, 3)
                    prepare_bot_vs_bot_persona(bot_id, gs.board.turn)
                    gs.gaster_state_timer = 0.0
                    gs.gaster_turn_state = "MOVE_CALC"

                elif gs.gaster_turn_state == "MOVE_CALC":
                    gs.gaster_move_thread = start_gaster_move_thread()
                    gs.gaster_turn_state = "MOVE_WAIT"

                elif gs.gaster_turn_state == "MOVE_WAIT":
                    if gs.gaster_move_thread is not None and not gs.gaster_move_thread.is_alive():
                        bot_move = move_result.get("move")
                        finish_bot_move(bot_move)
                        gs.gaster_turn_state = "ANIMATING" if gs.gaster_animating else "IDLE"

                elif gs.gaster_turn_state == "ANIMATING":
                    if gs.gaster_animating:
                        gs.gaster_anim_progress += dt * 0.004
                        if gs.gaster_anim_progress >= 1.0:
                            gs.gaster_anim_progress = 1.0
                            gs.gaster_animating = False
                            moved = gs.gaster_anim_move
                            apply_bot_move(moved)
                            gs.gaster_turn_state = "IDLE"

            elif timed_game.active() and gs.board.turn != gs.player_color and not is_game_ended and not gs.player_animating:
                timed_game.update_bot(dt)

            elif gs.selected_bot == 1 and gs.board.turn != gs.player_color and not is_game_ended and not gs.player_animating:
            
                bot_relative_eval = gs.current_eval if gs.player_color == chess.BLACK else -gs.current_eval

                if gs.gaster_turn_state == "THINKING":
                    if _move_evaluation_pending():
                        pass  # Ждем пока закончится оценка хода игрока
                    else:
                        gs.gaster_state_timer = 0.0

                        if gaster_track_turn(-bot_relative_eval):
                            gs.gaster_turn_state = "SPEAKING"
                        else:
                            if not gs.gaster_true_form_active:
                                prepare_character_persona(1)

                            if gs.gaster_move_counter % GASTER_SPEECH_EVERY == 0:
                                gs.gaster_think_thread = start_gaster_think_thread()
                                gs.gaster_turn_state = "THINKING_WAIT"
                            else:
                                gs.gaster_turn_state = "MOVE_CALC"

                elif gs.gaster_turn_state == "THINKING_WAIT":
                    gs.gaster_state_timer += dt
                    if not gs.gaster_think_thread.is_alive(): #type: ignore
                        phrase = think_result.get("phrase") 
                        if not phrase:
                            phrase = random.choice(gaster_good_phrases if bot_relative_eval >= 0 else gaster_bad_phrases)
                        trigger_dialogue(phrase)
                        gs.gaster_turn_state = "SPEAKING"
                    elif gs.gaster_state_timer >= GASTER_STATE_TIMEOUT:
                        trigger_dialogue(random.choice(gaster_good_phrases if bot_relative_eval >= 0 else gaster_bad_phrases))
                        gs.gaster_turn_state = "SPEAKING"

                elif gs.gaster_turn_state == "SPEAKING":
                    if not gs.is_typing: gs.gaster_turn_state = "MOVE_CALC"

                elif gs.gaster_turn_state == "MOVE_CALC":
                    gs.gaster_state_timer = 0.0
                    gs.gaster_move_thread = start_gaster_move_thread()
                    gs.gaster_turn_state = "MOVE_WAIT"

                elif gs.gaster_turn_state == "MOVE_WAIT":
                    if not gs.gaster_move_thread.is_alive(): #type: ignore
                        bot_move = move_result.get("move")
                        finish_bot_move(bot_move)
                        gs.gaster_turn_state = "ANIMATING" if gs.gaster_animating else "IDLE"

                elif gs.gaster_turn_state == "ANIMATING":
                    if gs.gaster_animating:
                        gs.gaster_anim_progress += dt * 0.004
                        if gs.gaster_anim_progress >= 1.0:
                            gs.gaster_anim_progress = 1.0
                            gs.gaster_animating = False
                            moved = gs.gaster_anim_move
                            apply_bot_move(moved)
                            gs.gaster_turn_state = "IDLE"

            elif gs.selected_bot == 2 and gs.board.turn != gs.player_color and not is_game_ended and not gs.player_animating:

                jdh_relative_eval = gs.current_eval if gs.player_color == chess.BLACK else -gs.current_eval

                if gs.gaster_turn_state == "THINKING":
                    if _move_evaluation_pending():
                        pass  # Ждем пока закончится оценка хода игрока
                    else:
                        gs.gaster_state_timer = 0.0
                        gs.jdh_move_counter += 1
                        prepare_character_persona(2)

                        if gs.jdh_move_counter % JDH_SPEECH_EVERY == 0:
                            is_good = jdh_relative_eval >= 0
                            phrase = random.choice(jdh_good_phrases if is_good else jdh_bad_phrases)
                            trigger_dialogue(phrase, speaker="jdh", phrase_kind="good" if is_good else "bad")
                            gs.gaster_turn_state = "SPEAKING"
                        else:
                            gs.gaster_turn_state = "MOVE_CALC"

                elif gs.gaster_turn_state == "SPEAKING":
                    if not gs.is_typing: gs.gaster_turn_state = "MOVE_CALC"

                elif gs.gaster_turn_state == "MOVE_CALC":
                    gs.gaster_state_timer = 0.0
                    gs.gaster_move_thread = start_gaster_move_thread()
                    gs.gaster_turn_state = "MOVE_WAIT"

                elif gs.gaster_turn_state == "MOVE_WAIT":
                    if not gs.gaster_move_thread.is_alive(): #type: ignore
                        bot_move = move_result.get("move")
                        finish_bot_move(bot_move)
                        gs.gaster_turn_state = "ANIMATING" if gs.gaster_animating else "IDLE"

                elif gs.gaster_turn_state == "ANIMATING":
                    if gs.gaster_animating:
                        gs.gaster_anim_progress += dt * 0.004
                        if gs.gaster_anim_progress >= 1.0:
                            gs.gaster_anim_progress = 1.0
                            gs.gaster_animating = False
                            moved = gs.gaster_anim_move
                            apply_bot_move(moved)
                            gs.gaster_turn_state = "IDLE"

            elif gs.selected_bot == 3 and gs.board.turn != gs.player_color and not is_game_ended and not gs.player_animating:

                if gs.gaster_turn_state == "THINKING":
                    if _move_evaluation_pending():
                        pass  # Ждем пока закончится оценка хода игрока
                    else:
                        gs.gaster_state_timer = 0.0
                        prepare_custom_bot_persona()
                        gs.gaster_turn_state = "MOVE_CALC"

                elif gs.gaster_turn_state == "MOVE_CALC":
                    gs.gaster_state_timer = 0.0
                    gs.gaster_move_thread = start_gaster_move_thread()
                    gs.gaster_turn_state = "MOVE_WAIT"

                elif gs.gaster_turn_state == "MOVE_WAIT":
                    if not gs.gaster_move_thread.is_alive(): #type: ignore
                        bot_move = move_result.get("move")
                        finish_bot_move(bot_move)
                        gs.gaster_turn_state = "ANIMATING" if gs.gaster_animating else "IDLE"

                elif gs.gaster_turn_state == "ANIMATING":
                    if gs.gaster_animating:
                        gs.gaster_anim_progress += dt * 0.004
                        if gs.gaster_anim_progress >= 1.0:
                            gs.gaster_anim_progress = 1.0
                            gs.gaster_animating = False
                            moved = gs.gaster_anim_move
                            apply_bot_move(moved)
                            gs.gaster_turn_state = "IDLE"

            elif gs.selected_bot == 5 and gs.board.turn != gs.player_color and not is_game_ended and not gs.player_animating:
                if gs.gaster_turn_state == "THINKING":
                    gs.gaster_state_timer = 0.0
                    gs.gaster_turn_state = "MOVE_CALC"
                elif gs.gaster_turn_state == "MOVE_CALC":
                    gs.gaster_move_thread = start_selels_move_thread()
                    gs.gaster_turn_state = "MOVE_WAIT"
                elif gs.gaster_turn_state == "MOVE_WAIT":
                    if gs.gaster_move_thread is not None and not gs.gaster_move_thread.is_alive():
                        bot_move = move_result.get("move")
                        finish_bot_move(bot_move)
                        gs.gaster_turn_state = "ANIMATING" if gs.gaster_animating else "IDLE"
                elif gs.gaster_turn_state == "ANIMATING":
                    if gs.gaster_animating:
                        gs.gaster_anim_progress += dt * 0.004
                        if gs.gaster_anim_progress >= 1.0:
                            gs.gaster_anim_progress = 1.0
                            gs.gaster_animating = False
                            moved = gs.gaster_anim_move
                            apply_bot_move(moved)
                            gs.gaster_turn_state = "IDLE"

            elif gs.selected_bot == 4 and gs.board.turn != gs.player_color and not is_game_ended and not gs.player_animating:
                if gs.gaster_turn_state == "THINKING":
                    gs.gaster_state_timer = 0.0
                    gs.gaster_turn_state = "MOVE_CALC"
                elif gs.gaster_turn_state == "MOVE_CALC":
                    gs.gaster_move_thread = start_jevil_move_thread()
                    gs.gaster_turn_state = "MOVE_WAIT"
                elif gs.gaster_turn_state == "MOVE_WAIT":
                    if gs.gaster_move_thread is not None and not gs.gaster_move_thread.is_alive():
                        bot_move = move_result.get("move")
                        finish_bot_move(bot_move)
                        gs.gaster_turn_state = "ANIMATING" if gs.gaster_animating else "IDLE"
                elif gs.gaster_turn_state == "ANIMATING":
                    if gs.gaster_animating:
                        gs.gaster_anim_progress += dt * 0.004
                        if gs.gaster_anim_progress >= 1.0:
                            gs.gaster_anim_progress = 1.0
                            gs.gaster_animating = False
                            moved = gs.gaster_anim_move
                            apply_bot_move(moved)
                            gs.gaster_turn_state = "IDLE"

            elif gs.selected_bot not in (1, 2, 3, 4, 5) and gs.board.turn != gs.player_color and not is_game_ended:
                make_bot_move()

            elif gs.stockfish_autoplay and gs.board.turn == gs.player_color and not is_game_ended and not gs.player_animating and not gs.gaster_animating:
                if gs.player_auto_state == "IDLE":
                    gs.player_auto_thread = start_player_autoplay_thread()
                    gs.player_auto_state = "THINKING"
                elif gs.player_auto_state == "THINKING":
                    if not gs.player_auto_thread.is_alive(): #type: ignore
                        auto_move = gs.player_auto_result.get("move")
                        if auto_move and auto_move in gs.board.legal_moves:
                            finish_player_move(auto_move)
                        gs.player_auto_state = "IDLE"

            timed_game.draw_clocks()

            if is_game_ended:
                if not gs.game_result_text:
                    if timed_game.flagged():
                        won = timed_game.winner_on_time()
                        gs.game_result_text = "DRAW" if won is None else ("WIN ON TIME" if won == gs.player_color else "TIME OUT")
                        gs.game_result_color = (175, 175, 185) if won is None else ((95, 235, 125) if won == gs.player_color else (235, 85, 85))
                        gs.game_result_sub_color = tuple(c // 2 for c in gs.game_result_color)
                    elif gs.bot_vs_bot and gs.player_resigned:
                        gs.game_result_text = "MATCH STOPPED"
                        gs.game_result_color = (190, 190, 205)
                        gs.game_result_sub_color = (65, 65, 80)
                    elif gs.player_resigned:
                        gs.game_result_text = "YOU RESIGNED"
                        gs.game_result_color = (235, 85, 85)
                        gs.game_result_sub_color = (115, 35, 35)
                    else:
                        res = gs.board.result()
                        if gs.bot_vs_bot and res == "1-0":
                            white_id = gs.bot_vs_bot_bots.get("white", 3)
                            gs.game_result_text = f"{BOT_NAMES.get(white_id, 'WHITE')} WINS"
                            gs.game_result_color = (235, 210, 125)
                            gs.game_result_sub_color = (105, 80, 30)
                        elif gs.bot_vs_bot and res == "0-1":
                            black_id = gs.bot_vs_bot_bots.get("black", 1)
                            gs.game_result_text = f"{BOT_NAMES.get(black_id, 'BLACK')} WINS"
                            gs.game_result_color = (235, 125, 125)
                            gs.game_result_sub_color = (105, 35, 35)
                        elif res == "1/2-1/2":
                            gs.game_result_text = "DRAW"
                            gs.game_result_color = (175, 175, 185)
                            gs.game_result_sub_color = (85, 85, 95)
                        elif (res == "1-0" and gs.player_color == chess.WHITE) or (res == "0-1" and gs.player_color == chess.BLACK):
                            gs.game_result_text = "YOU WIN"
                            gs.game_result_color = (95, 235, 125)
                            gs.game_result_sub_color = (35, 110, 55)
                        else:
                            gs.game_result_text = "YOU LOST"
                            gs.game_result_color = (235, 85, 85)
                            gs.game_result_sub_color = (115, 35, 35)
                    gs.game_over_particles.clear()


                overlay = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
                overlay.fill((gs.game_result_sub_color[0] // 2, gs.game_result_sub_color[1] // 2, gs.game_result_sub_color[2] // 2, 150))
                gs.screen.blit(overlay, (0, 0))#type: ignore

                if random.random() < 0.35:
                    x = random.randint(WIN_W // 2 - 260, WIN_W // 2 + 260)
                    rad = random.randint(2, 4)
                    if gs.game_result_text in ["YOU LOST", "YOU RESIGNED"]:
                        y = WIN_H // 2 - 130
                        vx = random.uniform(-0.3, 0.3)
                        vy = random.uniform(0.4, 1.3)
                    else:
                        y = WIN_H // 2 + 150
                        vx = random.uniform(-0.3, 0.3)
                        vy = -random.uniform(0.4, 1.3)
                    gs.game_over_particles.append([x, y, vx, vy, rad])

                for p in gs.game_over_particles[:]:
                    p[0] += p[2]
                    p[1] += p[3]
                    if p[1] < -20 or p[1] > WIN_H + 20:
                        gs.game_over_particles.remove(p)
                    else:
                        pygame.draw.circle(gs.screen, gs.game_result_sub_color, (int(p[0]), int(p[1])), p[4])#type: ignore
                        pygame.draw.circle(gs.screen, gs.game_result_color, (int(p[0]), int(p[1])), max(1, p[4] - 1))#type: ignore

                panel_w, panel_h = 480, 220
                panel_rect = pygame.Rect(WIN_W // 2 - panel_w // 2, WIN_H // 2 - panel_h // 2, panel_w, panel_h)
                panel_surf = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
                pygame.draw.rect(panel_surf, (18, 18, 22, 235), panel_surf.get_rect(), border_radius=14)
                pygame.draw.rect(panel_surf, gs.game_result_color, panel_surf.get_rect(), width=2, border_radius=14)
                gs.screen.blit(panel_surf, panel_rect.topleft)#type: ignore

                text_surf = FONT_GAMEOVER_TITLE.render(gs.game_result_text, True, gs.game_result_color)
                gs.screen.blit(text_surf, (WIN_W // 2 - text_surf.get_width() // 2, panel_rect.y + 48))#type: ignore

                pygame.draw.line(gs.screen, gs.game_result_sub_color,#type: ignore
                                  (panel_rect.x + 60, panel_rect.y + 118),
                                  (panel_rect.x + panel_w - 60, panel_rect.y + 118), 1)

                ret_surf = FONT_GAMEOVER_SUB.render("Click LMB to view Game Review", True, (205, 205, 215))
                gs.screen.blit(ret_surf, (WIN_W // 2 - ret_surf.get_width() // 2, panel_rect.y + 142))#type: ignore

        elif gs.current_state == STATE_REVIEW:
            play_screen_music("review")
            update_review_animation(dt)
            draw_game_review()
        elif gs.current_state == STATE_JEVIL_BATTLE:
            play_screen_music("jevil_battle")
            update_battle(dt)
            draw_battle()

        pygame.display.flip()

if __name__ == "__main__":
    try:
        run()
    finally:
        quit_engines()
        pygame.quit()
