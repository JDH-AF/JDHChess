# === game_state.py ===
from collections import deque

import chess


screen = None
clock = None
engine_lock = None        # threading.Lock() — создаётся в точке входа

# --- Движки ---
engine_stockfish = None
engine_reckless = None
engine = None
engine_status = {"stockfish": "not loaded", "reckless": "not loaded"}

# --- Музыка ---
current_music_track = None

# --- Экран приложения ---
current_state = None      # = STATE_MENU при инициализации (см. точку входа)
show_custom_settings = False
custom_ui_rects = {}
btn1_rect = None
catalog_rects = {}

# --- Партия ---
board = chess.Board()
move_history = []
selected_bot = None
current_bot_persona = None
current_bot_style = None  # stable opening/strategic identity for the active bot
bot_vs_bot_personas = {}  # cached technical persona per bot id + side
player_color = chess.WHITE
selected_square = None
history_scroll_offset = 0
menu_particles = []
game_result_text = ""
game_result_color = (255, 255, 255)
game_result_sub_color = (90, 90, 100)
game_over_particles = []
player_resigned = False
time_control = None      # "bullet" / "blitz" / "rapid" / "classical"
match_clock = None
premove = None
premove_from = None
hint_move = None
hint_fen = None
format_pick = None       # бот, для которого открыт выбор формата
stockfish_autoplay = False

# --- Взятие хода назад ---
back_rect = None
resign_rect = None
jevil_exit_rect = None

# --- Кастомные настройки 3-го бота ---
custom_bot_engine = "stockfish"
custom_bot_skill = 10
custom_bot_time = 1.0
custom_bot_contempt = 0
custom_bot_diff_preset_index = 3
custom_bot_style_preset_index = 2
custom_bot_time_preset_index = 2

# --- Режим «бот против бота» и отдельные профили Custom Bot для обеих сторон ---
# Старые custom_bot_* остаются рабочим буфером редактора, чтобы не ломать
# существующие хоткеи и обычный режим игры против Custom Bot.
custom_bot_profiles = {
    "white": {
        "engine": custom_bot_engine,
        "skill": custom_bot_skill,
        "time": custom_bot_time,
        "contempt": custom_bot_contempt,
        "diff_preset_index": custom_bot_diff_preset_index,
        "style_preset_index": custom_bot_style_preset_index,
        "time_preset_index": custom_bot_time_preset_index,
    },
    "black": {
        "engine": custom_bot_engine,
        "skill": custom_bot_skill,
        "time": custom_bot_time,
        "contempt": custom_bot_contempt,
        "diff_preset_index": custom_bot_diff_preset_index,
        "style_preset_index": custom_bot_style_preset_index,
        "time_preset_index": custom_bot_time_preset_index,
    },
}
custom_settings_side = "white"
bot_vs_bot = False
bot_vs_bot_bots = {"white": 3, "black": 1}
active_match_bot_id = None

# --- Оценка позиции движком (Eval Bar) ---
current_eval = 0.0
current_eval_wp = 50.0       # Stockfish WDL expected score from White's POV
current_eval_mate_sign = None  # +1 = White mates, -1 = Black mates, None = no forced mate
is_evaluating = False
eval_task_queue = deque()
eval_worker_thread = None
evaluate_moves = False
sf_toggle_rect = None
eval_toggle_rect = None
last_move_classification = {"text": "Waiting...", "emoji": "", "color": (180, 180, 180)}

# --- Стрики/поведение бота Gaster ---
user_advantage_streak = 0
equal_position_streak = 0
gaster_true_form_active = False
gaster_turn_state = "IDLE"
gaster_state_timer = 0.0
gaster_move_counter = 0
gaster_think_thread = None
gaster_move_thread = None

jdh_move_counter = 0

# --- Selels: separate layered face, voice blips and expression state ---
selels_move_counter = 0
selels_voice_pool = []
selels_sounds = {}
selels_talk_timer = 0.0
selels_talk_frame = 0
selels_mouth = "mouth_neutral"
selels_laugh_until = 0
selels_reaction = None
selels_reaction_dir = 1
selels_reaction_start = 0
selels_result_state = None
selels_eye_action = None
selels_eye_action_start = 0
selels_eye_action_dir = 1
selels_blip_timer = 0.0

# --- Jevil: шахматная персона и этап отдельного боевого режима ---
jevil_move_counter = 0
jevil_face_until = 0
jevil_laugh_sequence_start = -10000
jevil_special_audio_until = 0
jevil_voice_resume_after = 0
jevil_chess_checkmated = False
jevil_battle_started = False
jevil_battle_won = False
jevil_full_defeated = False

# --- Автоигра за игрока (stockfish_autoplay) ---
player_auto_state = "IDLE"
player_auto_thread = None
player_auto_result = {}

# --- Диалоговая система (реплики Gaster/JDH) ---
current_speaker = "gaster"
current_phrase = ""
gaster_positions = []
gaster_char_count = 0
char_timer = 0
phrase_timer = 0
is_typing = False

jdh_voice_pool = []
jdh_talk_timer = 0.0
jdh_talk_frame = 0
jdh_reaction = None
jdh_reaction_dir = 1
jdh_reaction_start = 0

# --- Анимация хода бота на доске ---
gaster_animating = False
gaster_anim_progress = 0.0
gaster_anim_start_pos = (0, 0)
gaster_anim_end_pos = (0, 0)
gaster_anim_move = None
gaster_anim_piece = None
gaster_anim_hand = "handR"
player_animating = False

# --- Экран Game Review ---
review_continue_rect = None
review_analysis_started = False
review_analysis_done = False
review_analysis_progress = (0, 0)
review_analysis_active_moves = {}  # worker index -> currently analysed move metadata
review_analysis_thread = None
review_worker_engines = []  # independent UCI processes owned by the progressive review worker
review_analysis_gen = 0
review_analysis_refining = False
review_analysis_phase = "Idle"
full_move_records = []
review_history_scroll = 0
review_ply_index = 0
review_prev_rect = None
review_next_rect = None
review_eval_bar_enabled = True
review_eval_toggle_rect = None
review_history_row_rects = []
review_scroll_offset = 0
review_history_rect = None
review_animating = False
review_anim_progress = 0.0
review_anim_start_sq = None
review_anim_end_sq = None
review_anim_piece = None
review_anim_skip_sq = None
review_arrows_wait = False  # one rendered frame after the piece lands, then reveal arrows
review_effect_ply = -2
review_effect_start = 0
move_stats = None          # инициализируется make_empty_move_stats() при старте партии

# --- Ресурсы/кэши (словари мутируются на месте — PIECE_IMAGES[k]=v,
#     переприсваивание всей переменной не требуется, но централизуем для порядка) ---
PIECE_IMAGES = {}
GASTER_IMAGES = {}
JDH_IMAGES = {}
SELELS_IMAGES = {}
AI_IMAGES = {}
JEVIL_IMAGES = {}
JEVIL_PIECE_IMAGES = {}
JEVIL_SOUNDS = {}
REVIEW_PIECE_IMAGES = {}
REVIEW_BIG_PIECE_IMAGES = {}
SOUNDS = {}
voice_pool = []
glyph_cache = {}
gaster_emoji_particles = []
APP_FONT_PATH = None

# --- Прогресс игрока ---
player_elo = None
honest_opponent_elos = []
honest_opponent_results = []
elo_games_played = 0
recorded_game_token = None
game_session_id = 0
live_eval_generation = 0  # invalidates in-flight eval tasks after a new game / take-back
game_sf_auto_used = False
bot_victories = {}
