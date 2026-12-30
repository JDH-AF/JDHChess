"""Изменение состояния партии: ходы, отмена, новая игра."""
import random
import chess
from src.core import game_state as gs
from src.core.settings import *
from src.chess.geometry import get_board_coords
from src.characters.dialogue import (trigger_dialogue, speak_jevil, trigger_jevil_laugh,
                      react_selels_after_move, SELELS_OPENING_PHRASES, JEVIL_PLACEHOLDER_PHRASES)
from src.interface.review import make_empty_move_stats
def apply_bot_move(move):
    san_move = gs.board.san(move)
    is_capture = gs.board.is_capture(move)
    moving_color = gs.board.turn
    color_str = "White" if moving_color == chess.WHITE else "Black"
    if gs.bot_vs_bot:
        side_key = "white" if moving_color == chess.WHITE else "black"
        bot_id = gs.bot_vs_bot_bots.get(side_key, 3)
    else:
        bot_id = gs.selected_bot
    gs.board.push(move)

    bot_name = "Bot"
    if bot_id == 1:
        bot_name = "Gaster"
    elif bot_id == 2:
        bot_name = "JDH"
    elif bot_id == 3:
        side_label = " White" if moving_color == chess.WHITE else " Black"
        bot_name = f"Custom Bot{side_label}" if gs.bot_vs_bot else "Custom Bot"
    elif bot_id == 4:
        bot_name = "Jevil"
        gs.jevil_move_counter += 1
        # Laugh changes the face; a speech line intentionally leaves it unchanged.
        if gs.jevil_move_counter % JEVIL_LAUGH_EVERY == 0:
            trigger_jevil_laugh()
        elif gs.jevil_move_counter % JEVIL_SPEECH_EVERY == 0:
            speak_jevil(random.choice(JEVIL_PLACEHOLDER_PHRASES))
    elif bot_id == 5:
        bot_name = "Selels"
        react_selels_after_move(bot_color=moving_color)
    gs.move_history.append(f"{bot_name} ({color_str}): {san_move}")
    gs.history_scroll_offset = max(0, len(gs.move_history) - 12)

    # Refresh the live Evaluation Bar for the resulting position.  This is a
    # cheap preview first; the worker deepens it only while the board stays put.
    if gs.evaluate_moves and gs.selected_bot != 4:
        try:
            from src.ai.analysis import queue_current_position_evaluation
            queue_current_position_evaluation()
        except Exception as eval_exc:
            print(f"[MoveEval]> Не удалось запросить оценку после хода бота: {eval_exc}")
    
    if gs.board.is_check() and gs.SOUNDS["check"]: gs.SOUNDS["check"].play()
    elif is_capture and gs.SOUNDS["capture"]: gs.SOUNDS["capture"].play()
    elif gs.SOUNDS["move"]: gs.SOUNDS["move"].play()

def finish_bot_move(move):
    """Prepare a bot move animation, recovering explicitly if a worker failed."""
    if gs.board.is_game_over():
        return
    if move is None or move not in gs.board.legal_moves:
        legal = list(gs.board.legal_moves)
        if not legal:
            return
        reason = "no move returned" if move is None else f"illegal move returned: {move}"
        print(f"[Bot Recovery]> {reason}; using the first legal move {legal[0].uci()}.")
        move = legal[0]

    if move:
        gs.gaster_anim_move = move
        gs.gaster_anim_piece = gs.board.piece_at(move.from_square)
        gs.gaster_anim_progress = 0.0
        gs.gaster_animating = True
        
        start_c, start_r = get_board_coords(move.from_square)
        end_c, end_r = get_board_coords(move.to_square)
        
        gs.gaster_anim_start_pos = (BOARD_X + start_c * SQ_SIZE, BOARD_Y + start_r * SQ_SIZE)
        gs.gaster_anim_end_pos = (BOARD_X + end_c * SQ_SIZE, BOARD_Y + end_r * SQ_SIZE)
        
        if start_c < 4:
            gs.gaster_anim_hand = "handL"
        else:
            gs.gaster_anim_hand = "handR"

def finish_player_move(move):
    
    if move:
        gs.gaster_anim_move = move
        gs.gaster_anim_piece = gs.board.piece_at(move.from_square)
        gs.gaster_anim_progress = 0.0
        gs.player_animating = True
        
        start_c, start_r = get_board_coords(move.from_square)
        end_c, end_r = get_board_coords(move.to_square)
        
        gs.gaster_anim_start_pos = (BOARD_X + start_c * SQ_SIZE, BOARD_Y + start_r * SQ_SIZE)
        gs.gaster_anim_end_pos = (BOARD_X + end_c * SQ_SIZE, BOARD_Y + end_r * SQ_SIZE)

def can_take_back():
    if (
        not gs.board.move_stack
        or not gs.move_history
        or gs.player_animating
        or gs.gaster_animating
        or gs.board.is_game_over()
        or gs.player_resigned
        or gs.match_clock is not None   # в партиях с часами ходы не возвращают
        or gs.gaster_turn_state != "IDLE"
        or gs.player_auto_state != "IDLE"
    ):
        return False

    # Кнопка доступна после завершённого "раунда":
    # белый игрок: соперник уже ответил, чёрный игрок: свой ход ещё не получил ответа.
    last_was_player = gs.move_history[-1].startswith("You (")
    has_player_move = any(item.startswith("You (") for item in gs.move_history)
    if not has_player_move:
        return False

    if gs.board.turn == gs.player_color:
        return not last_was_player
    return last_was_player


def take_back():
    if not can_take_back():
        return
    gs.premove = gs.premove_from = gs.hint_move = gs.hint_fen = None

    # Удаляем последний ход игрока и связанный с ним ответ бота.
    # Это одинаково работает для WHITE и BLACK.
    last_was_player = gs.move_history[-1].startswith("You (")

    if last_was_player:
        gs.board.pop()
        gs.move_history.pop()
        if gs.move_history and gs.board.move_stack:
            gs.board.pop()
            gs.move_history.pop()
    else:
        # Сначала ответ бота, затем ход игрока.
        gs.board.pop()
        gs.move_history.pop()
        if gs.move_history and gs.board.move_stack:
            gs.board.pop()
            gs.move_history.pop()

    gs.selected_square = None
    gs.player_resigned = False
    gs.game_result_text = ""
    gs.selels_result_state = None
    gs.selels_mouth = "mouth_neutral"
    gs.selels_laugh_until = 0
    gs.game_over_particles.clear()

    gs.history_scroll_offset = max(0, len(gs.move_history) - 12)

    gs.live_eval_generation += 1
    gs.eval_task_queue.clear()
    gs.is_evaluating = False
    gs.current_eval = 0.0
    gs.current_eval_wp = 50.0
    gs.current_eval_mate_sign = None
    gs.last_move_classification = {"text": "Waiting the move...", "emoji": "", "color": (180, 180, 180)}

    gs.gaster_turn_state = "IDLE" if gs.board.turn == gs.player_color else "THINKING"
    if gs.evaluate_moves and gs.selected_bot != 4:
        try:
            from src.ai.analysis import queue_current_position_evaluation
            queue_current_position_evaluation()
        except Exception as eval_exc:
            print(f"[MoveEval]> Не удалось запросить оценку после отмены хода: {eval_exc}")


def start_new_game(bot_id):
    gs.game_session_id += 1
    gs.stockfish_autoplay = False
    gs.game_sf_auto_used = False
    gs.jevil_exit_rect = None

    # Режим Bot vs Bot включается только через настройки Custom Bot.
    # Выбор Gaster/JDH в обычном каталоге всегда возвращает игру с человеком.
    if bot_id != 3:
        gs.bot_vs_bot = False
    else:
        # На всякий случай сохраняем профиль, который был открыт в редакторе.
        from src.ai.bots import save_custom_bot_profile
        save_custom_bot_profile()

    gs.engine = gs.engine_stockfish if gs.engine_stockfish else gs.engine_reckless

    gs.selected_bot = 3 if gs.bot_vs_bot else bot_id
    if gs.selected_bot == 4:
        # Jevil's match does not expose the live evaluation/autoplay controls.
        gs.evaluate_moves = False
        gs.sf_toggle_rect = None
        gs.eval_toggle_rect = None
        gs.back_rect = None
        gs.resign_rect = None
        gs.jevil_move_counter = 0
        gs.jevil_face_until = 0
        gs.jevil_laugh_sequence_start = -10000
        gs.jevil_special_audio_until = 0
        gs.jevil_voice_resume_after = 0
        gs.jevil_chess_checkmated = False
        gs.jevil_battle_started = False
        gs.jevil_battle_won = False
        gs.jevil_full_defeated = False
    gs.active_match_bot_id = None
    gs.bot_vs_bot_personas.clear()
    gs.current_bot_style = {1: "gaster", 2: "jdh", 5: "selels"}.get(gs.selected_bot)
    gs.current_bot_persona = None
    gs.live_eval_generation += 1
    gs.selels_move_counter = 0
    gs.selels_result_state = None
    gs.selels_mouth = "mouth_neutral"
    gs.selels_laugh_until = 0
    gs.selels_talk_timer = 0.0
    gs.selels_talk_frame = 0
    from src.core import timed_game
    gs.board.reset()
    gs.move_history.clear()
    gs.history_scroll_offset = 0

    gs.game_result_text = ""
    gs.player_resigned = False
    gs.current_phrase = ""
    gs.is_typing = False
    gs.gaster_char_count = 0
    gs.gaster_positions = []

    # В матче ботов мы держим вид доски со стороны Белых и не ждём кликов игрока.
    gs.player_color = chess.WHITE if gs.bot_vs_bot else random.choice([chess.WHITE, chess.BLACK])
    timed_game.new_game()
    gs.premove = gs.premove_from = gs.hint_move = gs.hint_fen = None
    if gs.match_clock is not None:
        gs.stockfish_autoplay = False

    gs.last_move_classification = {"text": "Waiting the move...", "emoji": "", "color": (180, 180, 180)}
    gs.current_eval = 0.0
    gs.current_eval_wp = 50.0
    gs.current_eval_mate_sign = None
    gs.eval_task_queue.clear()
    gs.is_evaluating = False

    gs.user_advantage_streak = 0
    gs.equal_position_streak = 0
    gs.gaster_true_form_active = False
    gs.gaster_move_counter = 0
    gs.jdh_move_counter = 0
    gs.game_over_particles.clear()
    gs.move_stats = make_empty_move_stats()
    gs.full_move_records = []
    gs.review_history_scroll = 0
    gs.review_analysis_started = False
    gs.review_analysis_done = False
    gs.review_analysis_refining = False
    gs.review_analysis_phase = "Idle"
    gs.review_analysis_gen += 1   # обесцениваем результат любого ещё бегущего потока анализа предыдущей партии
    gs.review_analysis_progress = (0, 0)
    gs.review_analysis_active_moves = {}
    gs.review_continue_rect = None
    gs.review_ply_index = 0
    gs.review_prev_rect = None
    gs.review_next_rect = None
    gs.review_history_row_rects = []
    gs.review_animating = False
    gs.review_anim_progress = 0.0
    gs.review_arrows_wait = False

    gs.gaster_animating = False
    gs.player_animating = False
    gs.player_auto_state = "IDLE"

    gs.gaster_turn_state = "THINKING" if (gs.bot_vs_bot or gs.player_color == chess.BLACK) else "IDLE"
    gs.show_custom_settings = False
    gs.current_state = STATE_GAME

    if not gs.bot_vs_bot:
        side_str = "WHITE" if gs.player_color == chess.WHITE else "BLACK"
        if gs.selected_bot == 1:
            trigger_dialogue(f"YOU PLAY {side_str}. LET US BEGIN.")
        elif gs.selected_bot == 2:
            trigger_dialogue(f"You`re playing {side_str}. Let`s start crushing defeat~", speaker="jdh")
        elif gs.selected_bot == 4:
            speak_jevil(random.choice(JEVIL_PLACEHOLDER_PHRASES))
        elif gs.selected_bot == 5:
            trigger_dialogue(random.choice(SELELS_OPENING_PHRASES), speaker="selels")

    if gs.evaluate_moves and gs.selected_bot != 4:
        # Keep the live eval bar populated at the initial position too.
        try:
            from src.ai.analysis import queue_current_position_evaluation
            queue_current_position_evaluation()
        except Exception as eval_exc:
            print(f"[MoveEval]> Не удалось запросить стартовую оценку: {eval_exc}")
