"""Turn-based Deltarune-inspired Jevil boss fight.

A player turn is followed by one timed bullet-board attack. The heart is moved
with the arrow keys during enemy attacks. Sprite art is alpha-trimmed on load;
collision rectangles are derived from each rendered sprite's visible alpha bounds
so transparent off-center canvas padding cannot shift the hitbox.
"""
from __future__ import annotations

import array
import copy
import math
import random
import pygame
from src.core import game_state as gs
from src.core.settings import WIN_W, WIN_H, STATE_CATALOG, STATE_REVIEW, PROJECT_ROOT
from src.audio.assets import font_ui, font_ui_bold

# Deltarune-like layout at the project's 1200x800 resolution.
# The bullet board is deliberately square, with a compact TP gauge beside it.
ARENA = pygame.Rect(460, 153, 280, 280)
NORMAL_ARENA = tuple(ARENA)
FINAL_ARENA = (200, 30, 800, 700)   # Final Chaos: поле почти на весь экран
DELTARUNE_WHITE = (245, 245, 245)
DELTARUNE_GOLD = (255, 211, 66)
TP_BAR = pygame.Rect(14, ARENA.top, 18, ARENA.height)
MESSAGE_RECT = pygame.Rect(44, 493, 1112, 38)
COMMAND_PANEL = pygame.Rect(44, 540, 692, 220)
STATUS_PANEL = pygame.Rect(756, 540, 400, 220)

HEART_SPEED = 245.0
# === УРОН (по формуле Deltarune: AT * множитель - DF * 3, защита = 2/3) ===
JEVIL_AT = 10.0
JEVIL_DF = 5
PARTY_DF = 2
DAMAGE_SCALE = 1.0               # общий регулятор сложности: 0.75 - мягче
FINAL_CHAOS_DAMAGE = 40          # фиксированный, игнорирует AT/DF и защиту
FINAL_SLASH_DAMAGE = 75
# AT отряда: подобраны так, что идеальный удар даёт около 90 / 120 / 60.
PARTY_AT = {"KRIS": 14, "SUSIE": 18, "RALSEI": 10}
SUIT_BOMB_PATTERNS = ("heart_bombs", "club_bombs", "spade_bombs", "chaos_bombs")
INVULNERABLE_SECONDS = 1.0
JEVIL_MAX_HP = 3500
TP_MAX = 100
TP_GRAZE_GAIN = 0.5  # half the prior TP-per-graze rate to curb easy farming
CAROUSEL_II_SPEED_FACTOR = 0.3793125  # 15% slower than v6 (0.44625 * 0.85)
CAROUSEL_II_MOTION_FACTOR = 0.7225  # another 15% slower than v6 (0.85 * 0.85)

# Each phase opens with its unique attacks in order, then repeats them until
# HP/Tiredness unlocks the next phase. Phase 5 draws randomly from all phases.
PHASE_ATTACKS = {
    1: [
        {"name": "Five-Spade Attack", "pattern": "five_spades", "duration": 7.5, "interval": 0.65},
        {"name": "Spade Spirals", "pattern": "spade_spiral", "duration": 99.0, "interval": 99.0},
        {"name": "Heart Bombs", "pattern": "heart_bombs", "duration": 10.0, "interval": 0.66},
        {"name": "Spinning Scythes", "pattern": "scythes", "duration": 15.0, "interval": 99.0},
    ],
    2: [
        {"name": "Carousel", "pattern": "carousel", "duration": 12.0, "interval": 0.68},
        {"name": "Club Bombs", "pattern": "club_bombs", "duration": 10.0, "interval": 0.75},
        {"name": "Diamond Release", "pattern": "diamond_release", "duration": 10.0, "interval": 0.22},
        {"name": "Spade Spirals II", "pattern": "spade_spiral_random", "duration": 99.0, "interval": 99.0},
    ],
    3: [
        {"name": "Carousel II", "pattern": "carousel_ii", "duration": 12.0, "interval": 0.65},
        {"name": "Spade Bombs", "pattern": "spade_bombs", "duration": 9.0, "interval": 0.8},
        {"name": "Three-Club Attack", "pattern": "three_clubs", "duration": 4.5, "interval": 0.68},
        {"name": "Spinning Scythes II", "pattern": "scythes_ii", "duration": 9.0, "interval": 99.0},
    ],
    4: [
        {"name": "Diamond Tossing", "pattern": "diamond_toss", "duration": 9.0, "interval": 0.40},
        {"name": "Chaos Bomb", "pattern": "chaos_bombs", "duration": 10.0, "interval": 0.75},
        {"name": "Diamond Release II", "pattern": "diamond_release_slow", "duration": 8.0, "interval": 0.6},
        {"name": "Final Chaos", "pattern": "final_chaos", "duration": 18.0, "interval": 0.45},
    ],
}
# Exact names and effects for the 12-slot starter inventory. Items are reusable
# only while their count is positive; amounts are deliberately clear and tunable.
STARTER_ITEMS = [
    {"name": "Darkburger", "count": 3, "kind": "heal", "amount": 70, "desc": "Heals 70 HP."},
    {"name": "Spin Cake", "count": 1, "kind": "heal", "amount": 80, "desc": "Heals 80 HP."},
    {"name": "Top Cake", "count": 1, "kind": "team_heal", "amount": 160, "desc": "Heals the whole party by 160 HP."},
    {"name": "ReviveMint", "count": 2, "kind": "revive", "amount": 0.50, "desc": "Revives a downed ally at half HP."},
    {"name": "Club Sandwich", "count": 2, "kind": "team_heal", "amount": 30, "desc": "Heals all living allies by 30 HP."},
    {"name": "Heart Donut", "count": 2, "kind": "heal", "amount": 20, "desc": "Heals 20 HP."},
    {"name": "Choco Diamond", "count": 1, "kind": "heal", "amount": 80, "desc": "Heals 80 HP."},
    {"name": "Lancer Cookie", "count": 2, "kind": "heal", "amount": 22, "desc": "Heals 22 HP."},
    {"name": "Dark Candy", "count": 2, "kind": "heal", "amount": 40, "desc": "Heals 40 HP."},
    {"name": "Starfait", "count": 1, "kind": "heal", "amount": 70, "desc": "Heals 70 HP."},
    {"name": "Jelly Donut", "count": 2, "kind": "heal", "amount": 50, "desc": "Heals 50 HP."},
    {"name": "Glowshard", "count": 1, "kind": "tp", "amount": 50, "desc": "Restores 50% TP."},
]

# Sprite dimensions after transparent canvas trimming. They are maximum fitted sizes;
# every image preserves its own aspect ratio.
SPRITE_SIZES = {
    "side_pike": (38, 38), "side_heart": (28, 28), "side_romb": (34, 28),
    "side_tref": (30, 30), "tref_bullet": (30, 30), "bottom_attack": (28, 48),
    "dot_attack": (22, 22), "knife": (46, 46), "pony": (42, 36), "duck": (42, 36),
    "queen_bomb": (44, 44), "black_king_bomb": (48, 48),
    "rook_white_bomb": (48, 48), "rook_black_bomb": (48, 48),
}
_IMAGE_CACHE = {}
_HEART_SPRITE = None
_HEART_SPRITE_CHECKED = False
_GRAZE_SHELL_PIXELS = None
_DAMAGE_CHECK_SOURCE = None
_DAMAGE_CHECK_BOOSTED = None


def _sprite(key: str, size=None):
    """Load a cropped Jevil sprite, maintaining its visible center and aspect ratio."""
    if key == "red_knife":
        requested_size = tuple(size or (104, 104))
        cache_key = (key, requested_size)
        if cache_key in _IMAGE_CACHE:
            return _IMAGE_CACHE[cache_key]
        base = _sprite("knife", requested_size)
        if base is None:
            return None
        red_image = base.copy().convert_alpha()
        # Build a red-tinted variant of the existing knife sprite once, preserving
        # transparency and pixel-art outlines instead of requiring a new asset.
        for py in range(red_image.get_height()):
            for px in range(red_image.get_width()):
                r, g, b, alpha = red_image.get_at((px, py))
                if alpha == 0:
                    continue
                brightness = max(r, g, b)
                if brightness < 42:
                    color = (42, 0, 8, alpha)  # retain a dark outer contour
                elif brightness > 225:
                    color = (255, 188, 205, alpha)  # pale red highlight / edge
                else:
                    color = (max(178, brightness), min(38, g // 7), min(48, b // 5), alpha)
                red_image.set_at((px, py), color)
        _IMAGE_CACHE[cache_key] = red_image
        return red_image

    src = gs.JEVIL_IMAGES.get(key)
    if src is None and key == "queen_bomb":
        src = gs.JEVIL_PIECE_IMAGES.get("Q")
    elif src is None and key == "black_king_bomb":
        src = gs.JEVIL_PIECE_IMAGES.get("k")
    elif src is None and key == "rook_white_bomb":
        src = gs.JEVIL_PIECE_IMAGES.get("R")
    elif src is None and key == "rook_black_bomb":
        src = gs.JEVIL_PIECE_IMAGES.get("r")
    if src is None:
        return None
    size = size or SPRITE_SIZES.get(key, (32, 32))
    cache_key = (key, tuple(size))
    if cache_key not in _IMAGE_CACHE:
        visible = src.get_bounding_rect(min_alpha=1)
        if visible.width and visible.height:
            src = src.subsurface(visible).copy()
        sw, sh = src.get_size()
        max_w, max_h = size
        factor = min(max_w / max(1, sw), max_h / max(1, sh))
        target = (max(1, int(round(sw * factor))), max(1, int(round(sh * factor))))
        image = pygame.transform.smoothscale(src, target)
        # Re-trim after scaling; this prevents single-pixel antialias borders from
        # moving the visual center away from the position used by its hitbox.
        bounds = image.get_bounding_rect(min_alpha=1)
        if bounds.width and bounds.height:
            image = image.subsurface(bounds).copy()
        _IMAGE_CACHE[cache_key] = image
    return _IMAGE_CACHE[cache_key]


def _heart_sprite():
    """Load a user-provided heart sprite if present; otherwise draw a pixel heart."""
    global _HEART_SPRITE, _HEART_SPRITE_CHECKED
    if _HEART_SPRITE_CHECKED:
        return _HEART_SPRITE
    _HEART_SPRITE_CHECKED = True
    for filename in ("jevil_heart.png", "jevil-heart.png", "heart.png"):
        path = PROJECT_ROOT / "pictures" / filename
        if not path.exists():
            continue
        try:
            image = pygame.image.load(str(path)).convert_alpha()
            bounds = image.get_bounding_rect(min_alpha=1)
            if bounds.width and bounds.height:
                image = image.subsurface(bounds).copy()
            scale = min(24 / max(1, image.get_width()), 24 / max(1, image.get_height()))
            fitted = pygame.transform.smoothscale(
                image, (max(1, round(image.get_width() * scale)), max(1, round(image.get_height() * scale)))
            )
            tile = pygame.Surface((24, 24), pygame.SRCALPHA)
            tile.blit(fitted, fitted.get_rect(center=(12, 12)))
            _HEART_SPRITE = tile
            return _HEART_SPRITE
        except (pygame.error, ValueError):
            pass
    return None


def _draw_heart(surface, center, flashing=False):
    image = _heart_sprite()
    if image is not None:
        draw_image = image.copy()
        if flashing:
            draw_image.set_alpha(100)
        surface.blit(draw_image, draw_image.get_rect(center=center))
        return
    # Temporary pixel heart until the user adds a dedicated sprite.
    rows = (
        "001110011100", "011111111110", "111111111111", "111111111111",
        "111111111111", "011111111110", "001111111100", "000111111000",
        "000011110000", "000001100000", "000000000000", "000000000000",
    )
    color = (255, 105, 125) if flashing else (255, 0, 45)
    cell = 2
    left, top = int(center[0] - 12), int(center[1] - 12)
    for r, row in enumerate(rows):
        for c, pixel in enumerate(row):
            if pixel == "1":
                pygame.draw.rect(surface, color, (left + c * cell, top + r * cell, cell, cell))


def _damage_check_sound():
    """Return a cached +25%-amplitude copy of the chess check sound, if available."""
    global _DAMAGE_CHECK_SOURCE, _DAMAGE_CHECK_BOOSTED
    source = gs.SOUNDS.get("check") if hasattr(gs, "SOUNDS") else None
    if source is None:
        return None
    if source is _DAMAGE_CHECK_SOURCE and _DAMAGE_CHECK_BOOSTED is not None:
        return _DAMAGE_CHECK_BOOSTED

    boosted = None
    try:
        mixer_info = pygame.mixer.get_init()
        sample_format = mixer_info[1] if mixer_info else -16
        raw = source.get_raw()
        if sample_format == -16:
            samples = array.array("h")
            samples.frombytes(raw)
            if samples.itemsize == 2:
                for index, sample in enumerate(samples):
                    samples[index] = max(-32768, min(32767, round(sample * 1.25)))
                boosted = pygame.mixer.Sound(buffer=samples.tobytes())
        elif sample_format == -8:
            samples = array.array("b")
            samples.frombytes(raw)
            for index, sample in enumerate(samples):
                samples[index] = max(-128, min(127, round(sample * 1.25)))
            boosted = pygame.mixer.Sound(buffer=samples.tobytes())
        elif sample_format == 16:
            samples = array.array("H")
            samples.frombytes(raw)
            for index, sample in enumerate(samples):
                centered = sample - 32768
                samples[index] = max(0, min(65535, 32768 + round(centered * 1.25)))
            boosted = pygame.mixer.Sound(buffer=samples.tobytes())
        elif sample_format == 8:
            samples = array.array("B")
            samples.frombytes(raw)
            for index, sample in enumerate(samples):
                centered = sample - 128
                samples[index] = max(0, min(255, 128 + round(centered * 1.25)))
            boosted = pygame.mixer.Sound(buffer=samples.tobytes())
    except (pygame.error, ValueError, OverflowError):
        boosted = None

    _DAMAGE_CHECK_SOURCE = source
    _DAMAGE_CHECK_BOOSTED = boosted or source
    if _DAMAGE_CHECK_BOOSTED is not source:
        try:
            _DAMAGE_CHECK_BOOSTED.set_volume(1.0)
        except pygame.error:
            pass
    return _DAMAGE_CHECK_BOOSTED


class JevilBattle:
    def __init__(self):
        ARENA.update(NORMAL_ARENA)
        self.party = [
            {"name": "KRIS", "hp": 90, "max_hp": 90, "color": (70, 210, 255), "defending": False},
            {"name": "SUSIE", "hp": 110, "max_hp": 110, "color": (255, 100, 190), "defending": False},
            {"name": "RALSEI", "hp": 70, "max_hp": 70, "color": (100, 245, 140), "defending": False},
        ]
        self.inventory = [dict(item) for item in STARTER_ITEMS]
        # Attack order is deterministic; the attack_rng is used only for
        # projectile-pattern variation (for example, which spiral pike launches first).
        self.attack_rng = random.Random()
        self.phase5_attack_step = 0
        self.tp = 0.0
        self.boss_hp = JEVIL_MAX_HP
        self.tiredness = 0.0
        self.boss_phase = 1
        self.boss_defense = JEVIL_DF
        self.boss_attack = JEVIL_AT
        self.weaken_next_attack = False
        self.power_next_attack = False
        self.rapid_next_attack = False
        self.attack_interval_multiplier = 1.0
        self.enemy_attack_multiplier = 1.0
        self.invulnerability_for_attack = INVULNERABLE_SECONDS
        self.fakeout_pending = False
        self.final_after_fakeout = False
        self.fakeout_triggered = False
        self.phase_step = 0
        self.attack_number = 0
        self.current_attack = None
        self.mode = "command"  # command, act, item, item_target, fight_timing, attack_intro, attack, result
        self.attack_intro_remaining = 0.0
        self.caster_fx = None
        self.selected_command = 0
        self.submenu_index = 0
        self.item_target_index = 0
        self.selected_item_index = 0
        self.selected_magic_name = ""
        self.magic_target_index = 0
        self.actor_index = 0
        self.acted_this_turn = set()
        # Keep a reversible snapshot for each queued party action. Deltarune lets
        # the player press X to revisit the previous actor before the enemy turn.
        self._action_candidate_snapshot = None
        self._action_history = {}
        self.action_pose_overrides = {}
        self.turn_number = 1
        self.heart_x = float(ARENA.centerx)
        self.heart_y = float(ARENA.centery)
        self.invulnerable = 0.0
        # The Deltarune-style TP/graze shell remains visible briefly after the
        # SOUL comes close to a bullet without taking damage.
        self.graze_timer = 0.0
        self.total_elapsed = 0.0
        # Short fade-in from black smooths the handoff from chess into the boss fight.
        self.battle_fade_elapsed = 0.0
        self.attack_elapsed = 0.0
        self.spawn_timer = 0.0
        self.projectiles = []
        self.pillars = []
        self.pattern_spawn_count = 0
        self.carousel_finishing = False
        self.next_cleave_at = 0.55
        self.cleave_count = 0
        self.next_red_scythe_at = 0.45
        self.red_scythe_count = 0
        self.hit_target_cursor = 0
        self.finished = False
        self.won = False
        self.result = ""
        self.message = "JEVIL is ready to play!"
        self.message_timer = 0.0
        self.debug_hitboxes = False
        self.fight_cursor = 0.0
        self.fight_direction = 1.0
        self.fight_bar_rect = pygame.Rect(40, 693, 342, 22)
        self.command_rects = []
        self.submenu_rects = []
        self.party_card_rects = []
        self.spiral_direction = 1
        self.spiral_wave_count = 0
        self.spiral_launch_order = []
        self.spiral_launched_count = 0
        self.spiral_last_projectile = None
        self.spiral_base_angle = 0.0
        self.spiral_attack_done = False
        self.heart_cluster_serial = 0
        self.graze_sound_active = False
        self.graze_sound_channel = None
        self.hypnosis_fx_elapsed = 0.0
        self.hypnosis_fx_remaining = 0.0
        self.party_fade = 0.0
        self._battle_art = {}
        self.rude_buster_fx = None
        self.damage_numbers = []
        self._load_battle_art()

    def _load_battle_art(self):
        """Load the standalone phase portraits and party sprites shipped with the project."""
        # Some exported sprites contain an enormous transparent canvas with a
        # small number of stray opaque pixels. Crop those by the actual artwork
        # coordinates; regular character sprites still use their alpha bounds.
        visual_crops = {
            # (left, top, width, height) in the source PNG. These boxes were
            # measured against the colored connected artwork, not the canvas.
            "funny": (412, 398, 139, 132),
            "chaos": (474, 326, 149, 129),
            "ralsei": (408, 412, 119, 181),
            "ralsei_down": (411, 452, 142, 77),
        }
        for key, filename in {
            "funny": "jevil_funny.png", "chaos": "jevil_chaos.png",
            "kris": "kris.png", "susie": "susie.png", "ralsei": "ralsei.png",
            "kris_down": "kris_down.png", "susie_down": "susie_down.png",
            "ralsei_down": "ralsei_down.png",
            "kris_defend": "kris_defend.png", "kris_piruette": "kris_piruette.png",
            "ralsei_damage": "ralsei_damage.png",
            "rude_buster": "rude busters.webp",
        }.items():
            path = PROJECT_ROOT / ("pictures" if key not in ("funny", "chaos") else "") / filename
            if path.exists():
                try:
                    image = pygame.image.load(str(path)).convert_alpha()
                    if key in visual_crops:
                        crop = pygame.Rect(*visual_crops[key]).clip(image.get_rect())
                        if crop.width and crop.height:
                            image = image.subsurface(crop).copy()
                    else:
                        bounds = image.get_bounding_rect(min_alpha=1)
                        if bounds.width and bounds.height:
                            image = image.subsurface(bounds).copy()
                    self._battle_art[key] = image
                except (pygame.error, ValueError):
                    pass

    def _play_battle_sound(self, key):
        sound = (gs.JEVIL_SOUNDS.get(key) if hasattr(gs, "JEVIL_SOUNDS") else None)
        if sound is None and hasattr(gs, "SOUNDS"):
            sound = gs.SOUNDS.get(key)
        if sound is not None:
            try:
                sound.play()
            except pygame.error:
                pass

    def _update_graze_sound(self, grazing):
        """Loop the TP/check cue for as long as any projectile is in graze range."""
        if grazing and not self.graze_sound_active:
            # A short battle-only pulse includes a brief pause between ticks,
            # avoiding the machine-gun cadence without changing chess-check audio.
            sound = None
            if hasattr(gs, "JEVIL_SOUNDS"):
                sound = gs.JEVIL_SOUNDS.get("graze")
            if sound is None and hasattr(gs, "SOUNDS"):
                sound = gs.SOUNDS.get("check")
            if sound is not None:
                try:
                    self.graze_sound_channel = sound.play(loops=-1)
                    # If every mixer channel is occupied, force-acquire one so
                    # TP farming remains audible instead of silently failing.
                    if self.graze_sound_channel is None:
                        self.graze_sound_channel = pygame.mixer.find_channel(force=True)
                        if self.graze_sound_channel is not None:
                            self.graze_sound_channel.play(sound, loops=-1)
                except pygame.error:
                    self.graze_sound_channel = None
            self.graze_sound_active = self.graze_sound_channel is not None
        elif not grazing and self.graze_sound_active:
            if self.graze_sound_channel is not None:
                try:
                    self.graze_sound_channel.stop()
                except pygame.error:
                    pass
            self.graze_sound_channel = None
            self.graze_sound_active = False

    @property
    def heart_rect(self):
        # Keep the collision region a little smaller than the 24x24 visible heart.
        return pygame.Rect(round(self.heart_x - 6), round(self.heart_y - 6), 12, 12)

    @property
    def graze_rect(self):
        """TP-graze area, matched to the larger pixel-heart outline on screen."""
        # 54x44 px around a 24px SOUL: large enough to read as a graze radius,
        # without making the corners of an oversized square visually misleading.
        return self.heart_rect.inflate(62, 52)

    @property
    def living_indices(self):
        return [i for i, member in enumerate(self.party) if member["hp"] > 0]

    @property
    def current_actor(self):
        living = self.living_indices
        if not living:
            return 0
        while self.actor_index < len(self.party):
            if self.actor_index in living and self.actor_index not in self.acted_this_turn:
                return self.actor_index
            self.actor_index += 1
        return living[-1]

    def _commands_for_actor(self):
        """Only Kris receives ACT/SPARE; Susie and Ralsei get their own MAGIC menu."""
        actor = self.party[self.current_actor]
        if actor["name"] == "KRIS":
            return ("FIGHT", "ACT", "ITEM", "DEFEND", "SPARE")
        return ("FIGHT", "MAGIC", "ITEM", "DEFEND")

    def _magic_options(self):
        actor = self.party[self.current_actor]
        if actor["name"] == "SUSIE":
            return [
                {"name": "Rude Buster", "enabled": self.tp >= 50,
                 "hint": "Costs 50% TP; a heavy dark attack."},
                {"name": "Back", "enabled": True, "hint": "Return to commands."},
            ]
        if actor["name"] == "RALSEI":
            injured = any(m["hp"] > 0 and m["hp"] < m["max_hp"] for m in self.party)
            return [
                {"name": "Heal Prayer", "enabled": self.tp >= 32 and injured,
                 "hint": "Costs 32% TP; restores 32 HP to one ally."},
                {"name": "Pacify", "enabled": self.tiredness >= 9,
                 "hint": "Available once Jevil is tired enough."},
                {"name": "Back", "enabled": True, "hint": "Return to commands."},
            ]
        return [{"name": "Back", "enabled": True, "hint": "Return to commands."}]

    def _set_message(self, text, seconds=2.2):
        self.message = text
        self.message_timer = float(seconds)

    def _gain_tp(self, amount):
        self.tp = max(0.0, min(float(TP_MAX), self.tp + float(amount)))

    def _jevil_screen_anchor(self):
        """Return the approximate current screen position of the visible Jevil sprite."""
        period = 0.82
        hop_phase = (self.total_elapsed % period) / period
        facing_left = int(self.total_elapsed / period) % 2 == 1
        if self.boss_phase > 1:
            bob = -24.0 * math.sin(math.pi * hop_phase)
            hop_x = (18.0 if facing_left else -18.0) * math.sin(math.pi * hop_phase)
        else:
            bob = -21.0 * math.sin(math.pi * hop_phase)
            hop_x = (12.0 if facing_left else -12.0) * math.sin(math.pi * hop_phase)
        return (float(ARENA.right + 150 + hop_x), float(ARENA.centery - 3 + bob))

    def _add_damage_number(self, damage):
        x, y = self._jevil_screen_anchor()
        self.damage_numbers.append({
            "text": str(int(damage)), "x": x + math.sin(self.total_elapsed * 12.3) * 8.0,
            "y": y - 58.0, "age": 0.0, "duration": 1.0,
        })

    def _start_rude_buster_fx(self, damage):
        source = (float(ARENA.left - 80), float(ARENA.centery))
        target = self._jevil_screen_anchor()
        self.rude_buster_fx = {
            "age": 0.0, "duration": 0.62, "start": source,
            "target": target, "damage": int(damage),
        }

    def _update_combat_fx(self, dt):
        """Advance the Rude Buster trail and floating damage readouts."""
        for number in self.damage_numbers:
            number["age"] += dt
        self.damage_numbers = [n for n in self.damage_numbers if n["age"] < n["duration"]]
        if self.rude_buster_fx is not None:
            self.rude_buster_fx["age"] += dt
            if self.rude_buster_fx["age"] >= self.rude_buster_fx["duration"]:
                self._add_damage_number(self.rude_buster_fx["damage"])
                self.rude_buster_fx = None

    def _heal(self, index, amount):
        member = self.party[index]
        if member["hp"] > 0:
            before = member["hp"]
            member["hp"] = min(member["max_hp"], member["hp"] + int(amount))
            return member["hp"] - before
        return 0

    _ACTION_SNAPSHOT_FIELDS = (
        "party", "inventory", "tp", "boss_hp", "tiredness", "boss_defense", "boss_attack",
        "action_pose_overrides", "rude_buster_fx", "damage_numbers",
        "weaken_next_attack", "power_next_attack", "rapid_next_attack",
        "attack_interval_multiplier", "enemy_attack_multiplier",
        "fakeout_pending", "final_after_fakeout", "fakeout_triggered",
        "phase_step", "phase5_attack_step", "attack_number", "turn_number", "boss_phase",
        "message", "message_timer", "actor_index", "acted_this_turn", "selected_command",
        "submenu_index", "selected_item_index", "item_target_index", "selected_magic_name",
        "magic_target_index", "mode", "current_attack", "result", "finished", "won",
    )

    def _capture_action_snapshot(self):
        """Copy only reversible game state; SDL surfaces/channels are never copied."""
        snapshot = {name: copy.deepcopy(getattr(self, name))
                    for name in self._ACTION_SNAPSHOT_FIELDS}
        snapshot["actor_index"] = int(self.current_actor)
        return snapshot

    def _restore_action_snapshot(self, snapshot):
        """Undo one queued action and return to the acting party member's command row."""
        actor = int(snapshot["actor_index"])
        for name in self._ACTION_SNAPSHOT_FIELDS:
            setattr(self, name, copy.deepcopy(snapshot[name]))
        # Drop this action and any actions after it; earlier party actions stay committed.
        self._action_history = {index: state for index, state in self._action_history.items()
                                if index < actor}
        self._action_candidate_snapshot = None
        self.mode = "command"
        self.selected_command = max(0, min(self.selected_command,
                                           len(self._commands_for_actor()) - 1))
        self._set_message("Choose a different action.", 1.2)

    def _advance_actor(self):
        if self.finished:
            return
        snapshot = self._action_candidate_snapshot
        actor = int(snapshot["actor_index"]) if snapshot is not None else self.current_actor
        if snapshot is not None:
            self._action_history[actor] = snapshot
            self._action_candidate_snapshot = None
        if actor < len(self.party):
            self.acted_this_turn.add(actor)
        living = self.living_indices
        if not living:
            self.finish_battle(False)
            return
        remaining = [i for i in living if i not in self.acted_this_turn]
        if not remaining:
            self._start_enemy_attack()
            return
        self.actor_index = min(remaining)
        self.mode = "command"
        self.selected_command = 0
        self.submenu_index = 0

    def _start_enemy_attack(self):
        # Actions are no longer editable once the enemy turn begins.
        self._action_candidate_snapshot = None
        self._action_history.clear()
        self.current_attack = self._choose_next_attack()
        self.attack_number += 1
        if self.weaken_next_attack:
            self.enemy_attack_multiplier = 0.70
        elif self.power_next_attack:
            self.enemy_attack_multiplier = 1.25
        else:
            self.enemy_attack_multiplier = 1.0
        self.weaken_next_attack = False
        self.power_next_attack = False
        if self.boss_phase >= 5:
            self.boss_attack = min(11.0, self.boss_attack + 0.5)
            if self.boss_defense > -10:
                self.boss_defense -= 3
        # Pirouette's rapid effect changes shot cadence, never projectile speed.
        self.attack_interval_multiplier = 0.70 if self.rapid_next_attack else 1.0
        # The SOUL always gets a full second of invulnerability after a hit,
        # including in attacks modified to be faster.
        self.invulnerability_for_attack = INVULNERABLE_SECONDS
        self.rapid_next_attack = False
        ARENA.update(FINAL_ARENA if self.current_attack["pattern"] == "final_chaos" else NORMAL_ARENA)
        # Reveal the arena first, let the player register the pattern, then start it.
        self.mode = "attack_intro"
        self.attack_intro_remaining = 0.68
        if self.current_attack["pattern"] in ("scythes", "scythes_ii"):
            # Give the crescent and Jevil telegraph a little more time to read.
            self.attack_intro_remaining += 0.2
        self.attack_elapsed = 0.0
        self.spawn_timer = 0.22
        self.caster_fx = None
        self.scythe_intro_fx = None
        self.pattern_spawn_count = 0
        self.carousel_finishing = False
        self.next_cleave_at = 0.55
        self.cleave_count = 0
        self.next_red_scythe_at = 0.45
        self.red_scythe_count = 0
        if self.current_attack["pattern"] in ("spade_spiral", "spade_spiral_fast", "spade_spiral_random"):
            self.spiral_wave_count = 0
            self.spiral_launch_order = []
            self.spiral_launched_count = 0
            self.spiral_last_projectile = None
            # Keep the ring geometry and rotational direction fixed. The lead pike
            # is randomized per wave in _spawn_spiral, changing the pattern's start
            # without changing the deterministic attack sequence.
            self.spiral_base_angle = 0.0
            self.spiral_attack_done = False
            self.spiral_direction = 1
        else:
            self.spiral_attack_done = False
        self.projectiles.clear()
        self.pillars.clear()
        self.invulnerable = max(self.invulnerable, 0.2)
        self.heart_x = float(ARENA.centerx)
        self.heart_y = float(ARENA.centery + 12)
        pattern = self.current_attack["pattern"]
        if pattern == "final_chaos":
            self._set_message("Something terrible is coming...!", 2.4)
        elif pattern == "diamond_release_slow":
            # Phase 4, attack 3: Jevil's exhausted line from the original.
            self._set_message("ENOUGH!! YOU KIDS TIRED ME UP!!", 2.6)
        elif pattern in ("carousel", "carousel_ii"):
            self._set_message("I CAN DO ANYTHING!!", 2.2)
            anything_sound = gs.JEVIL_SOUNDS.get("anything")
            if anything_sound is not None:
                try:
                    anything_sound.play()
                except pygame.error:
                    pass
        else:
            self._set_message(f"JEVIL used {self.current_attack['name']}!", 1.8)

        # Scythe attacks telegraph the signature crescent and Jevil on the right
        # side before the orbiting knives enter the arena.
        if self.current_attack["pattern"] in ("scythes", "scythes_ii"):
            self.scythe_intro_fx = {"age": 0.0, "duration": 1.35}
            self.caster_fx = {"x": float(ARENA.right + 105),
                              "y": float(ARENA.centery - 10),
                              "side": "right", "age": 0.0, "duration": 1.55}
            sound = gs.JEVIL_SOUNDS.get("metamorphosis")
            if sound is not None:
                try:
                    sound.play()
                except pygame.error:
                    pass

        # The spoken CHAOS, CHAOS cue belongs to the opening Five-Spade volley.
        if (self.current_attack["pattern"] == "five_spades"
                and not getattr(self, "chaos_intro_played", False)):
            self.chaos_intro_played = True
            sound = gs.JEVIL_SOUNDS.get("chaos")
            if sound is not None:
                try:
                    sound.play()
                except pygame.error:
                    pass

    def _choose_next_attack(self):
        # At <=15% HP the original fight skips to a fakeout immediately before
        # Final Chaos. Keep that sequence even if earlier phase patterns were skipped.
        if self.fakeout_pending:
            self.fakeout_pending = False
            self.final_after_fakeout = True
            return {"name": "Jevil's Fakeout", "pattern": "fakeout", "duration": 1.7,
                    "interval": 99.0, "phase": 4}
        if self.final_after_fakeout:
            self.final_after_fakeout = False
            self.boss_phase = 4
            self.phase_step = 4
            return dict(PHASE_ATTACKS[4][3], phase=4)

        # Canonical phase gates: 80%, 60%, and 40% HP, or sufficient tiredness.
        desired_phase = 1
        if self.boss_hp <= 2800 or self.tiredness >= 2:
            desired_phase = 2
        if self.boss_hp <= 2100 or self.tiredness >= 4:
            desired_phase = 3
        if self.boss_hp <= 1400 or self.tiredness >= 6:
            desired_phase = 4
        if desired_phase > self.boss_phase:
            current_phase_attacks = PHASE_ATTACKS.get(self.boss_phase, [])
            if self.phase_step >= len(current_phase_attacks):
                # Move one phase at a time, even if damage crossed multiple HP
                # thresholds. This preserves the full, readable attack sequence.
                self.boss_phase = min(desired_phase, self.boss_phase + 1)
                self.phase_step = 0

        if self.boss_phase <= 3:
            attacks = PHASE_ATTACKS[self.boss_phase]
            chosen = attacks[self.phase_step % len(attacks)]
            self.phase_step += 1
            return dict(chosen, phase=self.boss_phase)

        if self.boss_phase == 4:
            attacks = PHASE_ATTACKS[4]
            if self.phase_step < len(attacks):
                chosen = attacks[self.phase_step]
                self.phase_step += 1
                return dict(chosen, phase=4)
            self.boss_phase = 5
        # Phase 5: any attack except Final Chaos, Chaos Bomb three times likelier.
        pool = [a for phase in (1, 2, 3, 4) for a in PHASE_ATTACKS[phase]
                if a["pattern"] != "final_chaos"]
        previous = (self.current_attack or {}).get("name")
        pool = [a for a in pool if a["name"] != previous]
        weights = [3 if a["pattern"] == "chaos_bombs" else 1 for a in pool]
        return dict(self.attack_rng.choices(pool, weights)[0], phase=5)

    def _spawn(self, sprite_key, x, y, vx, vy, *, size=None, rotation=0.0,
               rotation_speed=None, curve_amp=0.0, curve_freq=0.0, phase=0.0, damage=0,
               hit_scale=0.76, gravity=0.0, split_at=None, split_key=None,
               split_count=4, split_speed=155.0, split_pattern="radial",
               split_spread=0.34, orbit_radius=None, orbit_speed=0.0,
               orbit_direction=1.0, orbit_angle=None, orbit_pulse=False,
               orbit_min_radius=0.0, orbit_max_radius=0.0, orbit_pulse_speed=2.7,
               pillar_on_split=False, pillar_width=35, launch_delay=0.0,
               draw_outside_arena=False, fade_in_duration=0.0, wave_id=None,
               synchronized_launch=False, backstep_distance=0.0, backstep_start=0.0,
               backstep_duration=0.12, cluster_id=None, cluster_start_x=None,
               cluster_start_y=None, cluster_offset=0.0, cluster_radius=18.0,
               cluster_angular_speed=2.6, preserve_until_split=False,
               shrink_start_scale=1.0, shrink_duration=0.0,
               screen_lifetime=False):
        image = _sprite(sprite_key, size)
        if image is None:
            return
        self.projectiles.append({
            "key": sprite_key, "image": image,
            "x": float(x), "y": float(y), "origin_x": float(x),
            "origin_y": float(y), "spawn_x": float(x), "spawn_y": float(y),
            "vx": float(vx), "vy": float(vy), "age": 0.0,
            "rotation": float(rotation),
            # Most boss projectiles can spin; Five-Spade sets this to zero so
            # each pike keeps its launch angle for the entire straight flight.
            "rotation_speed": (self.attack_rng.choice((-1, 1)) * self.attack_rng.uniform(100, 220)
                               if rotation_speed is None else float(rotation_speed)),
            "curve_amp": float(curve_amp), "curve_freq": float(curve_freq),
            "phase": float(phase), "damage": int(damage),
            "hit_scale": float(hit_scale), "gravity": float(gravity),
            "distance_flown": 0.0,
            "split_at": split_at, "split_key": split_key,
            "split_count": int(split_count), "split_speed": float(split_speed),
            "split_pattern": str(split_pattern), "split_spread": float(split_spread),
            "orbit_radius": None if orbit_radius is None else float(orbit_radius),
            "orbit_angle": (math.atan2(float(y) - ARENA.centery, float(x) - ARENA.centerx)
                            if orbit_angle is None else float(orbit_angle)),
            "orbit_speed": float(orbit_speed), "orbit_direction": float(orbit_direction),
            "orbit_pulse": bool(orbit_pulse),
            "orbit_min_radius": max(0.0, float(orbit_min_radius)),
            "orbit_max_radius": max(0.0, float(orbit_max_radius)),
            "orbit_pulse_speed": max(0.01, float(orbit_pulse_speed)),
            "pillar_on_split": bool(pillar_on_split), "pillar_width": int(pillar_width),
            "launch_delay": max(0.0, float(launch_delay)), "grazed": False,
            "fade_in_duration": max(0.0, float(fade_in_duration)),
            "wave_id": wave_id, "entered_arena": False,
            "synchronized_launch": bool(synchronized_launch),
            "backstep_distance": max(0.0, float(backstep_distance)),
            "backstep_start": max(0.0, float(backstep_start)),
            "backstep_duration": max(0.01, float(backstep_duration)),
            # Draw this projectile beyond the arena edges as well as inside it.
            "draw_outside_arena": bool(draw_outside_arena),
            "cluster_id": cluster_id,
            "cluster_start_x": float(x if cluster_start_x is None else cluster_start_x),
            "cluster_start_y": float(y if cluster_start_y is None else cluster_start_y),
            "cluster_offset": float(cluster_offset),
            "cluster_radius": float(cluster_radius),
            "cluster_angular_speed": float(cluster_angular_speed),
            "preserve_until_split": bool(preserve_until_split),
            # Rook pike bursts are intentionally allowed to travel outside ARENA.
            # Screen-based lifetime avoids the old arena-expanded-box culling bug.
            "screen_lifetime": bool(screen_lifetime),
            "shrink_start_scale": max(0.01, float(shrink_start_scale)),
            "shrink_duration": max(0.0, float(shrink_duration)),
        })

    def _spawn_five_spades(self):
        """Spawn a synchronized five-pike volley, telegraph it, then fly together."""
        # Alternate sides and use a fixed vertical lane sequence so every opening
        # volley is predictable. Aim still snapshots the SOUL's position at launch.
        side = "left" if self.pattern_spawn_count % 2 == 0 else "right"
        source_x = ARENA.left - 58 if side == "left" else ARENA.right + 58
        lane_fractions = (0.22, 0.50, 0.78, 0.36, 0.64)
        lane = lane_fractions[self.pattern_spawn_count % len(lane_fractions)]
        source_y = ARENA.top + 24 + lane * (ARENA.height - 48)
        target_x, target_y = float(self.heart_x), float(self.heart_y)
        base_angle = math.atan2(target_y - source_y, target_x - source_x)
        speed = 183.4
        offsets_degrees = (0.0, 17.0, 34.0, -17.0, -34.0)
        # The whole five-pike volley starts moving immediately on the spawn frame.
        # Keep one shared launch time (zero) so all five travel together.
        launch_delay = 0.0

        self.caster_fx = {"x": float(source_x), "y": float(source_y),
                          "side": side, "age": 0.0, "duration": 0.62}
        sound = gs.JEVIL_SOUNDS.get("oh")
        if sound is not None:
            try:
                sound.play()
            except pygame.error:
                pass

        for offset_degrees in offsets_degrees:
            angle = base_angle + math.radians(offset_degrees)
            self._spawn("side_pike", source_x, source_y,
                        math.cos(angle) * speed, math.sin(angle) * speed,
                        rotation=-math.degrees(angle), rotation_speed=0.0,
                        curve_amp=0.0, curve_freq=0.0, gravity=0.0,
                        size=(25, 25), hit_scale=0.374,
                        launch_delay=launch_delay, synchronized_launch=True,
                        draw_outside_arena=True)

    def _spawn_aimed_triple(self, sprite_key, x, y, speed=170.0, spread=0.34):
        angle = math.atan2(self.heart_y - y, self.heart_x - x)
        for offset in (-spread, 0.0, spread):
            a = angle + offset
            self._spawn(sprite_key, x, y, math.cos(a) * speed, math.sin(a) * speed,
                        rotation=-math.degrees(a), size=(31, 31), hit_scale=0.70)

    def _spawn_spiral(self, fast=False, random_direction=False):
        """Spawn one fading circular party outside the arena and telegraph before launch."""
        count = 12
        # Keep the circular formation just outside the arena corners. The old 48 px
        # margin placed the pikes too far away; 18 px makes the attack feel tighter.
        radius = math.hypot(ARENA.width / 2, ARENA.height / 2) + 18.0
        # Keep the prior tuning (+5%, then +20%) and apply the requested
        # additional +20% relative to v14.
        speed = (150.0 if not fast else 178.0) * 1.05 * 1.20 * 1.20 * 1.20
        # Each pike starts only after the previous pike has travelled 30 px.
        # Since all pikes share the same speed, spacing launch times by 30/speed
        # produces that travel-distance gate without relying on frame-rate timing.
        delay_step = 30.0 / speed
        # The new spiral attack chooses a fresh rotation direction for each pack.
        # Existing spiral attacks keep their original fixed direction.
        if random_direction:
            # Pick a random direction for the opening batch, then reverse it for
            # every following batch so adjacent packs flow in opposite directions.
            if self.spiral_wave_count == 0:
                self.spiral_direction = self.attack_rng.choice((-1, 1))
            else:
                self.spiral_direction *= -1
        self.spiral_wave_count += 1
        wave_id = self.spiral_wave_count
        self.spiral_launched_count = 0
        self.spiral_launch_order = []
        self.spiral_last_projectile = None
        self.spiral_attack_done = False
        base_delay = 1.1
        # Keep the 12 spawn positions fixed, but pick a random position in that
        # ring to lead this wave. The launch queue then advances around the ring;
        # this changes which pike moves first without rotating the whole formation.
        start_index = self.attack_rng.randrange(count)

        for i in range(count):
            pike_index = (start_index + self.spiral_direction * i) % count
            angle = self.spiral_base_angle + math.tau * pike_index / count
            x = ARENA.centerx + math.cos(angle) * radius
            y = ARENA.centery + math.sin(angle) * radius
            vx, vy = -math.cos(angle) * speed, -math.sin(angle) * speed
            launch_delay = base_delay + i * delay_step
            self._spawn("side_pike", x, y, vx, vy,
                        rotation=-math.degrees(math.atan2(vy, vx)),
                        rotation_speed=0.0, curve_amp=0.0, curve_freq=0.0,
                        size=(51, 51), hit_scale=0.374,
                        launch_delay=launch_delay, synchronized_launch=True,
                        fade_in_duration=0.42, wave_id=wave_id,
                        backstep_distance=(9.0 if i == 0 else 0.0),
                        backstep_start=max(0.0, launch_delay - 0.30),
                        backstep_duration=0.12,
                        draw_outside_arena=True)
            self.spiral_launch_order.append(len(self.projectiles) - 1)

        self.spiral_last_projectile = self.projectiles[-count] if len(self.projectiles) >= count else None

    def _update_spiral_attack(self):
        """Queue the next ring once all pikes in the current ring have launched.

        The previous ring is allowed to keep crossing the arena while the next
        ring fades in and waits at its spawn points. This removes the long dead
        interval without making two pikes from one ring launch simultaneously.
        """
        pattern = self.current_attack["pattern"]
        fast = pattern == "spade_spiral_fast"
        random_direction = pattern == "spade_spiral_random"
        max_waves = 5 if random_direction else (4 if fast else 3)
        if self.spiral_wave_count == 0:
            self._spawn_spiral(fast=fast, random_direction=random_direction)
            return

        current_wave = [
            projectile for projectile in self.projectiles
            if projectile.get("wave_id") == self.spiral_wave_count
        ]
        if current_wave:
            launch_queue_finished = all(
                projectile.get("age", 0.0) >= projectile.get("launch_delay", 0.0)
                for projectile in current_wave
            )
            if launch_queue_finished and self.spiral_wave_count < max_waves:
                # Spawn and fade the next batch as soon as the previous batch has
                # moved off its spawn positions; its own 1.5s telegraph is preserved.
                self._spawn_spiral(fast=fast, random_direction=random_direction)
            return

        if self.spiral_wave_count < max_waves:
            # Recover safely if an entire batch was culled before the queue check.
            self._spawn_spiral(fast=fast, random_direction=random_direction)
        else:
            self.spiral_attack_done = not self.projectiles

    def _drop_bomb(self, suit, side_index):
        """Бомба падает сбоку от поля и взрывается на случайной высоте."""
        clearance = self.attack_rng.uniform(40.0, 90.0)
        x = (ARENA.left - 30 - clearance if side_index == 0
             else ARENA.right + 30 + clearance)
        target_y = self.attack_rng.uniform(ARENA.top + 40, ARENA.bottom - 30)
        sprite, size, split_key, count, speed, style = {
            "heart": ("queen_bomb", 44, "side_heart", 4, 178.0, "aimed_rotating_cluster"),
            "club": ("black_king_bomb", 48, "side_tref", 3, 220.0, "aimed_fan"),
            "spade": ("rook_black_bomb", 58, "side_pike", 10, 190.0, "radial"),
            "diamond": ("side_romb", 52, "side_romb", 3, 206.0, "aimed_line"),
        }[suit]
        self._spawn(sprite, x, ARENA.top - 46, 0.0, 200.0, size=(size, size),
                    rotation=0.0, rotation_speed=0.0, split_at=target_y,
                    split_key=split_key, split_count=count, split_speed=speed,
                    split_pattern=style, split_spread=math.radians(23.0),
                    hit_scale=0.68, draw_outside_arena=True, preserve_until_split=True)

    def _spawn_final_chaos(self, wave):
        """Дождь кос -> от краёв к центру -> центр -> края -> гигантская коса."""
        def blade(x):
            self._spawn("knife", x, ARENA.top - 46, 0.0, 400.0, size=(96, 116),
                        rotation=180, rotation_speed=0.0, hit_scale=0.60,
                        damage=FINAL_CHAOS_DAMAGE, split_at=ARENA.bottom - 30,
                        pillar_on_split=True, pillar_width=46)

        def pair(fraction):
            blade(ARENA.left + ARENA.width * fraction)
            blade(ARENA.right - ARENA.width * fraction)

        delay = 0.45
        if wave < 18:
            blade(self.attack_rng.uniform(ARENA.left + 45, ARENA.right - 45))
            if wave == 17:
                delay = 1.2
        elif wave < 22:
            pair((0.07, 0.18, 0.29, 0.40)[wave - 18])
            delay = 0.55
        elif wave == 22:
            blade(ARENA.centerx)
            delay = 0.9
        elif wave < 25:
            pair((0.07, 0.19)[wave - 23])
            delay = 1.0
        elif wave == 25:
            # Не долетает до низа: достаточно уйти в сторону или вниз.
            before = len(self.projectiles)
            self._spawn("knife", ARENA.centerx, ARENA.top - 60, 0.0, 190.0,
                        size=(480, 480), rotation=180, rotation_speed=0.0,
                        hit_scale=0.54, damage=FINAL_SLASH_DAMAGE,
                        draw_outside_arena=True)
            if len(self.projectiles) > before:
                self.projectiles[-1]["halt_y"] = ARENA.top + ARENA.height * 0.4
            delay = 99.0
        self.spawn_timer = delay

    def _spawn_wave(self, pattern):
        left, right = ARENA.left + 9, ARENA.right - 9
        top, bottom = ARENA.top + 10, ARENA.bottom - 10
        width, height = ARENA.size
        wave_index = self.pattern_spawn_count

        if pattern == "five_spades":
            # Alternating side volleys of five spades. The center one aims at the SOUL;
            # the other four fan away as they cross the square board.
            self._spawn_five_spades()
        elif pattern == "diamond_toss":
            # Jevil flickers between the two sides and fires one fast diamond per
            # appearance. Each shot snapshots the SOUL position at spawn time.
            # The lane cycle is varied but deterministic; sides alternate every shot.
            side = "left" if wave_index % 2 == 0 else "right"
            source_x = float(ARENA.left - 58 if side == "left" else ARENA.right + 58)
            lane_fractions = (0.22, 0.50, 0.78, 0.36, 0.64, 0.42, 0.58)
            lane = lane_fractions[(wave_index // 2) % len(lane_fractions)]
            source_y = float(ARENA.top + 24 + lane * (ARENA.height - 48))
            target_angle = math.atan2(self.heart_y - source_y, self.heart_x - source_x)
            romb_speed = 340.0

            # Keep the apparition shorter than its 0.3-second firing cadence so
            # Jevil visibly pops in, launches one projectile, and disappears.
            self.caster_fx = {
                "x": source_x, "y": source_y, "side": side,
                "age": 0.0, "duration": 0.24,
            }
            # The side-teleport volleys use the original OH! cue, once per apparition.
            self._play_battle_sound("oh")
            self._spawn(
                "side_romb", source_x, source_y,
                math.cos(target_angle) * romb_speed,
                math.sin(target_angle) * romb_speed,
                size=(34, 29), rotation=-math.degrees(target_angle),
                rotation_speed=0.0, hit_scale=0.68,
                draw_outside_arena=True, screen_lifetime=True,
                synchronized_launch=True,
            )
        elif pattern in ("spade_spiral", "spade_spiral_fast", "spade_spiral_random"):
            self._spawn_spiral(
                fast=(pattern == "spade_spiral_fast"),
                random_direction=(pattern == "spade_spiral_random"),
            )
        elif pattern in ("heart_bombs", "club_bombs", "spade_bombs"):
            self._drop_bomb(pattern.split("_")[0], wave_index % 2)
        elif pattern == "chaos_bombs":
            # Все четыре бомбы вперемешку, по разу в каждой четвёрке.
            if wave_index % 4 == 0:
                self.chaos_bag = self.attack_rng.sample(("heart", "club", "spade", "diamond"), 4)
            self._drop_bomb(self.chaos_bag[wave_index % 4], self.attack_rng.randrange(2))
        elif pattern in ("scythes", "scythes_ii"):
            # Four scythes emerge from the center, orbit in a rotating formation,
            # and pulse together between the center and the arena's edges.
            direction = self.attack_rng.choice((-1.0, 1.0))
            # The larger sprites reach just beyond the arena border at full extension.
            # Sprite dimensions (and thus the pixel hitbox dimensions) are 50% larger.
            max_radius = min(width, height) * 0.60  # briefly carry the blades beyond the arena edge
            for i in range(4):
                angle = math.tau * i / 4
                self._spawn(
                    "knife", ARENA.centerx, ARENA.centery, 0, 0,
                    size=(69, 69), rotation=math.degrees(angle), hit_scale=0.64,
                    orbit_radius=0.0, orbit_speed=1.953, orbit_direction=direction,
                    orbit_angle=angle, orbit_pulse=True, orbit_min_radius=1.0,
                    orbit_max_radius=max_radius, orbit_pulse_speed=2.673,  # 25% slower pulse (33% longer full cycle)
                    draw_outside_arena=True,
                )
        elif pattern in ("pony_carousel", "carousel", "carousel_ii"):
            # Each formation is a VERTICAL column of three horses. The first call
            # pre-fills the arena; each later call emits exactly one new column at
            # the left edge. The attack updater calls this on a fixed timer until
            # the 15-second attack window ends, so the parade is continuously fed.
            second_carousel = pattern == "carousel_ii"
            track_left = float(ARENA.left - 66)
            track_length = float(ARENA.width + 132)
            column_gap = 102.0
            speed = (112.0 * 1.44 * 1.30 * 1.25 * CAROUSEL_II_SPEED_FACTOR) if second_carousel else (104.0 * 1.44 * 1.30 * 1.25 * 1.30)
            # Carousel II has a shorter spatial wavelength than the first version
            # and larger vertical travel. The first carousel keeps its own curve.
            wavelength = 282.0 if second_carousel else 380.0
            wave_number = math.tau / wavelength
            curve_amp = 56.0 if second_carousel else 39.0
            curve_modulation = 5.0 if second_carousel else 7.0

            initial_column_count = max(2, int(math.ceil(track_length / column_gap)))
            if wave_index == 0:
                # The initial formation can already overlap the SOUL when it appears.
                # Grant a short grace period once, rather than renewing it for every
                # incoming column (which would make the whole carousel invulnerable).
                self.invulnerable = max(self.invulnerable, 0.5)
                # Fill the visible track at attack start so there are no initial gaps.
                start_offsets = [column * column_gap for column in range(initial_column_count)]
            else:
                # New columns keep entering at a regular cadence until the attack ends.
                start_offsets = [0.0]

            for start_offset in start_offsets:
                start_x = track_left + start_offset
                if wave_index == 0:
                    column_index = int(round(start_offset / column_gap))
                else:
                    column_index = initial_column_count + wave_index - 1
                # Carousel II alternates complete horse and duck columns; no mixed column.
                column_key = "duck" if second_carousel and column_index % 2 == 1 else "pony"
                for row in range(3):
                    sprite_key = column_key
                    if gs.JEVIL_IMAGES.get(sprite_key) is None:
                        sprite_key = "pony" if gs.JEVIL_IMAGES.get("pony") is not None else (
                            "duck" if gs.JEVIL_IMAGES.get("duck") is not None else "side_tref"
                        )
                    sprite_size = (72, 60)  # sprites and hitboxes are 1.5x baseline
                    sprite_image = _sprite(sprite_key, sprite_size)
                    if sprite_image is None:
                        continue
                    sprite_half_height = sprite_image.get_height() / 2.0
                    if row == 0:
                        y = ARENA.top + sprite_half_height
                    elif row == 1:
                        y = ARENA.centery
                    else:
                        y = ARENA.bottom - sprite_half_height
                    row_offset = y - ARENA.centery

                    before_count = len(self.projectiles)
                    self._spawn(sprite_key, start_x, y, speed, 0.0,
                                rotation=0.0, rotation_speed=0.0,
                                size=sprite_size, hit_scale=0.43)
                    if len(self.projectiles) == before_count:
                        continue
                    animal = self.projectiles[-1]
                    is_duck_column = second_carousel and column_key == "duck"
                    # Carousel II alternates complete horse and duck columns.
                    # Vertical phase is species-driven in the updater, not tied to
                    # column spacing, so the two kinds move in clear opposition.
                    column_wavelength = 282.0 if second_carousel else wavelength
                    animal.update({
                        "pony_carousel": True,
                        "carousel_track_left": track_left,
                        "carousel_track_length": track_length,
                        "carousel_start_offset": start_offset,
                        "carousel_speed": speed,
                        "carousel_base_y": float(ARENA.centery),
                        "carousel_row_offset": row_offset,
                        "carousel_column_gap": column_gap,
                        "carousel_wave_number": math.tau / column_wavelength,
                        # In Carousel II both species share one amplitude envelope;
                        # the opposite phase below then places one species at the
                        # top exactly while the other is at the bottom.
                        "carousel_curve_amp": (62.0 if second_carousel else curve_amp),
                        "carousel_curve_modulation": (4.0 if second_carousel else curve_modulation),
                        "carousel_curve_kind": "duck" if is_duck_column else "horse",
                        "carousel_column_index": column_index,
                        "carousel_y_phase": 0.0 if second_carousel else -0.2,
                    })
        elif pattern in ("diamond_release", "diamond_release_slow"):
            # Diamonds shoot straight up from random points below the board.
            speed = 154 if pattern == "diamond_release" else 96
            count = 2 if pattern == "diamond_release" else 1
            for _ in range(count):
                x = self.attack_rng.uniform(left + 18, right - 18)
                self._spawn("side_romb", x, bottom + 8, self.attack_rng.uniform(-10, 10), -speed,
                            rotation=0, size=(34, 29), hit_scale=0.68)
        elif pattern == "three_clubs":
            # Three quick 3-way bursts from alternating edges, aimed at the SOUL's old position.
            if wave_index < 3:
                edge_id = (wave_index + self.attack_number) % 4
                if edge_id == 0:
                    x, y = left, self.attack_rng.uniform(top + 25, bottom - 25)
                elif edge_id == 1:
                    x, y = right, self.attack_rng.uniform(top + 25, bottom - 25)
                elif edge_id == 2:
                    x, y = self.attack_rng.uniform(left + 25, right - 25), top
                else:
                    x, y = self.attack_rng.uniform(left + 25, right - 25), bottom
                self._spawn_aimed_triple("side_tref", x, y, speed=226, spread=0.32)
        elif pattern == "fakeout":
            # A deliberate lull immediately before Final Chaos.
            pass
        elif pattern == "final_chaos":
            self._spawn_final_chaos(wave_index)
        self.pattern_spawn_count += 1

    def _try_hit_party_member(self, key="", fixed=0):
        # Deltarune uses the dedicated hurt cue for party damage, not chess check.
        self._play_battle_sound("hurt")
        living = self.living_indices
        if not living:
            self.finish_battle(False)
            return
        target_index = living[self.hit_target_cursor % len(living)]
        self.hit_target_cursor += 1
        target = self.party[target_index]
        applied = self._hit_damage(target, key, fixed)
        # Final Chaos всегда сначала оставляет героя на 1 HP.
        if fixed and target["hp"] > 1:
            applied = min(applied, target["hp"] - 1)
        target["hp"] -= applied
        if target["hp"] <= 0:
            target["hp"] = -(target["max_hp"] // 2)   # DOWN, как в оригинале
        self._set_message(f"{target['name']} took {applied} damage!", 0.85)
        if not self.living_indices:
            self.finish_battle(False)

    def _hit_damage(self, target, key, fixed):
        if fixed:
            return max(1, math.ceil(fixed * DAMAGE_SCALE))
        if key in ("knife", "red_knife"):
            factor = 6
        elif self.current_attack["pattern"] in SUIT_BOMB_PATTERNS:
            factor = 4
        else:
            factor = 5
        raw = self.boss_attack * self.enemy_attack_multiplier * factor - PARTY_DF * 3
        if target["defending"]:
            raw = raw * 2 / 3
        return max(1, math.ceil(raw * DAMAGE_SCALE - 1e-9))

    def _recover_downed(self):
        """Павший восстанавливает 1/8 HP за ход и встаёт с 1/6 HP."""
        for member in self.party:
            if member["hp"] <= 0:
                member["hp"] += math.ceil(member["max_hp"] / 8)
                if member["hp"] > 0:
                    member["hp"] = math.ceil(member["max_hp"] / 6)

    def _update_attack(self, dt):
        self.attack_elapsed += dt
        self.spawn_timer -= dt
        if self.caster_fx is not None:
            self.caster_fx["age"] += dt
            if self.caster_fx["age"] >= self.caster_fx["duration"]:
                self.caster_fx = None
        if self.scythe_intro_fx is not None:
            self.scythe_intro_fx["age"] += dt
            if self.scythe_intro_fx["age"] >= self.scythe_intro_fx["duration"]:
                self.scythe_intro_fx = None
        self.invulnerable = max(0.0, self.invulnerable - dt)
        self.graze_timer = max(0.0, self.graze_timer - dt)

        keys = pygame.key.get_pressed()
        dx = float(bool(keys[pygame.K_RIGHT])) - float(bool(keys[pygame.K_LEFT]))
        dy = float(bool(keys[pygame.K_DOWN])) - float(bool(keys[pygame.K_UP]))
        if dx and dy:
            dx *= 0.70710678
            dy *= 0.70710678
        speed = HEART_SPEED
        if self.current_attack["pattern"] == "spade_spiral_random":
            speed *= 1.3
        elif self.current_attack["pattern"] == "final_chaos":
            speed *= 1.5
        self.heart_x += dx * speed * dt
        self.heart_y += dy * speed * dt
        self.heart_x = max(ARENA.left + 15, min(ARENA.right - 15, self.heart_x))
        self.heart_y = max(ARENA.top + 15, min(ARENA.bottom - 15, self.heart_y))

        pattern = self.current_attack["pattern"]
        carousel_patterns = ("pony_carousel", "carousel", "carousel_ii")
        if pattern in carousel_patterns:
            # Keep the parade emitting for two extra column intervals after the
            # nominal attack window. This preserves the regular spacing at the tail
            # instead of ending on an arbitrary fraction of the spawn cadence.
            second_carousel = pattern == "carousel_ii"
            carousel_column_speed = (112.0 * 1.44 * 1.30 * 1.25 * CAROUSEL_II_SPEED_FACTOR) if second_carousel else (104.0 * 1.44 * 1.30 * 1.25 * 1.30)
            column_gap = 102.0
            finish_at = float(self.current_attack["duration"]) + 2.0 * column_gap / carousel_column_speed
            if self.attack_elapsed >= finish_at:
                self.carousel_finishing = True

        if pattern in ("spade_spiral", "spade_spiral_fast", "spade_spiral_random"):
            self._update_spiral_attack()
        elif pattern in carousel_patterns:
            if self.spawn_timer <= 0 and not self.carousel_finishing:
                self._spawn_wave(pattern)
                second_carousel = pattern == "carousel_ii"
                column_gap = 102.0
                speed = (112.0 * 1.44 * 1.30 * 1.25 * CAROUSEL_II_SPEED_FACTOR) if second_carousel else (104.0 * 1.44 * 1.30 * 1.25 * 1.30)
                self.spawn_timer = column_gap / speed
        elif self.spawn_timer <= 0:
            self._spawn_wave(pattern)
            interval = self.current_attack.get("interval", 0.85)
            if pattern == "final_chaos":
                pass   # паузы задаёт сам сценарий
            elif pattern in SUIT_BOMB_PATTERNS:
                self.spawn_timer = max(0.66, interval * self.attack_interval_multiplier)
            elif pattern == "diamond_toss":
                self.spawn_timer = interval
            else:
                self.spawn_timer = max(0.12, interval * self.attack_interval_multiplier)

        # Spinning Scythes II: большая красная коса пролетает 4 раза,
        # сверху и снизу по очереди; четвёртый пролёт безвреден.
        if (self.current_attack["pattern"] == "scythes_ii"
                and self.red_scythe_count < 4
                and self.attack_elapsed >= self.next_red_scythe_at):
            index = self.red_scythe_count
            if index == 0:
                self.cleaver_top = self.attack_rng.random() < 0.5
            upper = self.cleaver_top == (index % 2 == 0)
            from_left = index % 2 == 0
            before_count = len(self.projectiles)
            self._spawn(
                "red_knife", -62.0 if from_left else WIN_W + 62.0,
                ARENA.top + 52.0 if upper else ARENA.bottom - 52.0,
                440.0 if from_left else -440.0, 0.0,
                size=(104, 104), rotation=(90.0 if from_left else -90.0),
                rotation_speed=0.0, hit_scale=0.56, draw_outside_arena=True,
                launch_delay=0.45, synchronized_launch=True,
            )
            if len(self.projectiles) > before_count:
                blade = self.projectiles[-1]
                blade["edge_scythe"] = True
                blade["entered_screen"] = False
                blade["harmless"] = index == 3
            self.red_scythe_count += 1
            self.next_red_scythe_at += 1.3

        for pillar in self.pillars[:]:
            pillar["age"] += dt
            if pillar["age"] >= pillar["duration"]:
                self.pillars.remove(pillar)
                continue
            pillar_rect = pygame.Rect(int(pillar["x"] - pillar["width"] / 2), ARENA.top + 4,
                                      pillar["width"], ARENA.height - 8)
            if (not pillar["damaged"] and self.invulnerable <= 0
                    and pillar_rect.colliderect(self.heart_rect)):
                self._try_hit_party_member("knife", pillar["damage"])
                pillar["damaged"] = True
                self.invulnerable = self.invulnerability_for_attack
                if self.finished:
                    return

        projectile_in_graze_zone = False
        for projectile in self.projectiles[:]:
            projectile["age"] += dt
            previous_y = projectile["y"]
            launch_delay = projectile.get("launch_delay", 0.0)
            waiting_to_launch = projectile["age"] < launch_delay
            if waiting_to_launch:
                # Keep delayed pikes stationary, with a subtle backwards aiming step
                # on the leading pike of each circular ring.
                projectile["x"] = projectile.get("spawn_x", projectile["x"])
                projectile["y"] = projectile.get("spawn_y", projectile["y"])
                backstep = projectile.get("backstep_distance", 0.0)
                backstep_start = projectile.get("backstep_start", 0.0)
                if backstep and projectile["age"] >= backstep_start:
                    elapsed = projectile["age"] - backstep_start
                    duration = projectile.get("backstep_duration", 0.12)
                    if elapsed < duration:
                        fraction = elapsed / duration
                    elif elapsed < duration * 2:
                        fraction = 1.0 - (elapsed - duration) / duration
                    else:
                        fraction = 0.0
                    speed = max(1.0, math.hypot(projectile["vx"], projectile["vy"]))
                    projectile["x"] -= projectile["vx"] / speed * backstep * fraction
                    projectile["y"] -= projectile["vy"] / speed * backstep * fraction
            elif projectile.get("pony_carousel", False):
                track_left = projectile["carousel_track_left"]
                speed = projectile["carousel_speed"]
                travelled = projectile["carousel_start_offset"] + projectile["age"] * speed
                # No modulo/wrap: each column moves at a constant speed from left
                # to right and is removed only after the complete sprite exits.
                projectile["x"] = track_left + travelled

                # Carousel I keeps its original travelling sine. Carousel II uses
                # opposite time-domain curves for horses and ducks (no path skew).
                # Carousel II keeps its vertical oscillation alive while the final
                # columns clear the screen; clamping at attack duration made them fly straight.
                slow_time = (self.attack_elapsed if self.current_attack["pattern"] == "carousel_ii"
                             else min(self.attack_elapsed, self.current_attack["duration"]))
                curve_kind = projectile.get("carousel_curve_kind", "sine")
                y_phase = projectile.get("carousel_y_phase", 0.0)
                if self.current_attack["pattern"] == "carousel_ii":
                    amplitude_wave = math.sin(slow_time * 0.78 * CAROUSEL_II_MOTION_FACTOR + y_phase)
                else:
                    amplitude_wave = math.sin(slow_time * 0.34 + y_phase)
                amplitude = projectile["carousel_curve_amp"] + projectile.get(
                    "carousel_curve_modulation", 6.0
                ) * amplitude_wave
                if self.current_attack["pattern"] == "carousel_ii":
                    # Carousel II deliberately uses time-domain curves rather than
                    # reusing Carousel I's travelling spatial wave. All horse columns
                    # follow sin(t), while all duck columns follow sin(t + pi): when
                    # one species moves down, the other moves up, reaching opposite
                    # vertical extremes at the same instant. The original 2.15 s
                    # period is slowed by 15% for this revision.
                    curve_angle = slow_time * (math.tau / 2.15) * CAROUSEL_II_MOTION_FACTOR
                    if curve_kind == "duck":
                        curve_angle += math.pi
                    wave = math.sin(curve_angle)
                    y_shift = 0.0
                else:
                    curve_speed_x = 26.0 * 1.15 * 1.20 * 1.40  # sine phase travels 40% faster along X
                    curve_angle = (travelled - curve_speed_x * slow_time) * projectile["carousel_wave_number"]
                    wave = math.sin(curve_angle)
                    attack_duration = max(0.001, float(self.current_attack["duration"]))
                    progress = max(0.0, min(1.0, slow_time / attack_duration))
                    vertical_progress = min(1.0, progress * 1.15 * 1.20)
                    y_shift = 25.0 * (1.0 - math.cos(math.tau * vertical_progress))
                wave_offset = (1.0 if self.current_attack["pattern"] == "carousel_ii" else 0.55 * 0.78) * wave * amplitude
                projectile["y"] = (
                    projectile["carousel_base_y"] + y_shift + wave_offset
                    + projectile["carousel_row_offset"]
                )
                projectile["rotation"] = 0.0
            elif projectile.get("cluster_id") is not None:
                # Four hearts form a rigid rotating square while its center travels
                # toward the SOUL position captured at the queen bomb's explosion.
                flight_time = max(0.0, projectile["age"] - launch_delay)
                center_x = projectile.get("cluster_start_x", projectile["spawn_x"]) + projectile["vx"] * flight_time
                center_y = projectile.get("cluster_start_y", projectile["spawn_y"]) + projectile["vy"] * flight_time
                cluster_angle = (projectile.get("cluster_offset", 0.0)
                                 + projectile.get("cluster_angular_speed", 2.6) * flight_time)
                radius = projectile.get("cluster_radius", 18.0)
                projectile["x"] = center_x + math.cos(cluster_angle) * radius
                projectile["y"] = center_y + math.sin(cluster_angle) * radius
                projectile["distance_flown"] = math.hypot(projectile["vx"], projectile["vy"]) * flight_time
                projectile["rotation"] = -math.degrees(cluster_angle)
            elif projectile["orbit_radius"] is not None:
                angle = projectile["orbit_angle"] + projectile["orbit_direction"] * projectile["orbit_speed"] * projectile["age"]
                if projectile.get("orbit_pulse", False):
                    # Start at the center; one smooth cosine cycle expands to the
                    # box edges and returns inward. All four scythes pulse together.
                    pulse = 0.5 - 0.5 * math.cos(
                        projectile["age"] * projectile.get("orbit_pulse_speed", 2.7)
                    )
                    radius = (projectile.get("orbit_min_radius", 0.0) +
                              (projectile.get("orbit_max_radius", 0.0) -
                               projectile.get("orbit_min_radius", 0.0)) * pulse)
                else:
                    radius = projectile["orbit_radius"] + math.sin(projectile["age"] * 2.7 + projectile["phase"]) * 17
                projectile["x"] = ARENA.centerx + math.cos(angle) * radius
                projectile["y"] = ARENA.centery + math.sin(angle) * radius
                projectile["rotation"] = math.degrees(angle) + 90
            elif projectile.get("synchronized_launch", False):
                # Use elapsed flight time rather than accumulated frame steps so a
                # delayed volley launches together and does not inherit wind-up offsets.
                flight_time = max(0.0, projectile["age"] - launch_delay)
                projectile["distance_flown"] = math.hypot(
                    projectile["vx"], projectile["vy"]
                ) * flight_time
                projectile["x"] = projectile.get("spawn_x", projectile["x"]) + projectile["vx"] * flight_time
                projectile["y"] = projectile.get("spawn_y", projectile["y"]) + projectile["vy"] * flight_time
            else:
                projectile["distance_flown"] = projectile.get("distance_flown", 0.0) + math.hypot(
                    projectile["vx"], projectile["vy"]
                ) * dt
                projectile["x"] += projectile["vx"] * dt
                projectile["vy"] += projectile["gravity"] * dt
                projectile["y"] += projectile["vy"] * dt
                if projectile["curve_amp"]:
                    flight_age = max(0.0, projectile["age"] - launch_delay)
                    projectile["y"] = projectile["origin_y"] + projectile["vy"] * flight_age + math.sin(
                        flight_age * projectile["curve_freq"] + projectile["phase"]
                    ) * projectile["curve_amp"]
                if projectile["rotation_speed"]:
                    projectile["rotation"] += projectile["rotation_speed"] * dt

            if projectile.get("corner_burst", False):
                # The clover waits 0.3 s, then fires three separate three-dot salvos.
                # Dots within a salvo launch together with a wide 36-degree fan; the
                # salvos themselves are staggered by 0.1 s. Their central trajectories
                # are aimed at the SOUL once, then offset by +1 and +3 degrees.
                burst_delay = projectile.get("burst_delay", 0.30)
                if (projectile.get("burst_base_angle") is None
                        and projectile["age"] >= burst_delay):
                    projectile["burst_base_angle"] = math.atan2(
                        self.heart_y - projectile["y"], self.heart_x - projectile["x"]
                    )
                    projectile["burst_salvo_index"] = 0
                    projectile["burst_next_salvo_at"] = burst_delay

                while (projectile.get("burst_base_angle") is not None
                       and projectile.get("burst_salvo_index", 0) < 3
                       and projectile["age"] + 1e-9 >= projectile.get("burst_next_salvo_at", burst_delay)):
                    volley_index = projectile["burst_salvo_index"]
                    heading_offset = (0.0, 1.0, 3.0)[volley_index]
                    center_angle = projectile["burst_base_angle"] + math.radians(heading_offset)
                    fan_offsets = (-18.0, 0.0, 18.0)
                    dot_speed = 164.9  # 15% slower than the original 194 px/s
                    for fan_offset in fan_offsets:
                        angle = center_angle + math.radians(fan_offset)
                        before_count = len(self.projectiles)
                        self._spawn(
                            "dot_attack", projectile["x"], projectile["y"],
                            math.cos(angle) * dot_speed, math.sin(angle) * dot_speed,
                            size=(22, 22), rotation=-math.degrees(angle), rotation_speed=0.0,
                            curve_amp=0.0, curve_freq=0.0, phase=0.0,
                            launch_delay=0.0, hit_scale=0.66,
                            draw_outside_arena=True,
                        )
                        if len(self.projectiles) > before_count:
                            dot = self.projectiles[-1]
                            dot["corner_dot"] = True
                            dot["corner_volley"] = volley_index
                            dot["corner_heading_offset_degrees"] = heading_offset
                    projectile["burst_salvo_index"] = volley_index + 1
                    projectile["burst_next_salvo_at"] = burst_delay + (volley_index + 1) * 0.10

                if projectile.get("burst_salvo_index", 0) >= 3:
                    if projectile in self.projectiles:
                        self.projectiles.remove(projectile)
                    continue

            if projectile.get("halt_y") is not None and projectile["y"] >= projectile["halt_y"]:
                projectile["y"], projectile["vy"] = projectile["halt_y"], 0.0

            split_at = projectile.get("split_at")
            crossed_split = (split_at is not None and
                             (previous_y < split_at <= projectile["y"] or
                              projectile.get("split_pattern") in ("aimed_square", "radial") and
                              projectile["age"] > 0.12 and projectile["vy"] == 0))
            if crossed_split:
                if projectile.get("pillar_on_split"):
                    self.pillars.append({"x": projectile["x"], "age": 0.0, "duration": 0.72,
                                         "width": projectile.get("pillar_width", 35),
                                         "damage": projectile["damage"], "damaged": False})
                key = projectile.get("split_key")
                if key:
                    count = projectile["split_count"]
                    angles = []
                    if projectile["split_pattern"] == "aimed_rotating_cluster":
                        # Snapshot player location once at explosion; all hearts share
                        # this heading and keep a rotating square formation in flight.
                        base_angle = math.atan2(self.heart_y - projectile["y"], self.heart_x - projectile["x"])
                        speed = projectile["split_speed"]
                        cluster_vx = math.cos(base_angle) * speed
                        cluster_vy = math.sin(base_angle) * speed
                        self.heart_cluster_serial += 1
                        cluster_id = self.heart_cluster_serial
                        cluster_x, cluster_y = projectile["x"], projectile["y"]
                        cluster_radius = 60.0  # Rotating square of hearts, with clear space inside.
                        for child in range(count):
                            initial_angle = math.tau * child / count + math.pi / 4
                            heart_x = cluster_x + math.cos(initial_angle) * cluster_radius
                            heart_y = cluster_y + math.sin(initial_angle) * cluster_radius
                            self._spawn(
                                key, heart_x, heart_y, cluster_vx, cluster_vy,
                                rotation=-math.degrees(initial_angle), rotation_speed=0.0,
                                size=(30, 30), hit_scale=0.72, draw_outside_arena=True,
                                cluster_id=cluster_id, cluster_start_x=cluster_x,
                                cluster_start_y=cluster_y, cluster_offset=initial_angle,
                                cluster_radius=cluster_radius, cluster_angular_speed=2.32,
                            )
                    elif projectile["split_pattern"] == "aimed_fan":
                        base_angle = math.atan2(self.heart_y - projectile["y"], self.heart_x - projectile["x"])
                        offsets = [(child - (count - 1) / 2) * projectile["split_spread"] for child in range(count)]
                        angles = [base_angle + offset for offset in offsets]
                    elif projectile["split_pattern"] == "aimed_line":
                        aim = math.atan2(self.heart_y - projectile["y"], self.heart_x - projectile["x"])
                        for child_speed in (206.0, 178.0, 150.0):
                            self._spawn(key, projectile["x"], projectile["y"],
                                        math.cos(aim) * child_speed, math.sin(aim) * child_speed,
                                        rotation=-math.degrees(aim), rotation_speed=0.0,
                                        size=(34, 29), hit_scale=0.69,
                                        draw_outside_arena=True, screen_lifetime=True)
                    elif projectile["split_pattern"] == "aimed_square":
                        base_angle = math.atan2(self.heart_y - projectile["y"], self.heart_x - projectile["x"])
                        angles = [base_angle + math.tau * child / count + projectile["age"] * 1.8
                                  for child in range(count)]
                    else:
                        angles = [math.tau * child / count + math.pi / 4 + projectile["age"] * 1.8
                                  for child in range(count)]
                    for angle in angles:
                        speed = projectile["split_speed"]
                        king_tref_shot = projectile.get("key") == "black_king_bomb" and key == "side_tref"
                        rook_pike_shot = projectile.get("key") == "rook_black_bomb" and key == "side_pike"
                        shot_size = (49, 49) if king_tref_shot else ((44, 44) if rook_pike_shot else (29, 29))
                        before_count = len(self.projectiles)
                        self._spawn(
                            key, projectile["x"], projectile["y"],
                            math.cos(angle) * speed, math.sin(angle) * speed,
                            rotation=-math.degrees(angle),
                            rotation_speed=0.0 if (king_tref_shot or rook_pike_shot) else None,
                            size=shot_size, hit_scale=0.69,
                            draw_outside_arena=(king_tref_shot or rook_pike_shot),
                            screen_lifetime=rook_pike_shot,
                        )
                        if king_tref_shot and len(self.projectiles) > before_count:
                            # The clovers spawn beyond the arena and must survive until
                            # their visible sprite enters the board; they never spin.
                            self.projectiles[-1]["king_tref_shot"] = True
                self.projectiles.remove(projectile)
                continue

            image = projectile["image"]
            shrink_duration = projectile.get("shrink_duration", 0.0)
            if shrink_duration > 0.0:
                shrink_progress = max(0.0, min(1.0, projectile["age"] / shrink_duration))
                start_scale = projectile.get("shrink_start_scale", 1.0)
                scale = start_scale + (1.0 - start_scale) * (
                    shrink_progress * shrink_progress * (3.0 - 2.0 * shrink_progress)
                )
                scaled_size = (
                    max(1, int(image.get_width() * scale)),
                    max(1, int(image.get_height() * scale)),
                )
                image = pygame.transform.scale(image, scaled_size)
            rotated = pygame.transform.rotate(image, projectile["rotation"])
            fade_duration = projectile.get("fade_in_duration", 0.0)
            if fade_duration > 0.0:
                fade_alpha = max(0, min(255, int(255 * projectile["age"] / fade_duration)))
                rotated.set_alpha(fade_alpha)
            draw_rect = rotated.get_rect(center=(round(projectile["x"]), round(projectile["y"])))
            visible = rotated.get_bounding_rect(min_alpha=1)
            if visible.width <= 0 or visible.height <= 0:
                visible = rotated.get_rect()
            visible_rect = visible.move(draw_rect.x, draw_rect.y)
            hit_w = max(2, int(visible_rect.width * projectile["hit_scale"]))
            hit_h = max(2, int(visible_rect.height * projectile["hit_scale"]))
            hit_rect = pygame.Rect(0, 0, hit_w, hit_h)
            hit_rect.center = visible_rect.center
            projectile["draw_surface"] = rotated
            projectile["draw_rect"] = draw_rect
            projectile["visible_rect"] = visible_rect
            projectile["hit_rect"] = hit_rect

            if projectile.get("wave_id") is not None:
                # Spiral pikes spawn outside the box and should remain visible until
                # they pass through it and the whole sprite clears the far edge.
                if visible_rect.colliderect(ARENA):
                    projectile["entered_arena"] = True
                elif projectile.get("entered_arena", False):
                    self.projectiles.remove(projectile)
                    continue
                if projectile["age"] > 8.0:
                    self.projectiles.remove(projectile)
                    continue
            elif projectile.get("cluster_id") is not None:
                # Keep every heart of a queen-bomb burst alive together. The first
                # pair can spawn just beyond the arena edge, so normal off-screen
                # culling would remove two of the four hearts immediately.
                if projectile["age"] > 6.5:
                    self.projectiles.remove(projectile)
                    continue
            elif projectile.get("orbit_pulse", False):
                # The four scythes are anchored to the 15-second attack timer.
                # Do not cull them for leaving the arena rectangle or for being
                # older than the ordinary 6.5-second projectile lifetime.
                pass
            elif projectile.get("pony_carousel", False):
                # Rows are continuously emitted during the active window. Every
                # column, old or new, is culled once its full sprite clears the right edge.
                if projectile["x"] - projectile["image"].get_width() / 2 > ARENA.right + 8:
                    self.projectiles.remove(projectile)
                    continue
            elif projectile.get("edge_scythe", False):
                # Start fully outside the viewport and wait there for 0.7 s.
                # Cull only after it has actually crossed the screen and exited.
                screen_rect = pygame.Rect(0, 0, WIN_W, WIN_H)
                if screen_rect.colliderect(visible_rect):
                    projectile["entered_screen"] = True
                elif projectile.get("entered_screen", False):
                    self.projectiles.remove(projectile)
                    continue
                if projectile["age"] > 6.0:
                    self.projectiles.remove(projectile)
                    continue
            elif projectile.get("screen_lifetime", False):
                # Rook-bomb pikes fan out from an off-board explosion. Their life
                # cycle is screen-based, not arena-based: all 12 must be drawn even
                # when a pike is travelling outwards and never crosses ARENA.
                if (not pygame.Rect(0, 0, WIN_W, WIN_H).colliderect(visible_rect)
                        or projectile["age"] > 7.0):
                    self.projectiles.remove(projectile)
                    continue
            elif projectile.get("king_tref_shot", False):
                # These enlarged clover shots start outside the board and travel inward.
                # Keep them alive until they have entered and then left the arena.
                if visible_rect.colliderect(ARENA):
                    projectile["entered_arena"] = True
                elif projectile.get("entered_arena", False):
                    self.projectiles.remove(projectile)
                    continue
                if projectile["age"] > 6.5:
                    self.projectiles.remove(projectile)
                    continue
            elif projectile.get("key") == "bottom_attack":
                # Keep rising silhouettes while outside the arena; remove only once
                # they have crossed the arena and fully cleared its upper edge.
                if visible_rect.colliderect(ARENA):
                    projectile["entered_arena"] = True
                elif projectile.get("entered_arena", False) and visible_rect.bottom < ARENA.top:
                    self.projectiles.remove(projectile)
                    continue
                if projectile["age"] > 5.0:
                    self.projectiles.remove(projectile)
                    continue
            elif projectile.get("preserve_until_split", False) and projectile.get("split_at") is not None:
                # Falling queen/king bombs may spawn well outside the arena bounds;
                # do not discard them before their scheduled explosion height.
                pass
            elif (not ARENA.inflate(150, 150).collidepoint(projectile["x"], projectile["y"])
                    or projectile["age"] > 6.5):
                self.projectiles.remove(projectile)
                continue

            heart_rect = self.heart_rect
            if (self.invulnerable <= 0 and not projectile.get("harmless")
                    and hit_rect.colliderect(heart_rect)):
                self._try_hit_party_member(projectile["key"], projectile["damage"])
                self.invulnerable = self.invulnerability_for_attack
                # Orbiting scythes and carousel ponies are persistent hazards:
                # touching them deals damage, but the sprites remain in the pattern.
                if not (projectile.get("orbit_pulse", False)
                        or projectile.get("pony_carousel", False)):
                    if projectile in self.projectiles:
                        self.projectiles.remove(projectile)
                if self.finished:
                    return
                continue

            # Deltarune-style TP grazing: a near miss lights the heart-shaped
            # outline and gives TP once per projectile. Grazing is disabled while
            # the SOUL has hit-invulnerability frames, as in the original game.
            if self.invulnerable <= 0 and visible_rect.colliderect(self.graze_rect):
                projectile_in_graze_zone = True
                self.graze_timer = 0.18
                if not projectile["grazed"]:
                    projectile["grazed"] = True
                    self._gain_tp(TP_GRAZE_GAIN)

        self._update_graze_sound(projectile_in_graze_zone)

        carousel_pattern = self.current_attack["pattern"] in ("pony_carousel", "carousel", "carousel_ii")
        pattern_done = (
            self.current_attack["pattern"] in ("spade_spiral", "spade_spiral_fast", "spade_spiral_random")
            and self.spiral_attack_done and not self.projectiles
        ) or (
            carousel_pattern and self.carousel_finishing
            and not any(projectile.get("pony_carousel", False) for projectile in self.projectiles)
        )
        timed_out = (
            self.current_attack["pattern"] not in ("spade_spiral", "spade_spiral_fast", "spade_spiral_random")
            and not carousel_pattern
            and self.attack_elapsed >= self.current_attack["duration"]
        )
        if pattern_done or timed_out:
            self.projectiles.clear()
            self.pillars.clear()
            self._update_graze_sound(False)
            for member in self.party:
                member["defending"] = False
            self._recover_downed()
            ARENA.update(NORMAL_ARENA)
            self.action_pose_overrides.clear()
            self.mode = "command"
            self.current_attack = None
            self.enemy_attack_multiplier = 1.0
            self.attack_interval_multiplier = 1.0
            self.turn_number += 1
            self.actor_index = 0
            self.acted_this_turn.clear()
            self.selected_command = 0
            self.submenu_index = 0
            self.heart_x = float(ARENA.centerx)
            self.heart_y = float(ARENA.centery)
            self._set_message("Your turn! Choose an action.", 1.6)

    def _do_fight(self, accuracy):
        actor_index = self.current_actor
        actor = self.party[actor_index]
        # Очки удара 60..150 по точности, затем AT * очки / 20 - DF * 3.
        points = 60 + 90 * max(0.0, min(1.0, accuracy))
        damage = max(1, math.ceil(PARTY_AT[actor["name"]] * points / 20 - self.boss_defense * 3))
        self.boss_hp = max(0, self.boss_hp - damage)
        self._add_damage_number(damage)
        self._play_battle_sound("damage")
        self._set_message(f"{actor['name']} attacked! Jevil took {damage} damage.", 2.0)
        if self.boss_hp <= 0:
            self.finish_battle(True)
            return
        if self.boss_hp <= int(JEVIL_MAX_HP * 0.15) and not self.fakeout_triggered:
            self.fakeout_triggered = True
            self.fakeout_pending = True
            self.final_after_fakeout = False
        self._advance_actor()

    def _act_options(self):
        full_party = len(self.living_indices) == 3
        return [
            {"name": "Hypnosis", "enabled": full_party and self.tp >= 50,
             "hint": "Requires all 3 living party members and 50% TP."},
            {"name": "Pirouette", "enabled": self.tp >= 20,
             "hint": "Costs 20% TP; turn-based chaos."},
            {"name": "Check", "enabled": True,
             "hint": "Read Jevil's current behaviour."},
            {"name": "Back", "enabled": True, "hint": "Return to commands."},
        ]

    def _perform_act(self, name):
        if name == "Hypnosis":
            if len(self.living_indices) != 3:
                self._set_message("Hypnosis needs all three party members alive!")
                return
            if self.tp < 50:
                self._set_message("Not enough TP! Hypnosis costs 50%. ")
                return
            self.tp -= 50
            self._play_battle_sound("hypnosis")
            self.hypnosis_fx_elapsed = 0.0
            self.hypnosis_fx_remaining = 2.8
            self.tiredness = min(9.0, self.tiredness + 1.0)
            self.weaken_next_attack = True
            if self.boss_attack > 10:
                self.boss_attack -= 0.5
            self._set_message("The party sang a soft, hypnotic tune. Jevil grew more TIRED!", 2.4)
            # Hypnosis is a team ACT: all three party members use their action together.
            self.acted_this_turn.update(self.living_indices)
            self._start_enemy_attack()
            return
        if name == "Pirouette":
            if self.tp < 20:
                self._set_message("Pirouette needs 20% TP!")
                return
            self.tp -= 20
            self._play_battle_sound("pirouette")
            action_actor = (int(self._action_candidate_snapshot["actor_index"])
                            if self._action_candidate_snapshot is not None else self.current_actor)
            if action_actor == 0:
                self.action_pose_overrides[action_actor] = "kris_piruette"
            self.tiredness = min(9.0, self.tiredness + 0.5)
            # The original ACT has a nine-turn effect cycle. Keep the recognisable
            # milestones: turn 2 weakens Jevil's defence, turn 4 protects the party,
            # turn 6 heals one ally, and turn 9 heals everyone.
            effect_turn = ((self.turn_number - 1) % 9) + 1
            if effect_turn == 2:
                if self.boss_defense >= -16:
                    self.boss_defense -= 4
                self._set_message("Jevil felt at ease! His defence dropped!")
            elif effect_turn == 3:
                self.rapid_next_attack = True
                self._set_message("Awkward! Jevil's next attack will hurt rapidly!")
            elif effect_turn == 4:
                self.weaken_next_attack = True
                self._set_message("The dance defended the party! Jevil's next attack weakens.")
            elif effect_turn == 6:
                target = random.choice(self.living_indices)
                amount = random.randint(25, 55)
                restored = self._heal(target, amount)
                self._set_message(f"It felt comforting! {self.party[target]['name']} recovered {restored} HP.")
            elif effect_turn == 9:
                amount = random.randint(36, 50)
                restored = sum(self._heal(i, amount) for i in self.living_indices)
                self._set_message(f"A perfect 10! The party recovered {restored} HP.")
            elif effect_turn == 7:
                old_hp = [member["hp"] for member in self.party]
                for i, member in enumerate(self.party):
                    member["hp"] = max(1, min(member["max_hp"], old_hp[(i + 1) % len(old_hp)]))
                self._set_message("Everyone's HP got jumbled up!")
            elif effect_turn == 8:
                self.power_next_attack = True
                self._set_message("Jevil's upcoming move got powered up!")
            else:
                self._set_message("The party pirouetted. Jevil grew a little more TIRED!")
            self._advance_actor()
            return
        if name == "Check":
            self._set_message("Jevil is unpredictable. Keep up the ACTs to wear him down.")
            self._advance_actor()
            return
        self.mode = "command"

    def _cast_magic(self, name, target_index=None):
        actor = self.party[self.current_actor]
        if name == "Rude Buster" and actor["name"] == "SUSIE":
            if self.tp < 50:
                self._set_message("Rude Buster needs 50% TP!")
                return
            self.tp -= 50
            damage = random.randint(200, 230) - self.boss_defense * 3 + JEVIL_DF * 3
            self.boss_hp = max(0, self.boss_hp - damage)
            self._start_rude_buster_fx(damage)
            self._play_battle_sound("damage")
            self._set_message(f"SUSIE cast RUDE BUSTER! Jevil took {damage} damage.", 2.0)
            if self.boss_hp <= 0:
                # Victory state still allows the flight to finish; the damage number
                # will pop at impact as in an ordinary Rude Buster hit.
                self.finish_battle(True)
                return
            if self.boss_hp <= int(JEVIL_MAX_HP * 0.15) and not self.fakeout_triggered:
                self.fakeout_triggered = True
                self.fakeout_pending = True
            self._advance_actor()
            return
        if name == "Heal Prayer" and actor["name"] == "RALSEI":
            if self.tp < 32:
                self._set_message("Heal Prayer needs 32% TP!")
                return
            eligible = [i for i, member in enumerate(self.party)
                        if member["hp"] > 0 and member["hp"] < member["max_hp"]]
            if target_index is None:
                if not eligible:
                    self._set_message("Everyone is already at full HP.")
                    return
                self.selected_magic_name = name
                self.magic_target_index = eligible[0]
                self.mode = "magic_target"
                return
            if target_index not in eligible:
                self._set_message("Choose a living ally who needs healing.")
                self.mode = "magic_target"
                return
            self.tp -= 32
            restored = self._heal(target_index, 32)
            self._set_message(f"RALSEI used HEAL PRAYER! {self.party[target_index]['name']} recovered {restored} HP.")
            self._advance_actor()
            return
        if name == "Pacify" and actor["name"] == "RALSEI":
            if self.tiredness < 9:
                self._set_message("Jevil is not tired enough for Pacify yet.")
                return
            self._set_message("RALSEI cast PACIFY! Jevil falls asleep.", 2.4)
            self.finish_battle(True)
            return
        self._set_message("That spell is unavailable to this character.")

    def _use_item(self, item_index, target_index=None):
        item = self.inventory[item_index]
        if item["count"] <= 0:
            self._set_message("That item is all gone!")
            self.mode = "item"
            return
        kind, amount = item["kind"], item["amount"]
        if kind == "heal":
            if target_index is None or self.party[target_index]["hp"] <= 0:
                self._set_message("Choose a living party member.")
                self.mode = "item_target"
                return
            restored = self._heal(target_index, amount)
            if restored <= 0:
                self._set_message("That party member doesn't need healing.")
                self.mode = "item_target"
                return
            self._set_message(f"{self.party[target_index]['name']} recovered {restored} HP!")
        elif kind == "team_heal":
            restored = sum(self._heal(i, amount) for i in self.living_indices)
            self._set_message(f"{item['name']} restored {restored} HP across the party!")
        elif kind == "revive":
            if target_index is None or self.party[target_index]["hp"] > 0:
                self._set_message("Choose a downed party member to revive.")
                self.mode = "item_target"
                return
            member = self.party[target_index]
            member["hp"] = max(1, int(member["max_hp"] * amount))
            self._set_message(f"{member['name']} returned to the fight!")
        elif kind == "tp":
            self._gain_tp(amount)
            self._set_message(f"{item['name']} restored {amount}% TP!")
        item["count"] -= 1
        self._advance_actor()

    def _try_spare(self):
        if self.tiredness >= 9:
            self._set_message("You told Jevil it was time to rest. Jevil was pacified!", 2.4)
            self.finish_battle(True)
            return
        self._set_message("Jevil isn't tired enough to be spared yet. Use Hypnosis or Pirouette!")

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_F3:
            self.debug_hitboxes = not self.debug_hitboxes
            return True
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE and not self.finished:
            self.leave_to_catalog()
            return True
        if self.finished:
            if ((event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE))
                    or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1)):
                self.open_game_review()
            return True
        if self.mode in ("attack_intro", "attack"):
            return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            return self._handle_mouse(event.pos)
        if event.type != pygame.KEYDOWN:
            return False

        confirm = event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_z)
        cancel = event.key in (pygame.K_BACKSPACE, pygame.K_x)

        if self.mode == "command":
            command_count = len(self._commands_for_actor())
            if cancel:
                # X in the next character's command row revisits the most recent
                # completed action, undoing its effects rather than duplicating them.
                actor_now = self.current_actor
                previous = max((index for index in self.acted_this_turn if index < actor_now),
                               default=None)
                if previous is not None and previous in self._action_history:
                    self._restore_action_snapshot(self._action_history[previous])
                return True
            if event.key in (pygame.K_LEFT, pygame.K_a):
                self.selected_command = (self.selected_command - 1) % command_count
            elif event.key in (pygame.K_RIGHT, pygame.K_d):
                self.selected_command = (self.selected_command + 1) % command_count
            elif confirm:
                self._activate_command(self.selected_command)
        elif self.mode in ("act", "magic", "item"):
            count = (len(self._act_options()) if self.mode == "act" else
                     len(self._magic_options()) if self.mode == "magic" else len(self.inventory))
            if event.key in (pygame.K_UP, pygame.K_w):
                self.submenu_index = (self.submenu_index - 1) % count
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self.submenu_index = (self.submenu_index + 1) % count
            elif cancel:
                self.mode = "command"
                self._action_candidate_snapshot = None
            elif confirm:
                if self.mode == "act":
                    options = self._act_options()
                    selected = options[self.submenu_index]
                    if selected["name"] == "Back":
                        self.mode = "command"
                        self._action_candidate_snapshot = None
                    elif selected["enabled"]:
                        self._perform_act(selected["name"])
                    else:
                        self._set_message(selected["hint"])
                elif self.mode == "magic":
                    options = self._magic_options()
                    selected = options[self.submenu_index]
                    if selected["name"] == "Back":
                        self.mode = "command"
                        self._action_candidate_snapshot = None
                    elif selected["enabled"]:
                        self._cast_magic(selected["name"])
                    else:
                        self._set_message(selected["hint"])
                else:
                    # Remember the selected inventory slot before opening the
                    # target picker. Without this, keyboard selection could use
                    # item 0's effect on a target even when another item was chosen.
                    self.selected_item_index = self.submenu_index
                    item = self.inventory[self.selected_item_index]
                    if item["count"] <= 0:
                        self._set_message("That item is all gone!")
                    elif item["kind"] in ("team_heal", "tp"):
                        self._use_item(self.selected_item_index)
                    else:
                        eligible = self._eligible_targets(item)
                        if not eligible:
                            self._set_message("There is no valid target for this item.")
                        else:
                            self.item_target_index = eligible[0]
                            self.mode = "item_target"
        elif self.mode in ("item_target", "magic_target"):
            targeting_item = self.mode == "item_target"
            if targeting_item:
                eligible = self._eligible_targets(self.inventory[self.selected_item_index])
                selected_target = self.item_target_index
            else:
                eligible = [i for i, member in enumerate(self.party)
                            if member["hp"] > 0 and member["hp"] < member["max_hp"]]
                selected_target = self.magic_target_index
            if event.key in (pygame.K_LEFT, pygame.K_a):
                if eligible:
                    current = eligible.index(selected_target) if selected_target in eligible else 0
                    selected_target = eligible[(current - 1) % len(eligible)]
                    if targeting_item:
                        self.item_target_index = selected_target
                    else:
                        self.magic_target_index = selected_target
            elif event.key in (pygame.K_RIGHT, pygame.K_d):
                if eligible:
                    current = eligible.index(selected_target) if selected_target in eligible else 0
                    selected_target = eligible[(current + 1) % len(eligible)]
                    if targeting_item:
                        self.item_target_index = selected_target
                    else:
                        self.magic_target_index = selected_target
            elif cancel:
                self.mode = "item" if targeting_item else "magic"
            elif confirm:
                if targeting_item:
                    self._use_item(self.selected_item_index, self.item_target_index)
                else:
                    self._cast_magic(self.selected_magic_name, self.magic_target_index)
        elif self.mode == "fight_timing" and confirm:
            distance = abs(self.fight_cursor - self.fight_bar_rect.centerx)
            accuracy = max(0.0, 1.0 - distance / max(1, self.fight_bar_rect.width / 2))
            self._do_fight(accuracy)
        elif self.mode == "fight_timing" and cancel:
            self.mode = "command"
            self._action_candidate_snapshot = None
        return True

    def _activate_command(self, command_index):
        commands = self._commands_for_actor()
        if not 0 <= command_index < len(commands):
            return
        command = commands[command_index]
        # Snapshot state before opening the selected command; _advance_actor stores
        # it only if that action is actually committed.
        self._action_candidate_snapshot = self._capture_action_snapshot()
        if command == "FIGHT":
            # Put the timing bar inside the active member's own Deltarune-style panel.
            panel_x = 24 + self.current_actor * (374 + 15)
            self.fight_bar_rect = pygame.Rect(panel_x + 16, 693, 342, 22)
            self.mode = "fight_timing"
            self.fight_cursor = float(self.fight_bar_rect.left)
            self.fight_direction = 1.0
        elif command == "ACT":
            self.mode = "act"
            self.submenu_index = 0
        elif command == "MAGIC":
            self.mode = "magic"
            self.submenu_index = 0
        elif command == "ITEM":
            self.mode = "item"
            self.submenu_index = next((i for i, item in enumerate(self.inventory) if item["count"] > 0), 0)
        elif command == "DEFEND":
            actor = self.party[self.current_actor]
            actor["defending"] = True
            self._gain_tp(16)
            self._set_message(f"{actor['name']} defended. Damage reduced; TP +16%!")
            self._advance_actor()
        elif command == "SPARE":
            self._try_spare()
            if self._action_candidate_snapshot is not None:
                self._action_candidate_snapshot = None

    def _eligible_targets(self, item):
        if item["kind"] == "revive":
            return [i for i, member in enumerate(self.party) if member["hp"] <= 0]
        return self.living_indices

    def _handle_mouse(self, pos):
        if self.mode == "command":
            for i, rect in enumerate(self.command_rects):
                if rect.collidepoint(pos):
                    self.selected_command = i
                    self._activate_command(i)
                    return True
        elif self.mode in ("act", "magic"):
            for i, rect in enumerate(self.submenu_rects):
                if rect.collidepoint(pos):
                    self.submenu_index = i
                    options = self._act_options() if self.mode == "act" else self._magic_options()
                    selected = options[i]
                    if selected["name"] == "Back":
                        self.mode = "command"
                        self._action_candidate_snapshot = None
                    elif selected["enabled"]:
                        if self.mode == "act":
                            self._perform_act(selected["name"])
                        else:
                            self._cast_magic(selected["name"])
                    else:
                        self._set_message(selected["hint"])
                    return True
        elif self.mode == "item":
            for i, rect in enumerate(self.submenu_rects):
                if rect.collidepoint(pos):
                    self.submenu_index = i
                    self.selected_item_index = i
                    item = self.inventory[i]
                    if item["count"] <= 0:
                        self._set_message("That item is all gone!")
                    elif item["kind"] in ("team_heal", "tp"):
                        self._use_item(i)
                    else:
                        eligible = self._eligible_targets(item)
                        if eligible:
                            self.selected_item_index = self.submenu_index
                            self.item_target_index = eligible[0]
                            self.mode = "item_target"
                        else:
                            self._set_message("There is no valid target for this item.")
                    return True
        elif self.mode in ("item_target", "magic_target"):
            for i, rect in enumerate(self.party_card_rects):
                if rect.collidepoint(pos):
                    if self.mode == "item_target":
                        item = self.inventory[self.selected_item_index]
                        if i in self._eligible_targets(item):
                            self.item_target_index = i
                            self._use_item(self.selected_item_index, i)
                        else:
                            self._set_message("That party member is not a valid target.")
                    else:
                        eligible = [j for j, member in enumerate(self.party)
                                    if member["hp"] > 0 and member["hp"] < member["max_hp"]]
                        if i in eligible:
                            self.magic_target_index = i
                            self._cast_magic(self.selected_magic_name, i)
                        else:
                            self._set_message("Choose a living ally who needs healing.")
                    return True
        elif self.mode == "fight_timing" and self.fight_bar_rect.collidepoint(pos):
            distance = abs(self.fight_cursor - self.fight_bar_rect.centerx)
            accuracy = max(0.0, 1.0 - distance / max(1, self.fight_bar_rect.width / 2))
            self._do_fight(accuracy)
            return True
        return False

    def update(self, dt_ms):
        dt = max(0.0, min(0.05, float(dt_ms) / 1000.0))
        if self.finished:
            # Let the finishing Rude Buster and its damage number complete behind
            # the result veil instead of freezing on the first frame.
            self.total_elapsed += dt
            self._update_combat_fx(dt)
            return
        self.total_elapsed += dt
        self._update_combat_fx(dt)
        self.battle_fade_elapsed += dt
        self.hypnosis_fx_elapsed += dt
        self.hypnosis_fx_remaining = max(0.0, self.hypnosis_fx_remaining - dt)
        target_fade = 1.0 if self.mode in ("attack_intro", "attack") else 0.0
        self.party_fade += (target_fade - self.party_fade) * min(1.0, dt * 7.0)
        self.message_timer = max(0.0, self.message_timer - dt)
        # In the original, phase 5 eventually forces Tiredness even without enough ACTs.
        if self.boss_phase >= 5 and self.turn_number >= 30 - int(self.tiredness):
            if self.tiredness < 9:
                self.tiredness = 9.0
                self._set_message("Jevil is truly exhausted!", 3.0)
        if self.mode == "attack_intro":
            self.attack_intro_remaining = max(0.0, self.attack_intro_remaining - dt)
            if self.caster_fx is not None:
                self.caster_fx["age"] += dt
                if self.caster_fx["age"] >= self.caster_fx["duration"]:
                    self.caster_fx = None
            if self.scythe_intro_fx is not None:
                self.scythe_intro_fx["age"] += dt
                if self.scythe_intro_fx["age"] >= self.scythe_intro_fx["duration"]:
                    self.scythe_intro_fx = None
            if self.attack_intro_remaining <= 0.0:
                self.mode = "attack"
                # A little extra pause separates the arena reveal from the first shot.
                self.spawn_timer = max(self.spawn_timer, 0.18)
        elif self.mode == "attack":
            self._update_attack(dt)
        elif self.mode == "fight_timing":
            self.fight_cursor += self.fight_direction * 540.0 * dt
            if self.fight_cursor >= self.fight_bar_rect.right:
                self.fight_cursor = float(self.fight_bar_rect.right)
                self.fight_direction = -1.0
            elif self.fight_cursor <= self.fight_bar_rect.left:
                self.fight_cursor = float(self.fight_bar_rect.left)
                self.fight_direction = 1.0

    def finish_battle(self, won):
        if self.finished:
            return
        self.finished = True
        self.won = bool(won)
        self.mode = "result"
        ARENA.update(NORMAL_ARENA)
        self.projectiles.clear()
        self._update_graze_sound(False)
        gs.jevil_battle_won = self.won
        if not self.won:
            self.result = "PARTY DEFEATED"
            gs.jevil_full_defeated = False
        elif gs.jevil_chess_checkmated:
            self.result = "JEVIL DEFEATED"
            gs.jevil_full_defeated = True
            gs.bot_victories["bot:4"] = True
            try:
                from src.core.progress import save_progress
                save_progress()
            except Exception as exc:
                print(f"[Jevil Battle]> Could not save boss victory: {exc}")
        else:
            self.result = "BATTLE WON — CHESS CHECKMATE STILL REQUIRED"
            gs.jevil_full_defeated = False

    def _draw_text(self, text, pos, color=(235, 230, 245), bold=False):
        font = font_ui_bold if bold else font_ui
        rendered = font.render(str(text), True, color)
        gs.screen.blit(rendered, pos)  # type: ignore[arg-type]
        return rendered.get_rect(topleft=pos)

    def _draw_bar(self, rect, value, maximum, fill_color, background=(45, 38, 55)):
        pygame.draw.rect(gs.screen, background, rect, border_radius=3)  # type: ignore[arg-type]
        fraction = 0.0 if maximum <= 0 else max(0.0, min(1.0, value / maximum))
        fill = pygame.Rect(rect.x, rect.y, int(rect.width * fraction), rect.height)
        if fill.width > 0:
            pygame.draw.rect(gs.screen, fill_color, fill, border_radius=3)  # type: ignore[arg-type]
        pygame.draw.rect(gs.screen, (205, 195, 220), rect, width=1, border_radius=3)  # type: ignore[arg-type]

    def _draw_arena(self):
        screen = gs.screen
        # Paint the interior first. Projectiles are drawn inside the box using
        # the arena clip so the original bullet-board layering stays intact.
        pygame.draw.rect(screen, (0, 0, 0), ARENA)  # type: ignore[arg-type]
        previous_clip = screen.get_clip()
        screen.set_clip(ARENA)

        # Final Chaos leaves damaging pillars of light briefly after each giant blade lands.
        for pillar in self.pillars:
            alpha = max(35, int(210 * (1.0 - pillar["age"] / pillar["duration"])))
            beam = pygame.Surface((pillar["width"], ARENA.height - 8), pygame.SRCALPHA)
            beam.fill((245, 255, 245, alpha))
            screen.blit(beam, (int(pillar["x"] - pillar["width"] / 2), ARENA.top + 4))

        for projectile in self.projectiles:
            surface = projectile.get("draw_surface", projectile["image"])
            rect = projectile.get("draw_rect", surface.get_rect(center=(round(projectile["x"]), round(projectile["y"]))))
            screen.blit(surface, rect)
            if self.debug_hitboxes:
                if "visible_rect" in projectile:
                    pygame.draw.rect(screen, (30, 120, 255), projectile["visible_rect"], width=1)
                if "hit_rect" in projectile:
                    pygame.draw.rect(screen, (0, 255, 80), projectile["hit_rect"], width=1)

        flashing = self.invulnerable > 0 and int(self.total_elapsed * 18) % 2 == 0
        if self.graze_timer > 0 and self.invulnerable <= 0:
            self._draw_graze_shell(screen, (round(self.heart_x), round(self.heart_y)))
        _draw_heart(screen, (round(self.heart_x), round(self.heart_y)), flashing=flashing)
        if self.debug_hitboxes:
            pygame.draw.rect(screen, (0, 255, 80), self.heart_rect, width=1)

        # These two spade patterns intentionally originate outside the box. Draw
        # only the portions outside ARENA in four non-overlapping screen strips;
        # their in-box portions were already rendered above. This avoids both
        # the old hard clipping and accidentally painting over the SOUL/other bullets.
        screen.set_clip(previous_clip)
        left_edge = max(previous_clip.left, min(previous_clip.right, ARENA.left))
        right_edge = max(previous_clip.left, min(previous_clip.right, ARENA.right))
        top_edge = max(previous_clip.top, min(previous_clip.bottom, ARENA.top))
        bottom_edge = max(previous_clip.top, min(previous_clip.bottom, ARENA.bottom))
        outside_regions = (
            pygame.Rect(previous_clip.left, previous_clip.top,
                        max(0, left_edge - previous_clip.left), previous_clip.height),
            pygame.Rect(right_edge, previous_clip.top,
                        max(0, previous_clip.right - right_edge), previous_clip.height),
            pygame.Rect(left_edge, previous_clip.top,
                        max(0, right_edge - left_edge), max(0, top_edge - previous_clip.top)),
            pygame.Rect(left_edge, bottom_edge,
                        max(0, right_edge - left_edge), max(0, previous_clip.bottom - bottom_edge)),
        )
        outside_projectiles = [p for p in self.projectiles if p.get("draw_outside_arena", False)]
        for region in outside_regions:
            if region.width <= 0 or region.height <= 0:
                continue
            screen.set_clip(region)
            for projectile in outside_projectiles:
                surface = projectile.get("draw_surface", projectile["image"])
                rect = projectile.get("draw_rect", surface.get_rect(center=(round(projectile["x"]), round(projectile["y"]))))
                screen.blit(surface, rect)

        screen.set_clip(previous_clip)
        # Put the border on top, just like the white edge in Deltarune.
        pygame.draw.rect(screen, DELTARUNE_WHITE, ARENA, width=3)

    def _draw_rude_buster_fx(self):
        """Draw a short Rude Buster flight with layered translucent afterimages."""
        fx = self.rude_buster_fx
        source = self._battle_art.get("rude_buster")
        if not fx or source is None:
            return
        progress = max(0.0, min(1.0, fx["age"] / max(0.01, fx["duration"])))
        image_w, image_h = source.get_size()
        scale = min(86.0 / max(1, image_w), 126.0 / max(1, image_h))
        size = (max(1, int(round(image_w * scale))), max(1, int(round(image_h * scale))))
        image = pygame.transform.scale(source, size)
        sx, sy = fx["start"]
        tx, ty = fx["target"]
        angle = math.atan2(ty - sy, tx - sx)
        rotated = pygame.transform.rotate(image, -math.degrees(angle))
        # Oldest echo first, then progressively brighter copies toward the tip.
        echoes = ((0.30, 32), (0.22, 52), (0.14, 82), (0.06, 132), (0.00, 235))
        screen = gs.screen
        for lag, alpha in echoes:
            sample_age = fx["age"] - lag
            if sample_age < 0.0:
                continue
            p = max(0.0, min(1.0, sample_age / max(0.01, fx["duration"])))
            x = sx + (tx - sx) * p
            y = sy + (ty - sy) * p + math.sin(p * math.pi) * 3.0
            layer = rotated.copy()
            fade = min(1.0, max(0.0, (1.0 - p) * 3.5 + 0.16))
            layer.set_alpha(int(alpha * fade))
            screen.blit(layer, layer.get_rect(center=(round(x), round(y))))

    def _draw_damage_numbers(self):
        """Draw floating yellow damage values above Jevil with a dark outline."""
        screen = gs.screen
        for number in self.damage_numbers:
            age = number["age"]
            duration = number["duration"]
            progress = max(0.0, min(1.0, age / max(0.01, duration)))
            alpha = int(255 * min(1.0, age / 0.06, (1.0 - progress) * 3.3))
            text = font_ui_bold.render(number["text"], True, (255, 235, 105))
            text.set_alpha(max(0, alpha))
            x = int(number["x"])
            y = int(number["y"] - progress * 32.0)
            outline = font_ui_bold.render(number["text"], True, (10, 5, 16))
            outline.set_alpha(max(0, alpha))
            rect = text.get_rect(center=(x, y))
            for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                screen.blit(outline, rect.move(ox, oy))
            screen.blit(text, rect)

    def _draw_graze_shell(self, surface, center):
        """Draw a chunky pixel-art heart outline around the SOUL for TP grazing."""
        global _GRAZE_SHELL_PIXELS
        if _GRAZE_SHELL_PIXELS is None:
            # Low-resolution filled heart mask, outlined before nearest-neighbor
            # scaling. Every visible edge is made of square pixels, not a vector curve.
            rows = (
                "..######...######..",
                ".########.########.",
                "###################",
                "###################",
                "###################",
                "###################",
                ".#################.",
                "..###############..",
                "...#############...",
                "....###########....",
                ".....#########.....",
                "......#######......",
                ".......#####.......",
                "........###........",
                ".........#.........",
            )
            width, height = len(rows[0]), len(rows)
            mask = [[x < len(row) and row[x] == "#" for x in range(width)] for row in rows]
            low_res = pygame.Surface((width, height), pygame.SRCALPHA)
            for y in range(height):
                for x in range(width):
                    if not mask[y][x]:
                        continue
                    # Keep only pixels on the edge of the heart; leave its center
                    # transparent so the little red SOUL remains clearly visible.
                    neighbors = ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                    if any(nx < 0 or ny < 0 or nx >= width or ny >= height
                           or not mask[ny][nx] for nx, ny in neighbors):
                        low_res.set_at((x, y), (245, 245, 255, 255))
            _GRAZE_SHELL_PIXELS = pygame.transform.scale(low_res, (width * 3, height * 3))

        alpha = max(55, min(230, int(230 * self.graze_timer / 0.18)))
        shell = _GRAZE_SHELL_PIXELS.copy()
        shell.set_alpha(alpha)
        surface.blit(shell, shell.get_rect(center=center))

    def _draw_scythe_intro_fx(self):
        """Briefly show the crescent at screen-right before the scythe pattern starts."""
        fx = self.scythe_intro_fx
        if not fx or fx.get("age", 0.0) >= fx.get("duration", 0.0):
            return
        image = _sprite("knife", (84, 84))
        if image is None:
            return
        age = fx["age"]
        progress = max(0.0, min(1.0, age / max(0.01, fx["duration"])))
        alpha = int(235 * min(1.0, progress * 4.0, (1.0 - progress) * 4.0 + 0.25))
        rotated = pygame.transform.rotate(image, -24.0 + math.sin(age * 5.0) * 8.0)
        rotated.set_alpha(max(0, min(255, alpha)))
        x = ARENA.right + 57
        y = ARENA.centery + math.sin(age * 4.2) * 7.0
        gs.screen.blit(rotated, rotated.get_rect(center=(int(x), int(y))))

    def _draw_permanent_jevil(self):
        """Keep Jevil visible at right, using special poses for signature attacks."""
        current_pattern = self.current_attack.get("pattern") if self.current_attack else None
        if (self.mode in ("attack_intro", "attack")
                and current_pattern == "diamond_release_slow"):
            # The fourth-phase "ENOUGH!!" attack uses the project's tired sprite.
            tired_src = gs.JEVIL_IMAGES.get("tired") if hasattr(gs, "JEVIL_IMAGES") else None
            if tired_src is not None:
                max_w, max_h = 110, 114
                scale = min(max_w / max(1, tired_src.get_width()),
                            max_h / max(1, tired_src.get_height()))
                size = (max(1, int(round(tired_src.get_width() * scale))),
                        max(1, int(round(tired_src.get_height() * scale))))
                tired = pygame.transform.scale(tired_src, size)
                gs.screen.blit(tired, tired.get_rect(
                    center=(int(ARENA.right + 150), int(ARENA.centery))))
                return

        phase_art = self._battle_art.get("chaos") if self.boss_phase > 1 else None
        if phase_art is not None:
            # Phase-specific full sprite: funny for the opening phase, chaos as the
            # fight escalates. Keep the exact attack schedule untouched.
            if (self.mode in ("attack_intro", "attack") and self.current_attack
                    and self.current_attack.get("pattern") in ("five_spades", "diamond_toss")):
                return
            hop_period = 0.82  # face/sprite direction changes every ~0.8 seconds
            hop_phase = (self.total_elapsed % hop_period) / hop_period
            facing_left = int(self.total_elapsed / hop_period) % 2 == 1
            bob = -24.0 * math.sin(math.pi * hop_phase)
            hop_x = (18.0 if facing_left else -18.0) * math.sin(math.pi * hop_phase)
            max_w, max_h = (110, 106) if self.boss_phase < 4 else (112, 108)
            scale = min(max_w / max(1, phase_art.get_width()), max_h / max(1, phase_art.get_height()))
            size = (max(1, int(phase_art.get_width() * scale)), max(1, int(phase_art.get_height() * scale)))
            portrait = pygame.transform.scale(phase_art, size)
            if facing_left:
                portrait = pygame.transform.flip(portrait, True, False)
            if self.mode in ("attack_intro", "attack"):
                alpha = int(220 + 35 * (0.5 + 0.5 * math.sin(self.total_elapsed * 12)))
                portrait.set_alpha(min(255, alpha))
            gs.screen.blit(portrait, portrait.get_rect(center=(int(ARENA.right + 150 + hop_x), ARENA.centery + int(bob))))
            return
        body_src = gs.JEVIL_IMAGES.get("body")
        face_normal = gs.JEVIL_IMAGES.get("face")
        face_laugh = gs.JEVIL_IMAGES.get("face_laugh")
        if body_src is None or face_normal is None:
            return

        # Hide the persistent apparition while the opening five-spade attack
        # teleports Jevil between the sides of the arena. The temporary apparition
        # takes over so the right side never shows two Jevils at once.
        if (self.mode in ("attack_intro", "attack") and self.current_attack
                and self.current_attack.get("pattern") in ("five_spades", "diamond_toss")):
            return

        # Keep the floating Jevil visible throughout the rest of the battle.
        hop_period = 0.82
        hop_phase = (self.total_elapsed % hop_period) / hop_period
        facing_left = int(self.total_elapsed / hop_period) % 2 == 1
        bob = -21.0 * math.sin(math.pi * hop_phase)
        sway = (12.0 if facing_left else -12.0) * math.sin(math.pi * hop_phase)
        x = int(ARENA.right + 150 + sway)
        y = int(ARENA.centery - 3 + bob)
        body_w = 108
        body_h = max(1, int(round(body_w * body_src.get_height() / max(1, body_src.get_width()))))
        body = pygame.transform.scale(body_src, (body_w, body_h))
        if facing_left:
            body = pygame.transform.flip(body, True, False)
        body_rect = body.get_rect(center=(x, y + 13))
        gs.screen.blit(body, body_rect)

        # Reuse Jevil's party face-flip timing if a laugh is currently playing.
        laugh_elapsed = pygame.time.get_ticks() - getattr(gs, "jevil_laugh_sequence_start", -10000)
        laughing_now = 0 <= laugh_elapsed < 1500 and (
            250 <= laugh_elapsed < 650 or laugh_elapsed >= 900
        )
        face_src = face_laugh if laughing_now and face_laugh is not None else face_normal
        face_w = 63
        face_h = max(1, int(round(face_w * face_src.get_height() / max(1, face_src.get_width()))))
        face = pygame.transform.scale(face_src, (face_w, face_h))
        if facing_left:
            face = pygame.transform.flip(face, True, False)
        face_rect = face.get_rect(midbottom=(x, body_rect.top + 1))
        gs.screen.blit(face, face_rect)

    def _draw_caster_fx(self):
        """Draw the temporary left-side caster; the right-side Jevil is persistent."""
        fx = self.caster_fx
        if not fx or fx.get("age", 0.0) >= fx.get("duration", 0.0):
            return
        pattern = self.current_attack.get("pattern") if self.current_attack else None
        if fx.get("side") == "right":
            if pattern not in ("five_spades", "diamond_toss"):
                # On other attacks the permanent Jevil is already at the right.
                return
        age = fx.get("age", 0.0)
        remaining = max(0.0, min(1.0, 1.0 - age / max(0.01, fx.get("duration", 0.62))))
        if (pattern == "five_spades" and self.boss_phase == 1
                and self._battle_art.get("funny") is not None):
            apparition_src = self._battle_art["funny"]
        elif pattern == "diamond_toss":
            # Like the original OH! teleport attack, use the funny pose in every phase.
            apparition_src = self._battle_art.get("funny")
        else:
            apparition_src = None
        if apparition_src is not None:
            max_w, max_h = 110, 106
            scale = min(max_w / max(1, apparition_src.get_width()), max_h / max(1, apparition_src.get_height()))
            size = (max(1, int(apparition_src.get_width() * scale)), max(1, int(apparition_src.get_height() * scale)))
            apparition = pygame.transform.scale(apparition_src, size)
            if fx.get("side") == "right":
                apparition = pygame.transform.flip(apparition, True, False)
            apparition.set_alpha(int(255 * remaining))
            gs.screen.blit(apparition, apparition.get_rect(center=(int(fx["x"]), int(fx["y"]))))
            return
        body_src = gs.JEVIL_IMAGES.get("body")
        face_src = gs.JEVIL_IMAGES.get("face_laugh")
        if body_src is None or face_src is None:
            return
        bob = math.sin(age * 22.0) * 2.0
        x, y = int(fx["x"]), int(fx["y"] + bob)

        # Scale from cropped sprite resources, not their original large canvases.
        body_w = 100 if fx.get("side") == "right" else 104
        body_h = max(1, int(round(body_w * body_src.get_height() / max(1, body_src.get_width()))))
        body = pygame.transform.scale(body_src, (body_w, body_h))
        body.set_alpha(int(255 * remaining))
        body_rect = body.get_rect(center=(x, y + 12))
        gs.screen.blit(body, body_rect)

        face_w = 59 if fx.get("side") == "right" else 62
        face_h = max(1, int(round(face_w * face_src.get_height() / max(1, face_src.get_width()))))
        face = pygame.transform.scale(face_src, (face_w, face_h))
        face.set_alpha(int(255 * remaining))
        face_rect = face.get_rect(midbottom=(x, body_rect.top + 1))
        gs.screen.blit(face, face_rect)

    def _draw_party_portraits(self):
        """Show party sprites during command selection and enemy attacks alike."""
        screen = gs.screen
        names = ("kris", "susie", "ralsei")
        centers = (ARENA.top + 40, ARENA.centery, ARENA.bottom - 40)
        alpha = int(255 - 135 * max(0.0, min(1.0, self.party_fade)))
        current_actor = self.current_actor if self.mode not in ("attack_intro", "attack") else -1
        current_command = None
        if current_actor >= 0 and self.mode == "command":
            commands = self._commands_for_actor()
            if 0 <= self.selected_command < len(commands):
                current_command = commands[self.selected_command]
        current_act = None
        if current_actor >= 0 and self.mode == "act":
            options = self._act_options()
            if 0 <= self.submenu_index < len(options):
                current_act = options[self.submenu_index]["name"]

        for index, (member, key, cy) in enumerate(zip(self.party, names, centers)):
            if member["hp"] <= 0:
                sprite_key = key + "_down"
            else:
                sprite_key = self.action_pose_overrides.get(index, key)
                # Action poses use the actual shipped art, fitted by its visible
                # pixels to the same character scale as the standing portrait.
                if sprite_key == key and index == 0 and (member["defending"] or
                                                        (index == current_actor and current_command == "DEFEND")):
                    sprite_key = "kris_defend"
                elif (sprite_key == key and index == 0 and index == current_actor
                      and self.mode == "act" and current_act == "Pirouette"):
                    sprite_key = "kris_piruette"
                elif index == 2 and index == current_actor and member["hp"] < member["max_hp"]:
                    sprite_key = "ralsei_damage"

            image = self._battle_art.get(sprite_key) or self._battle_art.get(key)
            if image is None:
                continue
            if member["hp"] <= 0:
                max_w, max_h = 132, 90
            else:
                max_w, max_h = 150, 100
            scale = min(max_h / max(1, image.get_height()), max_w / max(1, image.get_width()))
            size = (max(1, int(round(image.get_width() * scale))),
                    max(1, int(round(image.get_height() * scale))))
            portrait = pygame.transform.scale(image, size)
            if (index == 0 and sprite_key == "kris_piruette"):
                portrait = pygame.transform.rotate(portrait, math.sin(self.total_elapsed * 12.0) * 4.0)
            # All party sprites are bright while commands are chosen; fade them
            # only when Jevil's attack begins, as in the requested battle layout.
            portrait.set_alpha(255 if member["hp"] <= 0 else alpha)
            screen.blit(portrait, portrait.get_rect(center=(ARENA.left - 80, cy)))

    def _draw_hypnosis_fx(self):
        """Concentric rotating rings signal Hypnosis around Jevil."""
        if self.hypnosis_fx_remaining <= 0:
            return
        screen = gs.screen
        cx, cy = ARENA.right + 150, ARENA.centery - 4
        progress = 1.0 - self.hypnosis_fx_remaining / 2.8
        fade = max(0, min(255, int(255 * min(1.0, self.hypnosis_fx_remaining / 0.45, (1.0-progress) * 5))))
        ring_layer = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        for ring in range(3):
            radius = int(22 + ring * 16 + progress * 38)
            rect = pygame.Rect(cx - radius, cy - radius, radius * 2, radius * 2)
            pygame.draw.ellipse(ring_layer, (170, 120, 255, fade), rect, width=2)
            # Four small orbiting runes/circles per ring, rotating in opposite directions.
            angle0 = self.hypnosis_fx_elapsed * (1.7 + ring * 0.35) * (-1 if ring % 2 else 1)
            for j in range(4):
                angle = angle0 + j * math.pi / 2
                px = int(cx + math.cos(angle) * radius)
                py = int(cy + math.sin(angle) * radius)
                pygame.draw.circle(ring_layer, (215, 190, 255, fade), (px, py), 3 + ring % 2)
        screen.blit(ring_layer, (0, 0))

    def _draw_command_panel(self):
        """Draw three separate Deltarune-style party/action zones along the bottom."""
        screen = gs.screen
        self.command_rects = []
        self.submenu_rects = []
        self.party_card_rects = []

        panel_y = 540
        panel_h = 224
        panel_w = 374
        gap = 15
        panel_xs = (24, 24 + panel_w + gap, 24 + 2 * (panel_w + gap))
        enemy_turn = self.mode in ("attack_intro", "attack")
        show_command_buttons = not enemy_turn and not self.finished
        if enemy_turn:
            # The three action panels disappear during Jevil's turn. A compact HP
            # strip is drawn separately below, as in Deltarune's battle layout.
            return

        for i, member in enumerate(self.party):
            panel = pygame.Rect(panel_xs[i], panel_y, panel_w, panel_h)
            self.party_card_rects.append(panel)
            is_active_actor = (i == self.current_actor and i not in self.acted_this_turn
                               and member["hp"] > 0 and not enemy_turn and not self.finished)
            is_target = ((self.mode == "item_target" and i == self.item_target_index) or
                         (self.mode == "magic_target" and i == self.magic_target_index))
            down = member["hp"] <= 0
            color = member["color"] if not down else (100, 77, 91)
            subdued = tuple(max(35, int(c * 0.52)) for c in color)

            pygame.draw.rect(screen, (0, 0, 0), panel)
            frame_color = (255, 224, 105) if is_target else (color if is_active_actor else subdued)
            frame_width = 4 if is_active_actor or is_target else 2
            pygame.draw.rect(screen, frame_color, panel, width=frame_width)

            # Name / HP status row, laid out like the three separate Deltarune status boxes.
            self._draw_text(member["name"], (panel.x + 14, panel.y + 8),
                            color if not down else (125, 110, 121), True)
            hp_label = "DOWN" if down else f"HP {member['hp']}/{member['max_hp']}"
            hp_surf = font_ui_bold.render(hp_label, True, color if not down else (125, 110, 121))
            screen.blit(hp_surf, hp_surf.get_rect(topright=(panel.right - 14, panel.y + 9)))
            bar_rect = pygame.Rect(panel.x + 14, panel.y + 34, panel.width - 28, 10)
            self._draw_bar(bar_rect, max(0, member["hp"]), member["max_hp"],
                           member["color"] if not down else (95, 55, 68), (37, 28, 39))

            if not show_command_buttons:
                if enemy_turn:
                    label = "DODGE THE ATTACK!" if i == 0 else "STAY READY!"
                    self._draw_text(label, (panel.x + 14, panel.y + 65), (155, 150, 170), True)
                continue

            labels = ("FIGHT", "ACT", "ITEM", "DEFEND", "SPARE") if i == 0 else ("FIGHT", "MAGIC", "ITEM", "DEFEND")
            button_gap = 5
            inner_w = panel.width - 24
            button_w = (inner_w - button_gap * (len(labels) - 1)) // len(labels)
            button_y = panel.y + 57
            for j, label in enumerate(labels):
                rect = pygame.Rect(panel.x + 12 + j * (button_w + button_gap),
                                   button_y, button_w, 34)
                clickable = is_active_actor and self.mode == "command"
                selected = clickable and j == self.selected_command
                disabled = (label == "SPARE" and self.tiredness < 9) or down
                if selected:
                    bg, outline, fg = (22, 17, 7), DELTARUNE_GOLD, DELTARUNE_GOLD
                elif disabled or not is_active_actor:
                    bg, outline, fg = (7, 8, 12), (79, 73, 89), (106, 100, 117)
                else:
                    bg, outline, fg = (4, 5, 8), (204, 135, 70), (235, 204, 166)
                pygame.draw.rect(screen, bg, rect)
                pygame.draw.rect(screen, outline, rect, width=2 if selected else 1)
                label_surf = font_ui_bold.render(label, True, fg)
                # Keep DEFEND and other long commands comfortably inside each zone.
                if label_surf.get_width() > rect.width - 5:
                    label_surf = font_ui.render(label, True, fg)
                screen.blit(label_surf, label_surf.get_rect(center=rect.center))
                if clickable:
                    self.command_rects.append(rect)

            if not is_active_actor:
                continue

            content_y = panel.y + 101
            if self.mode == "command":
                pass  # Deliberately keep the command area free of keyboard hints and turn counters.
            elif self.mode in ("act", "magic"):
                options = self._act_options() if self.mode == "act" else self._magic_options()
                title = "ACT" if self.mode == "act" else f"{member['name']} MAGIC"
                self._draw_text(title, (panel.x + 14, content_y), (255, 222, 100), True)
                self.submenu_rects = []
                for j, option in enumerate(options):
                    rect = pygame.Rect(panel.x + 12, content_y + 23 + j * 26, panel.width - 24, 24)
                    self.submenu_rects.append(rect)
                    selected = j == self.submenu_index
                    enabled = option["enabled"]
                    fg = ((255, 228, 108) if selected else (226, 220, 235)) if enabled else (105, 98, 115)
                    pygame.draw.rect(screen, (20, 18, 26), rect)
                    if selected:
                        pygame.draw.rect(screen, (204, 145, 54), rect, width=1)
                    self._draw_text(("> " if selected else "  ") + option["name"],
                                    (rect.x + 6, rect.y + 3), fg, selected)

            elif self.mode == "item":
                self._draw_text("ITEM", (panel.x + 14, content_y), (255, 222, 100), True)
                self.submenu_rects = []
                for j, item in enumerate(self.inventory):
                    col, row = j // 6, j % 6
                    rect = pygame.Rect(panel.x + 10 + col * 178, content_y + 20 + row * 16,
                                       174, 16)
                    self.submenu_rects.append(rect)
                    selected = j == self.submenu_index
                    fg = (255, 226, 105) if selected else (210, 207, 220)
                    if item["count"] <= 0:
                        fg = (95, 89, 103)
                    self._draw_text((">" if selected else " ") + item["name"][:17] + f" x{item['count']}",
                                    (rect.x + 3, rect.y), fg, selected)

            elif self.mode == "item_target":
                self._draw_text("CHOOSE AN ALLY", (panel.x + 14, content_y), (255, 222, 100), True)

            elif self.mode == "magic_target":
                self._draw_text("HEAL PRAYER — TARGET", (panel.x + 14, content_y),
                                (255, 222, 100), True)
                self._draw_text("Select a living ally who needs HP", (panel.x + 14, content_y + 25),
                                (194, 185, 207))

            elif self.mode == "fight_timing":
                self._draw_text("TIME THE STRIKE!", (panel.x + 14, content_y), (255, 222, 100), True)
                bar = pygame.Rect(panel.x + 16, content_y + 52, panel.width - 32, 22)
                self.fight_bar_rect = bar
                pygame.draw.rect(screen, (28, 25, 38), bar)
                target = pygame.Rect(bar.centerx - 38, bar.y, 76, bar.height)
                pygame.draw.rect(screen, (44, 108, 68), target)
                pygame.draw.rect(screen, (155, 145, 175), bar, width=1)
                pygame.draw.line(screen, (255, 225, 90), (int(self.fight_cursor), bar.y - 3),
                                 (int(self.fight_cursor), bar.bottom + 3), 3)

            elif self.mode == "result":
                self._draw_text(self.result, (panel.x + 14, content_y), (255, 222, 100), True)

    def _draw_status_panel(self):
        """During the enemy turn, retain HP status but hide the action menu."""
        if self.mode not in ("attack_intro", "attack"):
            return
        screen = gs.screen
        panel_y = 742
        panel_h = 48
        panel_w = 374
        gap = 15
        panel_xs = (24, 24 + panel_w + gap, 24 + 2 * (panel_w + gap))
        for i, member in enumerate(self.party):
            panel = pygame.Rect(panel_xs[i], panel_y, panel_w, panel_h)
            color = member["color"] if member["hp"] > 0 else (105, 80, 92)
            pygame.draw.rect(screen, (0, 0, 0), panel)
            pygame.draw.rect(screen, DELTARUNE_WHITE, panel, width=2)
            self._draw_text(member["name"], (panel.x + 10, panel.y + 4), color, True)
            hp_label = "DOWN" if member["hp"] <= 0 else f"HP {member['hp']}/{member['max_hp']}"
            hp_surface = font_ui_bold.render(hp_label, True, color)
            screen.blit(hp_surface, hp_surface.get_rect(topright=(panel.right - 10, panel.y + 4)))
            bar = pygame.Rect(panel.x + 10, panel.y + 27, panel.width - 20, 9)
            self._draw_bar(bar, max(0, member["hp"]), member["max_hp"], color, (35, 28, 41))

    def _draw_tp_bar(self):
        """A vertical, bottom-up tension gauge anchored near the left screen edge."""
        screen = gs.screen
        pygame.draw.rect(screen, (5, 4, 8), TP_BAR)
        inner = TP_BAR.inflate(-6, -6)
        fraction = max(0.0, min(1.0, float(self.tp) / TP_MAX))
        fill_height = int(round(inner.height * fraction))
        if fill_height > 0:
            fill_rect = pygame.Rect(inner.x, inner.bottom - fill_height, inner.width, fill_height)
            pygame.draw.rect(screen, (222, 42, 62), fill_rect)
        pygame.draw.rect(screen, DELTARUNE_WHITE, TP_BAR, width=2)
        label = font_ui_bold.render("TP", True, DELTARUNE_GOLD)
        screen.blit(label, label.get_rect(midbottom=(TP_BAR.centerx, TP_BAR.top - 5)))
        percent = font_ui.render(f"{int(self.tp)}%", True, DELTARUNE_GOLD)
        screen.blit(percent, percent.get_rect(midtop=(TP_BAR.centerx, TP_BAR.bottom + 5)))

    def draw(self):
        screen = gs.screen
        screen.fill((4, 3, 10))
        # Jevil's HP is intentionally hidden; the fight is readable from his
        # animation/phase and ACT feedback rather than a visible numeric bar.
        self._draw_text("JEVIL", (46, 24), DELTARUNE_WHITE, True)
        self._draw_tp_bar()
        final = (self.mode in ("attack_intro", "attack") and self.current_attack
                 and self.current_attack["pattern"] == "final_chaos")
        if not final:
            self._draw_permanent_jevil()
        self._draw_hypnosis_fx()
        # In Deltarune, the bullet box and SOUL are absent while the party chooses
        # commands; they are revealed only for Jevil's attack and its short intro.
        if self.mode in ("attack_intro", "attack"):
            self._draw_arena()
            if not final:
                self._draw_party_portraits()
            self._draw_caster_fx()
            self._draw_scythe_intro_fx()
        else:
            self._draw_party_portraits()
        self._draw_rude_buster_fx()
        self._draw_damage_numbers()

        # Square-cornered, high-contrast dialogue frame like Deltarune.
        if not final:
            pygame.draw.rect(screen, (0, 0, 0), MESSAGE_RECT)  # type: ignore[arg-type]
            pygame.draw.rect(screen, DELTARUNE_WHITE, MESSAGE_RECT, width=2)  # type: ignore[arg-type]
            msg = self.message
            # Keep long action messages inside the dialog box.
            max_width = MESSAGE_RECT.width - 28
            if font_ui.size(msg)[0] > max_width:
                while msg and font_ui.size(msg + "...")[0] > max_width:
                    msg = msg[:-1]
                msg = msg.rstrip() + "..."
            rendered = font_ui.render(msg, True, (240, 232, 250))
            screen.blit(rendered, (MESSAGE_RECT.x + 14, MESSAGE_RECT.y + (MESSAGE_RECT.height - rendered.get_height()) // 2))  # type: ignore[arg-type]

        self._draw_command_panel()
        self._draw_status_panel()
        if self.debug_hitboxes:
            debug = font_ui.render("F3: visible bounds (blue), collision boxes (green)", True, (110, 255, 140))
            screen.blit(debug, (WIN_W - debug.get_width() - 12, WIN_H - 18))  # type: ignore[arg-type]
        if self.finished:
            veil = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
            veil.fill((0, 0, 0, 145))
            screen.blit(veil, (0, 0))  # type: ignore[arg-type]
            panel = pygame.Rect(190, 300, 820, 190)
            pygame.draw.rect(screen, (0, 0, 0), panel)  # type: ignore[arg-type]
            pygame.draw.rect(screen, DELTARUNE_WHITE, panel, width=3)  # type: ignore[arg-type]
            line1 = font_ui_bold.render(self.result, True, (255, 225, 105) if self.won else (255, 115, 145))
            line2_text = "PRESS ENTER TO RETURN TO THE CATALOG"
            if self.won and not gs.jevil_chess_checkmated:
                line2_text = "YOU MUST ALSO CHECKMATE JEVIL IN CHESS"
            line2 = font_ui.render(line2_text, True, (210, 198, 228))
            screen.blit(line1, line1.get_rect(center=(panel.centerx, panel.centery - 22)))  # type: ignore[arg-type]
            screen.blit(line2, line2.get_rect(center=(panel.centerx, panel.centery + 22)))  # type: ignore[arg-type]

        # Fade in from black over a short interval when the battle first appears.
        fade_progress = max(0.0, min(1.0, self.battle_fade_elapsed / 0.34))
        fade_alpha = int(round(255 * (1.0 - fade_progress)))
        if fade_alpha > 0:
            fade = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
            fade.fill((0, 0, 0, fade_alpha))
            screen.blit(fade, (0, 0))

    def open_game_review(self):
        """Open the chess-game review after either a Jevil victory or defeat."""
        gs.current_state = STATE_REVIEW
        gs.selected_square = None
        gs.review_scroll_offset = 0
        gs.review_history_scroll = 0
        gs.review_eval_bar_enabled = bool(gs.evaluate_moves)
        if not gs.review_analysis_started:
            gs.review_analysis_started = True
            try:
                from src.ai.analysis import start_full_game_analysis
                start_full_game_analysis()
            except Exception as exc:
                gs.review_analysis_started = False
                gs.review_analysis_done = True
                gs.review_analysis_refining = False
                gs.review_analysis_phase = "Analysis unavailable"
                print(f"[Jevil Battle]> Could not start Game Review: {exc}")

    def leave_to_catalog(self):
        gs.current_state = STATE_CATALOG
        gs.selected_bot = None
        gs.current_phrase = ""
        gs.is_typing = False
        gs.player_resigned = False
        gs.jevil_battle_started = False
        gs.jevil_exit_rect = None
        gs.gaster_turn_state = "IDLE"
        gs.gaster_animating = False
        gs.player_animating = False
        gs.stockfish_autoplay = False


_battle = None


def start_battle():
    """Create a clean turn-based Jevil battle after the chess match ends."""
    global _battle
    _battle = JevilBattle()
    gs.jevil_battle_started = True
    gs.jevil_battle_won = False
    gs.jevil_full_defeated = False
    gs.current_phrase = ""
    gs.is_typing = False
    gs.gaster_char_count = 0
    try:
        from src.audio.audio import speech_channel
        if speech_channel is not None:
            speech_channel.stop()
    except Exception:
        pass


def update_battle(dt_ms):
    global _battle
    if _battle is None:
        start_battle()
    if _battle is not None:
        _battle.update(dt_ms)


def draw_battle():
    global _battle
    if _battle is None:
        start_battle()
    if _battle is not None:
        _battle.draw()


def handle_battle_event(event):
    """Route battle controls; after the result, confirmation returns to the catalog."""
    global _battle
    if _battle is None:
        return False
    return _battle.handle_event(event)
