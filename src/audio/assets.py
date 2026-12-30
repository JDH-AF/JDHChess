"""Ресурсы, шрифты, звуки и графические кэши."""
import os
from pathlib import Path
import pygame
from src.core import game_state as gs
from src.core.settings import *

# Font objects are created at module import time below. Make direct imports safe even
# when a caller has not initialized the font subsystem yet. Image loading itself is
# still deferred to initialize_assets(), which must run after display initialization.
if not pygame.font.get_init():
    pygame.font.init()

RESOURCE_ROOT = PROJECT_ROOT
_ASSETS_INITIALIZED = False

# Jevil assets are exported on large transparent canvases.  These boxes are the
# bounds of the actual connected sprite (not the full 988x1024 canvas).  Cropping
# before scaling also keeps projectile rendering and collision geometry aligned.
JEVIL_SPRITE_CROPS = {
    "body": ("jevil_body.png", (430, 511, 568, 584)),
    "face": ("jevil-face.png", (497, 800, 576, 869)),
    "face_laugh": ("jevil_face_laught.png", (466, 489, 545, 576)),
    "tired": ("jevil_tired.png", (306, 20, 428, 147)),
    "bottom_attack": ("jevil_bottom_attack.png", (456, 473, 518, 581)),
    "dot_attack": ("jevil_dot_attack.png", (467, 490, 526, 548)),
    "duck": ("jevil_duck.png", (502, 375, 604, 461)),
    "knife": ("jevil_knife.png", (435, 0, 589, 148)),
    "pony": ("jevil_pony.png", (373, 365, 492, 461)),
    "side_heart": ("jevil_side_heart.png", (632, 487, 692, 546)),
    "side_pike": ("jevil_side_pike.png", (870, 257, 988, 369)),
    "side_romb": ("jevil_side_romb.png", (698, 507, 807, 570)),
    "side_tref": ("jevil_side_tref.png", (632, 257, 744, 369)),
    "tref_bullet": ("jevil_tref_bullet.png", (751, 257, 861, 369)),
}

JEVIL_PIECE_CROPS = {
    # Piece exports share a large transparent canvas. Files for all six piece
    # types use the same columns: K, R, B, Q, N, P; white and black occupy
    # separate rows. The N/P entries are ready for the newly added sprites.
    "K": ("jevil_white_king.png", (366, 437, 441, 512)),
    "R": ("jevil_white_rook.png", (448, 437, 523, 512)),
    "B": ("jevil_white_bishop.png", (530, 437, 606, 512)),
    "Q": ("jevil_white_queen.png", (612, 437, 688, 512)),
    "N": ("jevil_white_knight.png", (461, 417, 531, 495)),
    "P": ("jevil_white_pawn.png", (456, 473, 518, 581)),
    "k": ("jevil_black_king.png", (365, 358, 441, 433)),
    "r": ("jevil_black_rook.png", (448, 358, 523, 433)),
    "b": ("jevil_black_bishop.png", (530, 358, 606, 433)),
    "q": ("jevil_black_queen.png", (612, 358, 688, 433)),
    "n": ("jevil_black_knight.png", (461, 417, 531, 495)),
    "p": ("jevil_black_pawn.png", (456, 473, 518, 581)),
}

JEVIL_PIECE_ALIASES = {
    "N": ("jevil_white_knight.png", "jevil_white_n.png", "jevil_wN.png", "jevil_knight_white.png"),
    "n": ("jevil_black_knight.png", "jevil_black_n.png", "jevil_bN.png", "jevil_knight_black.png"),
    "P": ("jevil_white_pawn.png", "jevil_white_p.png", "jevil_wP.png", "jevil_pawn_white.png"),
    "p": ("jevil_black_pawn.png", "jevil_black_p.png", "jevil_bP.png", "jevil_pawn_black.png"),
}

def _load_cropped_sprite(path, bounds):
    """Load only the visible sprite area from a transparent export canvas."""
    source = pygame.image.load(str(path)).convert_alpha()
    # bounds are (left, top, right, bottom), matching image-editor coordinates;
    # pygame.Rect wants (left, top, width, height).
    left, top, right, bottom = bounds
    rect = pygame.Rect(left, top, max(0, right - left), max(0, bottom - top))
    rect = rect.clip(source.get_rect())
    if rect.width <= 0 or rect.height <= 0:
        cropped = source.copy()
    else:
        cropped = source.subsurface(rect).copy()
    visible = cropped.get_bounding_rect(min_alpha=1)
    if visible.width and visible.height:
        cropped = cropped.subsurface(visible).copy()
    return cropped

def resource_path(*parts):
    return str(RESOURCE_ROOT.joinpath(*parts))

for f_path in [PROJECT_ROOT / "assets" / "fonts" / "FONT.ttf"]:
    if f_path.exists():
        gs.APP_FONT_PATH = f_path
        print(f"[Gaster Core]> Эксклюзивный шрифт {f_path.name} успешно загружен.")

def load_app_font(size, bold=False):
    """Единый шрифт интерфейса (FONT.ttf). Если файл не найден — откат на системный моноширинный."""
    if gs.APP_FONT_PATH is not None:
        try:
            f = pygame.font.Font(str(gs.APP_FONT_PATH), size)
            if bold:
                f.set_bold(True)
            return f
        except Exception:
            pass
    return pygame.font.SysFont("Courier New", size, bold=bold)

def get_glyph_surface(char_sym, font_obj, color=COLOR_TEXT_GASTER):
    cache_key = (char_sym, color)
    if cache_key not in gs.glyph_cache:
        gs.glyph_cache[cache_key] = font_obj.render(char_sym, True, color)
    return gs.glyph_cache[cache_key]

def get_char_positions(text_line, font_obj, box_x, box_y, box_w):
    positions = []
    cur_x = box_x + 15
    cur_y = box_y + 15
    line_height = font_obj.get_linesize()
    
    for char in text_line:
        if char == '\n':
            cur_x = box_x + 15   
            cur_y += line_height
            continue
        try:
            char_w = font_obj.size(char)[0]
        except Exception:
            char_w = 0   
            
        if cur_x + char_w > box_x + box_w - 15:  
            cur_x = box_x + 15
            cur_y += line_height
            
        if char_w > 0 or char == " ":   
            positions.append((char, cur_x, cur_y))
            cur_x += char_w
            
    return positions

def load_and_scale_assets():
    pieces = ["P", "R", "N", "B", "Q", "K", "p", "r", "n", "b", "q", "k"]
    for p in pieces:
        color = "w" if p.isupper() else "b"
        filename = resource_path("pictures", f"{color}{p.upper()}.png")
        if os.path.exists(filename):
            img = pygame.image.load(filename).convert_alpha()
        else:
            img = pygame.Surface((200, 200), pygame.SRCALPHA)
            font = load_app_font(150, bold=True)
            text = font.render(p, True, (255, 255, 255) if color == "w" else (0, 0, 0))
            img.blit(text, (30, 20))
        gs.PIECE_IMAGES[p] = pygame.transform.smoothscale(img, (SQ_SIZE, SQ_SIZE))

    # Load every Jevil chess piece, including the pawn and knight artwork.
    # Alternate filenames are accepted to avoid coupling the sprite export tool
    # to a single naming convention.
    gs.JEVIL_IMAGES.clear()
    for key, (filename, bounds) in JEVIL_SPRITE_CROPS.items():
        path = PROJECT_ROOT / "pictures" / filename
        if path.exists():
            try:
                gs.JEVIL_IMAGES[key] = _load_cropped_sprite(path, bounds)
            except Exception as exc:
                print(f"[Jevil Assets]> Не удалось загрузить {filename}: {exc}")

    gs.JEVIL_PIECE_IMAGES.clear()
    for symbol in "PNBRQKpnbrqk":
        if symbol not in JEVIL_PIECE_CROPS:
            if symbol in gs.PIECE_IMAGES:
                gs.JEVIL_PIECE_IMAGES[symbol] = gs.PIECE_IMAGES[symbol]
            continue
        filename, bounds = JEVIL_PIECE_CROPS[symbol]
        path = PROJECT_ROOT / "pictures" / filename
        if not path.exists() and symbol in JEVIL_PIECE_ALIASES:
            path = next((PROJECT_ROOT / "pictures" / candidate
                         for candidate in JEVIL_PIECE_ALIASES[symbol]
                         if (PROJECT_ROOT / "pictures" / candidate).exists()), path)
        if not path.exists() and symbol in "PNpn":
            color_name = "white" if symbol.isupper() else "black"
            piece_name = "knight" if symbol.lower() == "n" else "pawn"
            keyword = "horse" if piece_name == "knight" else "pawns"
            dynamic_candidates = []
            for candidate in (PROJECT_ROOT / "pictures").glob("*.png"):
                lower = candidate.name.lower()
                if ("jevil" in lower and color_name in lower
                        and (piece_name in lower or keyword in lower)):
                    dynamic_candidates.append(candidate)
            if dynamic_candidates:
                path = sorted(dynamic_candidates)[0]
        if not path.exists():
            if symbol in gs.PIECE_IMAGES:
                gs.JEVIL_PIECE_IMAGES[symbol] = gs.PIECE_IMAGES[symbol]
            continue
        try:
            sprite = _load_cropped_sprite(path, bounds)
            max_side = SQ_SIZE - 7
            scale = min(max_side / sprite.get_width(), max_side / sprite.get_height())
            new_size = (max(1, int(round(sprite.get_width() * scale))),
                        max(1, int(round(sprite.get_height() * scale))))
            sprite = pygame.transform.scale(sprite, new_size)
            tile = pygame.Surface((SQ_SIZE, SQ_SIZE), pygame.SRCALPHA)
            # All sprite assets are exported on oversized transparent canvases.
            # Trim first, then align every silhouette to a shared board baseline.
            tile.blit(sprite, ((SQ_SIZE - sprite.get_width()) // 2,
                               SQ_SIZE - sprite.get_height() - 2))
            gs.JEVIL_PIECE_IMAGES[symbol] = tile
        except Exception as exc:
            print(f"[Jevil Assets]> Не удалось загрузить фигуру {filename}: {exc}")
            if symbol in gs.PIECE_IMAGES:
                gs.JEVIL_PIECE_IMAGES[symbol] = gs.PIECE_IMAGES[symbol]

    # These clips are played explicitly by Jevil's speech/laugh helpers; they do
    # not replace the per-character voices used by Gaster or JDH.
    gs.JEVIL_SOUNDS.clear()
    sound_candidates = {
        "voice": ("jevil-speak.mp3", "jevil-speak.wav", "jevil-voice.mp3", "jevil-voice.wav"),
        "laugh": ("jevil-laugh.mp3", "jevil-laugh.wav"),
        "laugh_alt": ("jevil-laugh2.mp3", "jevil-laugh2.wav"),
        "oh": ("jevil-oh.mp3", "jevil-oh.wav"),
        "chaos": ("jevil-chaos.mp3", "jevil-chaos.wav", "jevil-chaos-chaos.mp3", "jevil-chaos-chaos.wav"),
        "metamorphosis": ("jevil-metamorphosis.mp3", "jevil-metamorphosis.wav", "metamorphosis.mp3", "metamorphosis.wav", "jevil-metamorph.mp3", "jevil-metamorph.wav"),
        "anything": ("jevil-i-can-do-anything.mp3", "jevil-i-can-do-anything.wav"),
        "hypnosis": ("snd-hypnosis.mp3", "snd-hypnosis.wav"),
        "pirouette": ("snd-pirouette.mp3", "snd-pirouette.wav"),
        "graze": ("check_graze.wav",),
    }
    for key, filenames in sound_candidates.items():
        sound_path = next((PROJECT_ROOT / "sounds" / filename for filename in filenames
                           if (PROJECT_ROOT / "sounds" / filename).exists()), None)
        if sound_path is not None:
            try:
                gs.JEVIL_SOUNDS[key] = pygame.mixer.Sound(str(sound_path))
            except Exception as exc:
                print(f"[Jevil Audio]> Не удалось загрузить {sound_path.name}: {exc}")

    for s_name in ["move", "capture", "check"]:
        gs.SOUNDS[s_name] = None
        for ext in ['.wav', '.mp3']:
            s_path = resource_path("sounds", f"{s_name}{ext}")
            if os.path.exists(s_path):
                try: gs.SOUNDS[s_name] = pygame.mixer.Sound(s_path)
                except Exception: pass
                break

    # Dedicated Jevil-battle cues; keep chess move/check audio untouched.
    for key, filenames in {
        "hurt": ("snd_hurt1_battle.wav", "snd_hurt1.wav", "snd-hurt.mp3", "snd_hurt.mp3"),
        "damage": ("snd_damage.wav", "snd-damage.mp3", "snd_damage.mp3"),
    }.items():
        gs.SOUNDS[key] = None
        for filename in filenames:
            sound_path = PROJECT_ROOT / "sounds" / filename
            if sound_path.exists():
                try:
                    gs.SOUNDS[key] = pygame.mixer.Sound(str(sound_path))
                except Exception as exc:
                    print(f"[Jevil Audio]> Не удалось загрузить {filename}: {exc}")
                break

    gs.voice_pool.clear()
    gs.jdh_voice_pool.clear()
    for i in range(13):
        for ext in ['.wav', '.mp3']:
            sound_path = resource_path("sounds", f"SOUND{i}{ext}")
            if os.path.exists(sound_path):
                try: gs.voice_pool.append(pygame.mixer.Sound(sound_path))
                except Exception: pass
                break

    for jdh_snd_name in ["jdh_sound1", "jdh_sound2", "jdh_sound3", "jdh_sound4", "jdh_sound5", "jdh_sound6", "jdh_sound7", "jdh_sound8", "jdh_sound9", "jdh_sound10"]:
        for ext in ['.wav', '.mp3']:
            sound_path = resource_path("sounds", f"{jdh_snd_name}{ext}")
            if os.path.exists(sound_path):
                try: gs.jdh_voice_pool.append(pygame.mixer.Sound(sound_path))
                except Exception: pass
                break

    scale_factor = (BOARD_WIDTH / 500.0)
    gaster_files = {
        "body": "gaster_body.png",
        "face": "gaster_face.png",
        "head1": "gaster_head1.png",
        "handL": "handL.png",
        "handR": "handR.png",
    }
    for part, filename in gaster_files.items():
        path = resource_path("pictures", filename)
        if os.path.exists(path):
            img = pygame.image.load(path).convert_alpha()
            new_w = int(img.get_width() * scale_factor)
            new_h = int(img.get_height() * scale_factor)
            gs.GASTER_IMAGES[part] = pygame.transform.smoothscale(img, (new_w, new_h))

    # Selels is a portrait assembled from independently exported transparent
    # layers. Crop the actual connected artwork so every piece scales from the
    # same normalized character coordinate system instead of stretching the
    # 1024x683 export canvases over the board.
    gs.SELELS_IMAGES.clear()
    selels_crops = {
        "body": ("Seles.png", None),
        "left_eye": ("seles_eye_left.png", (39, 128, 435, 301)),
        "right_eye": ("seles_eye_right.png", (585, 129, 975, 300)),
        "left_brow": ("seles_brow_left.png", (111, 562, 455, 639)),
        "right_brow": ("seles_brow_right.png", (570, 563, 916, 639)),
        "left_pupil": ("seles_pupils.png", (216, 361, 365, 499)),
        "right_pupil": ("seles_pupils.png", (629, 357, 778, 496)),
        "mouth_angry": ("seles_mouth_angry.png", (480, 311, 574, 346)),
        "mouth_neutral": ("seles_mouth_neutral.png", (469, 312, 550, 333)),
        "mouth_playful": ("seles_mouth_playful.png", (490, 329, 564, 383)),
        "mouth_sad": ("seles_mouth_sad.png", (481, 335, 527, 363)),
        "mouth_smile_1": ("seles_mouth_smile_1.png", (487, 311, 573, 341)),
        "mouth_smile_2": ("seles_mouth_smile_2.png", (472, 327, 555, 374)),
        "mouth_talking_1": ("seles_mouth_talking_1.png", (477, 292, 548, 346)),
        "mouth_talking_2": ("seles_mouth_talking_2.png", (479, 347, 554, 371)),
    }
    for key, (filename, crop) in selels_crops.items():
        path = PROJECT_ROOT / "pictures" / filename
        if not path.exists():
            continue
        try:
            source = pygame.image.load(str(path)).convert_alpha()
            if crop is not None:
                source = source.subsurface(pygame.Rect(
                    crop[0], crop[1], crop[2] - crop[0], crop[3] - crop[1]
                )).copy()
            gs.SELELS_IMAGES[key] = source
        except Exception as exc:
            print(f"[Selels Assets]> Не удалось загрузить {filename}: {exc}")

    gs.selels_voice_pool.clear()
    for filename in ("blip_seles_1.mp3", "blip_seles_2.mp3",
                     "blip_seles_3.mp3", "blip_seles_4.mp3"):
        sound_path = PROJECT_ROOT / "sounds" / filename
        if sound_path.exists():
            try:
                gs.selels_voice_pool.append(pygame.mixer.Sound(str(sound_path)))
            except Exception as exc:
                print(f"[Selels Audio]> Не удалось загрузить {filename}: {exc}")

    gs.selels_sounds.clear()
    laugh_path = PROJECT_ROOT / "sounds" / "s_laught.mp3"
    if laugh_path.exists():
        try:
            gs.selels_sounds["laugh"] = pygame.mixer.Sound(str(laugh_path))
        except Exception as exc:
            print(f"[Selels Audio]> Не удалось загрузить s_laught.mp3: {exc}")

    jdh_common_size = max(1, int(300 * scale_factor))
    for part in ["body", "body_talking1", "body_talking2", "left_brow", "right_brow", "left_eye", "right_eye"]:
        path = resource_path("pictures", f"jdh_{part}.png")
        if os.path.exists(path):
            img = pygame.image.load(path).convert_alpha()
            size = max(1, jdh_common_size + JDH_PART_SIZE_OFFSET.get(part, 0))
            gs.JDH_IMAGES[part] = pygame.transform.smoothscale(img, (size, size))

    ai_path = resource_path("pictures", "AI.png")
    if os.path.exists(ai_path):
        img = pygame.image.load(ai_path).convert_alpha()
        new_w = int(img.get_width())- 250
        new_h = int(img.get_height()) - 250
        gs.AI_IMAGES["body"] = pygame.transform.smoothscale(img, (max(1, new_w), max(1, new_h)))

# UI-шрифты
font_ui = load_app_font(16)
font_ui_bold = load_app_font(18, bold=True)
font_chess_hist = load_app_font(15)
gaster_font = load_app_font(18, bold=True)

# Шрифты интерфейса, которые раньше создавались прямо посреди ch.py.
FONT_ENGINE_STATUS = load_app_font(13)
FONT_PANEL_BTN = load_app_font(14)
GASTER_EMOJI_BASE_FONT = load_app_font(72, bold=True)
font_eval_num = load_app_font(12, bold=True)
custom_settings_font = load_app_font(20)
custom_settings_small_font = load_app_font(14)

MENU_FONT_TITLE = load_app_font(46, bold=True)
MENU_FONT_SUBTITLE = load_app_font(16)
MENU_FONT_SECTION = load_app_font(20, bold=True)
MENU_FONT_BTN = load_app_font(24, bold=True)
MENU_FONT_DESC = load_app_font(13)
MENU_FONT_FOOTER = load_app_font(13)
FONT_GAMEOVER_TITLE = load_app_font(56, bold=True)
FONT_GAMEOVER_SUB = load_app_font(18)
try:
    MENU_FIGURE_FONT = pygame.font.SysFont("Segoe UI Symbol", 46)
except Exception:
    MENU_FIGURE_FONT = load_app_font(46, bold=True)

FONT_REVIEW_TITLE = load_app_font(32, bold=True)
FONT_REVIEW_HEADER = load_app_font(20, bold=True)
FONT_REVIEW_LABEL = load_app_font(16)
FONT_REVIEW_VALUE = load_app_font(22, bold=True)
FONT_REVIEW_BTN = load_app_font(20, bold=True)
FONT_REVIEW_MOVE = load_app_font(18, bold=True)
FONT_REVIEW_SMALL = load_app_font(14)
FONT_REVIEW_NAV = load_app_font(22, bold=True)
FONT_REVIEW_RESULT = load_app_font(15, bold=True)
FONT_REVIEW_MOVE_BIG = load_app_font(22, bold=True)
FONT_REVIEW_SMALL_BIG = load_app_font(16)
FONT_REVIEW_NAV_BIG = load_app_font(26, bold=True)
font_emoji = pygame.font.SysFont("segoeuiemoji", 24)
font_emoji_small = pygame.font.SysFont("segoeuiemoji", 14)

def initialize_assets(force=False):
    """Load visual/audio assets once, even when both public entry points call us."""
    global _ASSETS_INITIALIZED
    if _ASSETS_INITIALIZED and not force:
        return
    load_and_scale_assets()
    gs.REVIEW_PIECE_IMAGES.clear()
    gs.REVIEW_BIG_PIECE_IMAGES.clear()
    for _p_sym, _p_img in gs.PIECE_IMAGES.items():
        gs.REVIEW_PIECE_IMAGES[_p_sym] = pygame.transform.smoothscale(_p_img, (REVIEW_SQ_SIZE, REVIEW_SQ_SIZE))
        gs.REVIEW_BIG_PIECE_IMAGES[_p_sym] = pygame.transform.smoothscale(_p_img, (REVIEW_BIG_SQ_SIZE, REVIEW_BIG_SQ_SIZE))
    _ASSETS_INITIALIZED = True
