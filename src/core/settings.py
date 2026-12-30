import os
from pathlib import Path
import chess
PROJECT_ROOT = Path(__file__).resolve().parents[2]



# --- ФИКСИРОВАННЫЕ НАСТРОЙКИ ИНТЕРФЕЙСА ---
WIN_W, WIN_H = 1200, 800
REVIEW_CONTENT_H = 1780
REVIEW_BOARD_PANEL_H = 860
TOP_HEIGHT = 200          
SQ_SIZE = 60               
BOARD_WIDTH = SQ_SIZE * 8  

BOARD_X = 90
BOARD_Y = TOP_HEIGHT + 30
EVAL_BAR_WIDTH = 28
EVAL_BAR_X = BOARD_X - EVAL_BAR_WIDTH - 15   

RIGHT_PANEL_X = BOARD_X + BOARD_WIDTH + 35   
RIGHT_PANEL_W = WIN_W - RIGHT_PANEL_X

COLOR_LIGHT_JDH = (255,134,46)   
COLOR_LIGHT_SELELS = (205, 188, 255)
COLOR_DARK_JDH = (35, 35, 35)     
COLOR_LIGHT_GASTER = (170, 170, 170)    
COLOR_DARK_GASTER = (75, 75, 75)
COLOR_LIGHT_JEVIL = (194, 177, 214)  # pale violet
COLOR_DARK_JEVIL = (27, 20, 40)      # near-black violet
COLOR_MENU_BG = (20, 20, 25)
COLOR_TOP_BG = (10, 10, 12)
COLOR_PANEL_BG = (30, 30, 36)
COLOR_TEXT_GASTER = (230, 230, 230)
COLOR_BTN = (50, 50, 60)
COLOR_BTN_HOVER = (80, 80, 100)
COLOR_HIGHLIGHT = (130, 151, 105, 120)   

FPS = 60

STATE_REVIEW = "REVIEW"
REVIEW_ROWS = [
    ("Brilliant",  "!!", (27, 170, 186)),
    ("Great",      "!", (92, 139, 160)),
    ("Best",       "⭐", (155, 199, 0)),
    ("Book",       "📖", (168, 136, 101)),
    ("Excellent",  "👍", (118, 150, 86)),
    ("Good",       "✔️", (124,252,0)),
    ("Inaccuracy", "!?", (240, 193, 92)),
    ("Mistake",    "?", (229, 143, 42)),
    ("Miss",       "✖", (222, 110, 120)),
    ("Blunder",    "??", (202, 52, 49)),
]

STATE_MENU = "MENU"        
STATE_CATALOG = "CATALOG"  
STATE_GAME = "GAME"
STATE_JEVIL_BATTLE = "JEVIL_BATTLE"

# === КАТАЛОГ БОТОВ ===
BOT_CATALOG = [
    {"id": 1, "name": "Doctor W.D. Gaster", "desc": "DETERMINATION", "icon": "💀", "rating": 666},
    {"id": 2, "name": "JDH", "desc": "Hi, Pretty~", "icon": "😎", "rating": 2400},
    {"id": 5, "name": "Selels", "desc": "DIAMOND VICTIM HUNTER", "icon": "💎", "rating": 2000},
    {"id": 4, "name": "Jevil", "desc": "CHAOS, CHAOS!", "icon": "🃏", "rating": "1600–1800"},
    # ID 3 намеренно остаётся за Custom Bot: его настройки и профили используют этот ID.
    {"id": 3, "name": "Custom Bot", "desc": "Changeable", "icon": "⚙️", "rating": "Custom"},
]






GASTER_SPEECH_EVERY = 6            
GASTER_STATE_TIMEOUT = 3000              

JDH_SPEECH_EVERY = 3
JEVIL_ELO = 1700
SELELS_ELO = 2000
SELELS_MOVE_TIME = 1.1
SELELS_SEARCH_DEPTH = 16
SELELS_MULTIPV = 12
# Дополнительный тактический поиск: помимо лучших общих линий проверяются
# конкретные взятия и тихие ходы, создающие новые атаки на ценные фигуры.
SELELS_HUNT_SEARCH_TIME = 0.55
SELELS_HUNT_SEARCH_DEPTH = 14
SELELS_HUNT_MAX_ROOT_MOVES = 20
SELELS_HUNT_WINDOW_CP = 70.0
SELELS_HUNT_PRIORITY_MAX_CP = 36.0
# Selels may choose a verified, sound sacrifice when it is still near-best.
# Hunt aggression adds a bounded preference for safe pressure on enemy pieces;
# it never allows a clearly inferior chase to override the engine evaluation.
SELELS_AGGRESSION = 0.82
SELELS_SACRIFICE_WINDOW_CP = 25.0
SELELS_SACRIFICE_PRIORITY_CP = 68.0

# Selels presentation and dialogue cadence.
SELELS_SPEECH_EVERY = 5
SELELS_LAUGH_CHANCE = 0.06
SELELS_TALK_FRAME_MS = 145
SELELS_REACTION_DURATION = 1250
SELELS_BLIP_INTERVAL_MS = 170  # milliseconds between blip samples (0.17 s)
SELELS_EYE_ACTION_DURATION = 720
SELELS_EYE_ACTION_CHANCE = 0.28

# Brilliant is intentionally rare. These settings are shared by Game Review
# and bot move selection; the four original quality limits are retained.
BRILLIANT_MAX_CP_LOSS = 45.0
BRILLIANT_MAX_CLASSIFICATION_LOSS = 2.5
BRILLIANT_MIN_ACTUAL_CP = -50.0
BRILLIANT_ALREADY_CRUSHING_CP = 350.0
BRILLIANT_MIN_NET_MATERIAL_LOSS = 3.0       # at least a minor piece; pawn gambits are not Brilliant
BRILLIANT_MIN_SECOND_BEST_GAP_CP = 80.0     # a materially worse second engine choice
BRILLIANT_SEARCH_CP_MARGIN = 80.0           # wider first-pass window for verification
BRILLIANT_SEARCH_CLASSIFICATION_MARGIN = 3.0

# Sacrifice verification. A target must become at least this much more
# profitable to capture, and its exchange must be fully resolved in the PV.
SACRIFICE_MIN_NEW_EXPOSURE = 1.0
SACRIFICE_PV_MAX_PLIES = 64
SACRIFICE_EXTENSION_DEPTH = 10
SACRIFICE_EXTENSION_MAX_SEARCHES = 3
SACRIFICE_EXTENSION_TIME = 0.12

JEVIL_SPEECH_EVERY = 4
JEVIL_LAUGH_EVERY = 3
JEVIL_FACE_LAUGH_MS = 1500

# --- РЕЧЬ JDH: переключение спрайта тела и звуки, по аналогии с Гастером ---
JDH_TALK_FRAME_MS = 200

# --- РЕАКЦИИ ЛИЦА JDH: иногда на реплику брови/глаза чуть "играют" ---
JDH_REACTION_DURATION = 1100     





# SF Auto: жёсткий максимум времени на один ход — 1 секунда.
PLAYER_AUTO_TIME = 1.0
TRUE_FORM_MOVE_TIME = 6.0


# --- НАСТРОЙКИ КАСТОМНОГО БОТА ---


SKILL_TO_ELO_TABLE = [
    800, 900, 1000, 1100, 1200, 1300, 1400, 1500, 1600, 1700, 1800,
    1900, 2000, 2100, 2200, 2300, 2450, 2600, 2750, 2900, 3100,
]

# === РАСШИРЕННАЯ КАСТОМИЗАЦИЯ 3-ГО БОТА (Custom Bot) ===
# Именованные пресеты сложности — понятные названия вместо голых цифр Skill Level.
# "skill" — внутренний уровень движка (0-20), примерный Elo берётся из SKILL_TO_ELO_TABLE.
CUSTOM_DIFFICULTY_PRESETS = [
    {"name": "Absolute Beginner", "skill": 0,  "desc": "Едва знает правила, дарит фигуры"},
    {"name": "Beginner",          "skill": 3,  "desc": "Начинающий игрок, много зевков"},
    {"name": "Casual",            "skill": 6,  "desc": "Любитель выходного дня"},
    {"name": "Club Player",       "skill": 9,  "desc": "Уверенный клубный игрок"},
    {"name": "Strong Amateur",    "skill": 12, "desc": "Сильный любитель, видит тактику"},
    {"name": "Expert",            "skill": 15, "desc": "Экспертный уровень игры"},
    {"name": "Master",            "skill": 17, "desc": "Мастерский уровень, редкие ошибки"},
    {"name": "Grandmaster",       "skill": 19, "desc": "Гроссмейстерская сила"},
    {"name": "Engine (Max)",      "skill": 20, "desc": "Максимальная сила движка"},
]

# Именованные пресеты стиля игры (Contempt: минус — оборона, плюс — атака).
CUSTOM_STYLE_PRESETS = [
    {"name": "Ultra Defensive",  "contempt": -300, "desc": "Играет от обороны любой ценой"},
    {"name": "Defensive",        "contempt": -150, "desc": "Предпочитает надёжность и размены"},
    {"name": "Balanced",         "contempt": 0,    "desc": "Универсальный, сбалансированный стиль"},
    {"name": "Aggressive",       "contempt": 150,  "desc": "Любит атаку, инициативу и риск"},
    {"name": "Ultra Aggressive", "contempt": 300,  "desc": "Атакует несмотря ни на что"},
]

# Именованные пресеты скорости хода (время на обдумывание, сек).
CUSTOM_TIME_PRESETS = [
    {"name": "Bullet",     "time": 0.2,  "desc": "Почти мгновенный ход"},
    {"name": "Blitz",      "time": 1.0,  "desc": "Быстрые ходы, минимум раздумий"},
    {"name": "Rapid",      "time": 3.0,  "desc": "Стандартное время на обдумывание"},
    {"name": "Classic",    "time": 6.0,  "desc": "Неспешная, вдумчивая игра"},
    {"name": "Deep Think", "time": 12.0, "desc": "Долгий расчёт вариантов"},
]

# Индексы текущих выбранных пресетов (для стрелок ◀ ▶ в UI настроек).

# Уровни ("тиры") примерного рейтинга Эло — понятная метка + цвет для UI.
# Каждый элемент: (верхняя граница диапазона (не включительно), метка, цвет RGB).
CUSTOM_BOT_ELO_TIERS = [
    (900,   "Beginner",     (120, 210, 130)),
    (1300,  "Novice",       (150, 210, 110)),
    (1700,  "Intermediate", (210, 210, 90)),
    (2100,  "Advanced",     (230, 175, 80)),
    (2500,  "Expert",       (230, 140, 70)),
    (2900,  "Master",       (225, 100, 90)),
    (99999, "Superhuman",   (225, 60, 60)),
]



STOCKFISH_PATH = str(PROJECT_ROOT / "engine" / "stockfish.exe")
RECKLESS_PATH = str(PROJECT_ROOT / "engine" / "reckless.exe") 



# === АСИНХРОННЫЙ АНАЛИЗАТОР ХОДОВ ===
PIECE_VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


# Game Review: короткий поиск находит кандидатов, затем они сравниваются
# более глубоким поиском с одинаковым лимитом.
REVIEW_DEPTH = 40
REVIEW_TIME = 3.5
REVIEW_SEED_DEPTH = 24
REVIEW_SEED_TIME = 0.7
REVIEW_MULTIPV = 6
# The provisional pass is intentionally cheaper; the final deep pass still
# uses the full six-line shortlist and the same configured deep-search budget.
REVIEW_QUICK_MULTIPV = 3
# Final candidate comparison uses the best seed lines plus the played move.
# An unrestricted second opinion is reserved for positions needing verification.
REVIEW_CANDIDATE_COUNT = 6
# If the seed's top two are this close (or the final shortlist changes leader),
# run an unrestricted probe to protect candidate coverage on unstable positions.
REVIEW_CANDIDATE_STABILITY_CP = 35.0
REVIEW_DISCOVERY_TIME = 0.8
REVIEW_DISCOVERY_DEPTH = 28
# Первый проход Game Review нужен только для быстрого отображения рекомендаций;
# полный анализ тех же позиций продолжится в фоне.
REVIEW_QUICK_TIME = 0.18
REVIEW_QUICK_DEPTH = 14
# По одному Stockfish на ядро, два ядра оставляем игре и системе.
REVIEW_PARALLEL_WORKERS = max(2, min(8, (os.cpu_count() or 4) - 2))
REVIEW_WORKER_HASH_MB = 96  # RAM per review process; deep searches use one CPU thread each
# Spend a larger share of the budget on the opening positions first. The menu
# is already available during this pass; later moves get the normal time limit.
REVIEW_OPENING_MOVES = 12  # half-moves (plies)
REVIEW_OPENING_TIME = 2.5
REVIEW_OPENING_DEPTH = 40

# Живая оценка после хода должна быть глубже, но не мешать игре.
LIVE_EVAL_DEPTH = 14
LIVE_EVAL_TIME = 0.15
LIVE_EVAL_SEED_DEPTH = 20
LIVE_EVAL_SEED_TIME = 0.45
# Two-stage live Evaluation Bar: publish a shallow preview almost immediately,
# then refine it in the background while the position remains unchanged.
LIVE_EVAL_PREVIEW_DEPTH = 12
LIVE_EVAL_PREVIEW_TIME = 0.16
OPENING_BOOK_PATH = str(PROJECT_ROOT / "engine" / "opening_books" / "uho-pohl.bin")  # основная Polyglot-книга UHO Pohl; engine/book.bin остаётся резервной
REVIEW_BOOK_PLIES = 40  # first 20 full moves; labels require an exact Polyglot book hit

RECKLESS_PATH_CANDIDATES = [
    RECKLESS_PATH,
    str(PROJECT_ROOT / "engine" / "Reckless.exe"),
    str(PROJECT_ROOT / "engine" / "reckless"),
    str(PROJECT_ROOT / "reckless.exe"),
    str(PROJECT_ROOT / "Reckless.exe"),
]





# Emoji fonts are created in assets.py only after runtime.initialize() has initialized pygame.
# Keeping them out of settings.py prevents "font not initialized" during module import.




char_delay = 43 


JDH_PART_SIZE_OFFSET = {

    "body": 0,
    "body_talking1": 0,   
    "body_talking2": 0,   
    "left_eye": -80,
    "right_eye": -80,
    "left_brow": -3,
    "right_brow": -3,
}
JDH_PART_POS_OFFSET = {
   
    "body": (0, 0),
    "body_talking1": (0, 0),  
    "body_talking2": (0, 0),   
    "left_eye": (-3, 0),   
    "right_eye": (3, 0), 
    "left_brow": (-7, -9),
    "right_brow": (-7, -9),
}

REVIEW_SQ_SIZE = 34

REVIEW_BIG_SQ_SIZE = 84    # размер клетки для полноразмерной доски на экране Game Review

GASTER_EMOJI_CHARS = [
    '🎭', '✌', '👌', '👍', '👎', '👈', '👉', '👆', '👇', '🖐',
    '☺', '😐', '☹', '💣', '☠', '🏳', '✈', '☼', '💧', '❄',
    '🕆', '✞', '🕈', '✠', '✡', '☪', '☯',
]


CAT_LABELS = {
    "Book": "Book move",
    "Brilliant": "Brilliant move",
    "Great": "Great move",
    "Best": "Best move",
    "Excellent": "Excellent move",
    "Good": "Good move",
    "Inaccuracy": "Inaccuracy",
    "Mistake": "Mistake",
    "Miss": "Missed win",
    "Blunder": "Blunder",
}


# === ФОНОВАЯ МУЗЫКА ПО ЭКРАНАМ ===
SCREEN_MUSIC_VOLUME = 0.5


REVIEW_ANIM_SPEED = 0.005   # в игре 0.004 (~0.25с на ход) — тут быстрее в ~2.4 раза (~0.10-0.11с)

# --- эффекты экрана Game Review для ходов Brilliant/Blunder ---
REVIEW_SHAKE_DURATION = 450     # мс — длительность тряски экрана при просмотре хода-зевка (Blunder)
REVIEW_SHAKE_MAGNITUDE = 14     # макс. амплитуда дрожания экрана, px
REVIEW_FLASH_DURATION = 260     # мс — длительность короткой красной вспышки при Blunder
REVIEW_PULSE_PERIOD = 1200      # мс — период пульсации клетки под фигурой, принесённой в жертву (Brilliant)

COLOR_LIGHT_CLASSIC = (235, 235, 235)   # классическая ч/б доска кастомного бота
COLOR_DARK_CLASSIC = (50, 50, 50)
COLOR_BORDER_CLASSIC = (90, 90, 95)     # невзрачная обводка без эффектов

gaster_good_phrases = [
    "DARK. DARKER. YET DARKER.",
    "👎✌☼🙵. 👎✌☼🙵☜☼. ✡☜❄ 👎✌☼🙵☜☼.",
    "THIS NEXT MOVE SEEMS VERY... INTERESTING.",
    "❄✋✍💧 ☠☜✠❄ 💣⚐✞☜ 💧☜☜💣💧 ✞☜☼✡... ✍☠❄☜☼☜💧❄✍☠☝.",
    "THE DARKNESS KEEP GROWING.",
    "❄✋☜ 👎✌☼🙵☠☜💧💧 🙵☜☜🏱 ☝☼⚐🕟✍☠☝.",
    "THE SHADOWS CUTTING DEEPER.",
    "❄✋☜ 💧✋✌👎⚐🕟💧 👍🕆❄❄✍☠☝ 👎☜☜🏱☜☼.",
    "PHOTONS READINGS NEGATIVE.",
    "🏱✋⚐❄⚐☠💧 ☼☜✌👎✍☠☝💧 ☠☜☝✌❄✍✞☜.",
    "FASCINATING.",
    "☞✌💧👍✍☠✌❄✍☠☝.",
    "YOUR MOVES ARE... PREDICTABLE.",
    "✡⚐🕆☼ 💣⚐✞☜💧 ✌☼☜... 🏱☼☜👎✍👍❄✌👌☹☜.",
    "FUN.",
    "☞🕆☠.",
    "GONER MOVES.",
    "☝⚐☠☜☼ 💣⚐✞☜💧.",
    "ENTRY NUMBER SEVENTEEN",
    "☜☠❄☼✡ ☠🕆💣👌☜☼ 💧☜✞☜☠❄☜☜☠",
    "WHAT AN ACT TO FOLLOW.",
    "🕟✋✌❄ ✌☠ ✌👍❄ ❄⚐ ☞⚐☹☹⚐🕟.",
    "DON`T FORGET.",
    "👎⚐☠`❄ ☞⚐☼☝☜❄.",
    "THE BRILLIANCE WAS IRREPLACEABLE.",
    "❄✋☜ 👌☼✍☹☹✍✌☠👍☜ 🕟✌💧 ✍☼☼☜✌🏱☹✌👍☜✌👌☹☜.",
    "BEWARE A MAN, WHO SPEAKS IN HANDS.",
    "👌☜🕟✌☼☜ ✌ 💣✌☠, 🕟✋⚐ 💧🏱☜✌🙵💧 ✍☠ ✋✌☠👎💧.",
    "THE PIECES ARE FALLING INTO PLACE.",
    "❄✋☜ 🏱✍☜👍☜💧 ✌☼☜ ☞✌☹☹✍☠☝ ✍☠❄⚐ 🏱☹✌👍☜.",
    "CHECKMATE IN THE ENDLESS SPACE-TIME VOID.",
    "👍✋☜👍🙵💣✌❄☜ ✍☠ ❄✋☜ ☜☠👎☹☜💧💧 💧🏱✌👍☜-❄✍💣☜ ✞⚐✍👎.",
    "YOUR SOUL SEEMS... A REMARKABLE ANOMALY.",
    "✡⚐🕆☼ 💧⚐🕆☹ 💧☜☜💣💧... ✌ ☼☜💣✌☼🙵✌👌☹☜ ✌☠⚐💣✌☹✡.",
    "THE SPACE-TIME IS FRACTING WITH EVERY MOVE.",
    "❄✋☜ 💧🏱✌👍☜-❄✍💣☜ ✍💧 ☞☼✌👍❄✍☠☝ 🕟✍❄✋ ☜✞☜☼✡ 💣⚐✞☜.",
    "I CAN FEEL YOUR PULSE THROUGH THE DATA.",
    "✍ 👍✌☠ ☞☜☜☹ ✡⚐🕆☼ 🏱🕆☹💧☜ ❄✋☼⚐🕆☝✋ ❄✋☜ 👎✌❄✌.",
    "DID YOU TRULY CHOOSE THAT MOVE?",
    "👎✍👎 ✡⚐🕆 ❄☼🕆☹✡ 👍✋⚐⚐💧☜ ❄✋✌❄ 💣⚐✞☜?"
]

gaster_bad_phrases = [
    "YOU WILL SPREAD IN DARKNESS.",
    "✡⚐🕆 🕟✍☹☹ 💧🏱☼☜✌👎 ✍☠ 👎✌☼🙵☠☜💧💧.",
    "SUBJECT DEMONSTRATES ELEVATED COGNITIVE RESISTANCE.",
    "💧🕆👌☺☜👍❄ 👎☜💣⚐☠💧❄☼✌❄☜💧 ☜☹☜✞✌❄☜👎 👍⚐☝☠✍❄✍✞☜ ☼☜💧✍💧❄✌☠👍☜.",
    "OBSERVATION: THE TARGET'S WILL IS DECREASING.",
    "⚐👌💧☜☼✞✌❄✍⚐☠: ❄✋☜ ❄✌☼☝☜❄'💧 🕟✍☹☹ ✍💧 👎☜👍☼☜✌💧✍☠☝.",
    "WHAT DO YOU TWO THINK?",
    "🕟✋✌❄ 👎⚐ ✡⚐🕆 ❄🕟⚐ ❄✋✍☠🙵?",
    "AN INTERESTING EFFORT, HUMAN.",
    "✌☠ ✍☠❄☜☼☜💧❄✍☠☝ ☜☞☞⚐☼❄, ✋🕆💣✌☠.",
    "THE WORLD WHERE EVERYTHING IS THE SAME... EXCEPT YOU DON'T EXIST.",
    "❄✋☜ 🕟⚐☼☹👎 🕟✋☜☼☜ ☜✞☜☼✡❄✋✍☠☝ ✍💧 ❄✋☜ 💧✌💣☜... ☜✠👍☜🏱❄ ✡⚐🕆 👎⚐☠'❄ ☜✠✍💧❄.",
    "EVERYTHING FUNCTIONS PERFECTLY WITHOUT YOU...",
    "☜✞☜☼✡❄✋✍☠☝ ☞🕆☠👍❄✍⚐☠💧 🏱☜☼☞☜👍❄☹✡ 🕟✍❄✋⚐🕆❄ ✡⚐🕆...",
    "HA, HA...",
    "✋✌, ✋✌...",
    "THE THOUGHT TERRIFIES ME.",
    "❄✋☜ ❄✋⚐🕆☝✋❄ ❄☜☼☼✍☞✍☜💧 💣☜.",
    "UNEXPECTED.",
    "🕆☠☜✠🏱☜👍❄☜👎.",
    "ONE DAY, THE EXPERIMENT WENT WRONG, AND...",
    "⚐☠☜ 👎✌✡, ❄✋☜ ☜✠🏱☜☼✍💣☜☠❄ 🕟☜☠❄ 🕟☼⚐☠☝, ✌☠👎...",
    "MAYBE.",
    "💣✌✡👌☜.",
    "WELL, I NEEDN`T GOSSIP.",
    "🕟☜☹☹, ✍ ☠☜☜👎☠`❄ ☝⚐💧💧✍🏱.",
    "ONE DAY HE FELL INTO HIS CREATION",
    "⚐☠☜ 👎✌✡ ✋☜ ☞☜☹☹ ✍☠❄⚐ ✋✍💧 👍☼☜✌❄✍⚐☠",
    "THANK YOU.",
    "❄✋✌☠🙵 ✡⚐🕆.",
    "ROYAL SCIENTIST?",
    "☼⚐✡✌☹ 💧👍✍☜☠❄✍💧❄?",
    "AN ABSOLUTE MASTERPIECE OF DESTRUCTION.",
    "✌☠ ✌👌💧⚐☹🕆❄☜ 💣✌💧❄☜☼🏱✍☜👍☜ ⚐☞ 👎☜💧❄☼🕆👍❄✍⚐☠.",
    "THERE IS NO ESCAPE FROM THE DESIGN.",
    "❄✋☜☼☜ ✍💧 ☠⚐ ☜💧👍✌🏱☜ ☞☼⚐💣 ❄✋☜ 👎☜💧✍☝☠.",
    "THE VOID CONSUMES ALL REASON.",
    "❄✋☜ ✞⚐✍👎 👍⚐☠💧🕆💣☜💧 ✌☹☹ ☼☜✌💧⚐☠.",
    "THE FABRIC OF REALITY BENDS TO YOUR WILL.",
    "❄✋☜ ☞✌👌☼✍👍 ⚐☞ ☼☜✌☹✍❄✡ 👌☜☠👎💧 ❄⚐ ✡⚐🕆☼ 🕟✍☹☹."
]

jdh_good_phrases = [

    "Hi, pretty~ Miss me?",
    "Oh, that's cute.",
    "You call that a plan?",
    "I could do this with my eyes closed.",
    "Easy. Too easy.",
    "Watch and learn, sweety.",
    "Is that really your best?",
    "I almost feel bad for you. Almost.",
    "Tick tock, darling.",
    "You're just making this fun for me.",
    "Heh. Predictable. Idiot.",
    "Aw, you tried.",
    "Don't blink, you'll miss it.",
    "I look good winning, don't I?",
    "Bo-o-oring!.",
    "Oh my gosh! Even my pencil is better than you.",
    "GG already? Pathetic.",
    "Checkmate looks stunning on me, doesn't it?",
    "Your King is looking terribly lonely over there.",
    "Do you know about Integral, Differential, and Derivative? Yeah, that cute thing that looks like a squiggly S? It took its name from the word Sum. Yeah, Integral is just infinite sums of small things called differentials. That is like limit of n to 0. And Derivative is the rate of change of a function. So, if you have a function f(x), the derivative f'(x) is the limit as h approaches 0 of (f(x+h) - f(x))/h. It's like finding the slope of the tangent line at a point on the curve. So, in a way, you're just playing with math while I play with you.",
    "Did you Know that in my universe I invented the word Eureka?",
    "You know about the imaginary unit i? The square root of negative one. Human mathematicians think they invented it to solve 'impossible' equations. How cute.",
    "Human mathematicians think they were brilliant for inventing imaginary numbers to solve 'impossible' equations. Hilarious. It’s just basic multidimensional algebra, cutie. I use i every time I calibrate interdimensional jumps, but watching your tiny brain try to grasp it? That’s the real impossible calculation.",
    "Special relativity dictates that nothing can exceed the speed of light in local spacetime. A cute little rule for three-dimensional primitives. I bypass universal constants for breakfast, yet you still logically assume you can run away from my calculations?",
    "Schrödinger’s cat is just standard quantum mechanics—superposition and wave-function collapse. Pure logic. But analyzing you is far more entertaining. Until I observe you, you’re just a cloud of useless probabilities. The second I pay attention, boom—your state collapses directly into my plan.",
    "Entropy always increases, beauty. Closed systems naturally decay into chaos—it’s pure physics. So when your neat little life turns into complete disorder around me, don't take it personally. You're just experiencing the natural law of JDH.",
    "You perceive the world in three spatial dimensions and honestly think you're in control of your situation. Charming. Trying to outsmart a multidimensional traveler without calculating spatial vectors is like trying to solve calculus with a wooden abacus.",
]

jdh_bad_phrases = [
    "Okay, okay, not bad.",
    "Fine, you got me there.",
    "Alright, alright, show-off.",
    "I meant to do that.",
    "Don't get cocky on me now.",
    "Okay, that one stung a little.",
    "You've been practicing, huh?",
    "Not bad for an amateur.",
    "I'm still prettier though.",
    "Wait, hold on, let me think.",
    "Okay, now I'm a little mad.",
    "Cute move. Won't work twice, idiot.",
    "Hey, no fair.",
    "I'm regrouping. Not panicking.",
    "Don't let it go to your head.",
    "Oh, come on.",
    "This isn't over, pretty boy.",
    "Guess I underestimated you.",
    "Fine. New strategy.",
    "A minor strategic setback. Nothing more.",
    "Don't get attached to that advantage, it's temporary.",
    "I'm not losing, I'm exploring alternative victory paths.",
    "Who taught you tactics? Was it an AI? Poor cheater.",
    "Newton sitting under a tree, waiting for an apple to fall to figure out gravity... typical slow human progress. If I were in 17th-century England, I would’ve thrown the apple at his head myself, just to speed up human civilization by three hundred years.",
    "Pavlov spent years proving conditioned reflexes using dogs and bells. Classic behavioral psychology. I achieve the exact same result with you every single time your phone lights up with my message—and I didn't even need a lab grant for it.",
    "Alexander the Great chopping through the Gordian Knot with a sword was celebrated as a stroke of genius. Brute force is so unrefined. A true mind would have analyzed the knot's topology and untied it in three seconds flat.",
    "A black hole’s event horizon is just a boundary where escape velocity equals the speed of light. Terrifying for mortals, sure, but to a master of spark physics? It’s just an interesting variable in an equation. A minor spatial anomaly I can easily engineer my way around.",
]


JDH_PERSONAS = [
    {"name": "JDH0", "skill": 18, "time": 4.0, "contempt": 300},
    {"name": "JDH1", "skill": 17, "time": 4.0, "contempt": 300},
    {"name": "JDH2", "skill": 16, "time": 4.0, "contempt": 300},
    {"name": "JDH3", "skill": 16, "time": 4.0, "contempt": -300},
    {"name": "JDH4", "skill": 17, "time": 4.0, "contempt": -300},
    {"name": "JDH5", "skill": 18, "time": 4.0, "contempt": -300},
    {"name": "JDH6", "skill": 18, "time": 4.0, "contempt": 0},
    {"name": "JDH7", "skill": 16, "time": 4.0, "contempt": 0},
    {"name": "JDH8", "skill": 17, "time": 4.0, "contempt": 0},
]

BOT_PERSONAS = [
    {"name": "Ultra-Aggressive Overlord", "skill": 20, "time": 4.0, "contempt": 200},
    {"name": "Monolithic Bastion", "skill": 19, "time": 4.0, "contempt": -200},
    {"name": "Chaos Singularity", "skill": 16, "time": 4.0, "contempt": 150},
    {"name": "Total Void Defense", "skill": 20, "time": 4.0, "contempt": -150},
    {"name": "Berserker Core", "skill": 18, "time": 4.0, "contempt": 180},
    {"name": "Impenetrable Granite", "skill": 17, "time": 4.0, "contempt": -180},
    {"name": "Gambit Matrix", "skill": 15, "time": 4.0, "contempt": 120},
    {"name": "Iron Wall Protocol", "skill": 19, "time": 4.0, "contempt": -130},
    {"name": "Hyper-Attacking Glitch", "skill": 20, "time": 4.0, "contempt": 250},
    {"name": "Deep Defensive Web", "skill": 18, "time": 4.0, "contempt": -140},
    {"name": "Erratic Quantum Strike", "skill": 10, "time": 4.0, "contempt": 90},
    {"name": "Solid Turtle Fortress", "skill": 16, "time": 4.0, "contempt": -170},
    {"name": "Doomsday Engine", "skill": 20, "time": 4.0, "contempt": 300},
    {"name": "Annihilation Vector", "skill": 19, "time": 4.0, "contempt": 160},
    {"name": "Monolithic Shield", "skill": 17, "time": 4.0, "contempt": -110},
    {"name": "Dumbass0", "skill": 10, "time": 1.0, "contempt":  0},
    {"name": "Dumbass2", "skill": 11, "time": 1.0, "contempt":  -10},
    {"name": "Strategic Overmind Alpha",   "skill": 18, "time": 4.0, "contempt": 20},
    {"name": "Strategic Overmind Beta",    "skill": 16, "time": 4.0, "contempt": -10},
    {"name": "Long Horizon Calculator",    "skill": 17, "time": 4.0, "contempt": 5},
    {"name": "Endgame Prophet Unit",       "skill": 18, "time": 4.0, "contempt": -25},
    {"name": "Silent Accumulator",         "skill": 20, "time": 4.0, "contempt": -15},
    {"name": "Positional Drift Engine",    "skill": 17, "time": 4.0, "contempt": 15},
    {"name": "Tempo Banker Prime",         "skill": 16, "time": 4.0, "contempt": 0},
    {"name": "Deep Plan Construct",        "skill": 18, "time": 4.0, "contempt": -5},
    {"name": "Small Edge Hoarder",         "skill": 19, "time": 4.0, "contempt": 10},
    {"name": "Grandmaster Simulation X",   "skill": 18, "time": 4.0, "contempt": -20},
    {"name": "Fortress Weaver One",        "skill": 16, "time": 4.0, "contempt": -160},
    {"name": "Fortress Weaver Two",        "skill": 18, "time": 4.0, "contempt": -190},
    {"name": "Structural Lockdown",        "skill": 16, "time": 4.0, "contempt": -210},
    {"name": "Pawn Chain Sentinel",        "skill": 17, "time": 4.0, "contempt": -175},
    {"name": "Immovable Anchor",           "skill": 20, "time": 4.0, "contempt": -230},
    {"name": "Quiet Squeeze Protocol",     "skill": 18, "time": 4.0, "contempt": -145},
    {"name": "Static Field Guardian",      "skill": 16, "time": 4.0, "contempt": -200},
    {"name": "Rigid Geometry Core",        "skill": 17, "time": 4.0, "contempt": -165},
    {"name": "Prophylaxis Machine",        "skill": 15, "time": 4.0, "contempt": -220},
    {"name": "Order Above All",            "skill": 18, "time": 4.0, "contempt": -180},
    {"name": "Reckless Ignition Unit",     "skill": 20, "time": 4.0, "contempt": 220},
    {"name": "Sacrifice Everything Core",  "skill": 18, "time": 4.0, "contempt": 260},
    {"name": "King Hunt Directive",        "skill": 16, "time": 4.0, "contempt": 190},
    {"name": "Feral Combustion Engine",    "skill": 17, "time": 4.0, "contempt": 240},
    {"name": "No Brakes Protocol",         "skill": 20, "time": 4.0, "contempt": 280},
    {"name": "Blitzkrieg Anomaly",         "skill": 18, "time": 4.0, "contempt": 200},
    {"name": "Mating Net Fanatic",         "skill": 16, "time": 4.0, "contempt": 250},
    {"name": "Overextension Specialist",   "skill": 17, "time": 4.0, "contempt": 210},
    {"name": "Storm Front",      "skill": 15, "time": 4.0, "contempt": 270},
    {"name": "Total Offense",  "skill": 18, "time": 4.0, "contempt": 230},
    {"name": "Duality Core Prime",         "skill": 16, "time": 4.0, "contempt": 130},
    {"name": "Duality Core Shadow",        "skill": 16, "time": 4.0, "contempt": -130},
    {"name": "Coinflip Intelligence",      "skill": 17, "time": 4.0, "contempt": 95},
    {"name": "Coinflip Intelligence II",   "skill": 17, "time": 4.0, "contempt": -95},
    {"name": "Mood Swing Processor",       "skill": 20, "time": 4.0, "contempt": 170},
    {"name": "Mood Swing Processor II",    "skill": 17, "time": 4.0, "contempt": -170},
    {"name": "Adaptive Chaos Hybrid",      "skill": 18, "time": 4.0, "contempt": 60},
    {"name": "Adaptive Chaos Hybrid II",   "skill": 18, "time": 4.0, "contempt": -60},
    {"name": "Unstable Equilibrium A",     "skill": 16, "time": 4.0, "contempt": 40},
    {"name": "Unstable Equilibrium B",     "skill": 17, "time": 4.0, "contempt": -40},
    {"name": "Absolute Idiot", "skill": 4, "time": 0.3, "contempt":  0},
]
