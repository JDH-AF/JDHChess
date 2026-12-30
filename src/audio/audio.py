"""Аудио: случайные плейлисты фоновой музыки и звуковые каналы.

Каждый экран выбирает треки из собственного тематического пула. Треки
перемешиваются без повторов до исчерпания пула; после окончания композиции
автоматически запускается следующая. Старый вызов play_screen_music("menu")
сохранён, но теперь имя экрана обозначает пул, а не единственный файл.
"""
import random
from pathlib import Path
from typing import Iterable, Optional, Union

import pygame
from src.core import game_state as gs
from src.core.settings import SCREEN_MUSIC_VOLUME, PROJECT_ROOT

BOT_THEME_MUSIC_VOLUME = SCREEN_MUSIC_VOLUME * 0.35

# Совместимость с голосовыми репликами: dialogue.py и jevil_battle.py
# импортируют speech_channel напрямую. Инициализация микшера здесь сохранена
# из исходной версии проекта, чтобы канал существовал до первого диалога.
if not pygame.mixer.get_init():
    try:
        pygame.mixer.init()
    except pygame.error:
        pass

speech_channel = pygame.mixer.Channel(1) if pygame.mixer.get_init() else None
try:
    # Selels's 60 ms blips need their own channel; they must not cut off JDH/Gaster.
    selels_speech_channel = pygame.mixer.Channel(2) if pygame.mixer.get_init() else None
except pygame.error:
    selels_speech_channel = speech_channel

__all__ = ["BOT_THEME_MUSIC_VOLUME", "MUSIC_POOLS", "play_screen_music",
           "speech_channel", "selels_speech_channel"]
MUSIC_EXTENSIONS = (".mp3", ".ogg", ".wav")

# All seven ASTRA tracks are available in every music pool. Selels's pool
# gives each ASTRA track a 2x draw weight without repeating tracks in a cycle.
ASTRA_TRACKS = (
    "Akira Astra",
    "Astra Forest Glade",
    "Astra Sirius",
    "Astra the promenade",
    "Astra #U0424#U043e#U043d #U041f#U043e#U043c#U0435#U0449#U0435#U043d#U0438#U0435",
    "Intro Astra",
    "Train sound 2",
)

# Имя — это сцена/режим, значение — кандидаты для случайного плейлиста.
# Тематические плейлисты используют и музыку из music_pool, и отдельные
# композиции из sounds/. Все фоновые треки доступны хотя бы в одном режиме.
MUSIC_POOLS = {
    "menu": (
        "menu", "catalog",
        "Toby_Fox_-_Snowy_Undertale_OST_(mp3.pm).mp3",
        "deltarune_13 Field of Hopes and Dreams",
        "church_zone2_alt_longer_test", "second_church", "cliff",
        "4rd_sanctuary", "board_4", "ch3_karaoke_full",
        "Flowerman_Arrangement", "glacier", "man", "man_2", "man_nes", "pink",
        *ASTRA_TRACKS,
    ),
    "catalog": (
        "catalog", "menu", "review", "berdly_theme",
        "Toby_Fox_-_Snowy_Undertale_OST_(mp3.pm).mp3",
        "deltarune_13 Field of Hopes and Dreams",
        "church_zone2_alt_longer_test", "second_church",
        *ASTRA_TRACKS,
    ),
    "gaster": (
        "GASTER_THEME", "church_zone2_alt_longer_test", "second_church",
        "cliff", "Toby_Fox_-_Snowy_Undertale_OST_(mp3.pm).mp3", "titan_battle",
        *ASTRA_TRACKS,
    ),
    "jdh": (
        "JDH_theme", "berdly_theme", "pirate_zone",
        "deltarune_13 Field of Hopes and Dreams",
        "Toby_Fox_-_Snowy_Undertale_OST_(mp3.pm).mp3",
        "church_zone2_alt_longer_test", "second_church",
        *ASTRA_TRACKS,
    ),
    "selels": (
        "pirate_zone", "berdly_theme", "cliff", "JDH_theme",
        "Toby_Fox_-_Snowy_Undertale_OST_(mp3.pm).mp3",
        *ASTRA_TRACKS,
    ),
    # Партия с Джевилом и бой с ним: по одному треку, он зацикливается.
    "jevil": ("The_Circus",),
    "jevil_battle": ("THE WORLD REVOLVING",),
    "custom": (
        "menu", "catalog", "review", "pirate_zone",
        "Toby_Fox_-_Snowy_Undertale_OST_(mp3.pm).mp3",
        "deltarune_13 Field of Hopes and Dreams",
        "church_zone2_alt_longer_test", "second_church",
        "4rd_sanctuary", "board_4", "ch3_karaoke_full",
        "Flowerman_Arrangement", "glacier", "man", "man_2", "man_nes", "pink",
        "spamton_neo_mix_ex_wip",
        *ASTRA_TRACKS,
    ),
    "versus": (
        "menu", "catalog", "review", "berdly_theme", "cliff",
        "pirate_zone", "spamton_battle",
        "Toby_Fox_-_Snowy_Undertale_OST_(mp3.pm).mp3",
        "deltarune_13 Field of Hopes and Dreams",
        "church_zone2_alt_longer_test", "second_church",
        "joker", "kingboss", "knight", "pumpkin_boss", "titan_battle",
        *ASTRA_TRACKS,
    ),
    "review": (
        "review", "catalog", "cliff",
        "Toby_Fox_-_Snowy_Undertale_OST_(mp3.pm).mp3",
        "deltarune_13 Field of Hopes and Dreams",
        "church_zone2_alt_longer_test", "second_church",
        *ASTRA_TRACKS,
    ),
}

# Пул и перемешанные остатки живут только в этом модуле — это не даёт
# игровому циклу (который вызывает функцию каждый кадр) перезапускать трек.
_current_pool_key = None
_current_volume = SCREEN_MUSIC_VOLUME
_music_started = False
_pool_bags = {}
_last_played_track = None


def _track_path(track_name: str) -> Optional[Path]:
    """Найти композицию; поддерживаются как имена без расширения, так и файл."""
    candidate = Path(str(track_name))
    if candidate.suffix.lower() in MUSIC_EXTENSIONS:
        candidates = (PROJECT_ROOT / "sounds" / candidate.name,
                      PROJECT_ROOT / "sounds" / "music_pool" / candidate.name)
    else:
        candidates = tuple(
            folder / f"{candidate.name}{ext}"
            for folder in (PROJECT_ROOT / "sounds", PROJECT_ROOT / "sounds" / "music_pool")
            for ext in MUSIC_EXTENSIONS
        )
    for path in candidates:
        if path.is_file():
            return path
    return None


def _normalise_pool(pool: Union[str, Iterable[str]]) -> tuple:
    """Получить стабильный ключ и список существующих файлов выбранного пула."""
    if isinstance(pool, str):
        tracks = MUSIC_POOLS.get(pool)
        # Обратная совместимость: неизвестное строковое имя считается одним
        # конкретным треком, как это работало в старой версии audio.py.
        if tracks is None:
            tracks = (pool,)
        key = pool
    else:
        tracks = tuple(str(item) for item in pool)
        key = ("custom-pool",) + tracks

    available = []
    seen = set()
    for track in tracks:
        path = _track_path(track)
        if path is not None:
            resolved_name = path.name
            if resolved_name not in seen:
                available.append(track)
                seen.add(resolved_name)
    return key, tuple(available)


def _next_track(pool_key, tracks) -> Optional[str]:
    """Choose a weighted track without repeats inside the current pool cycle."""
    global _last_played_track
    if not tracks:
        return None
    bag = _pool_bags.get(pool_key)
    if not bag:
        bag = list(tracks)
        _pool_bags[pool_key] = bag

    # Avoid a repeat across adjacent screens whenever another track is available.
    eligible = [track for track in bag if track != _last_played_track] or list(bag)
    is_selels = pool_key == "selels"
    weights = [2.0 if is_selels and track in ASTRA_TRACKS else 1.0 for track in eligible]
    track = random.choices(eligible, weights=weights, k=1)[0]
    bag.remove(track)
    _last_played_track = track
    return track


def _start_next_track(pool_key, tracks, volume) -> bool:
    """Запустить следующую доступную композицию из текущего пула."""
    global _music_started
    if not pygame.mixer.get_init() or not tracks:
        _music_started = False
        gs.current_music_track = None
        return False

    # Если файл повреждён или кодек не поддержан, пропускаем его и пробуем
    # следующий. Ограничение числа попыток защищает от бесконечного цикла.
    for _ in range(len(tracks)):
        track = _next_track(pool_key, tracks)
        if track is None:
            break
        path = _track_path(track)
        if path is None:
            continue
        try:
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.set_volume(volume)
            pygame.mixer.music.play()  # один проход; следующий трек выберется случайно
            gs.current_music_track = path.stem
            _music_started = True
            return True
        except (pygame.error, OSError, RuntimeError) as exc:
            print(f"[Audio]> Не удалось запустить {path.name}: {exc}")
            continue

    _music_started = False
    gs.current_music_track = None
    return False


def play_screen_music(pool_name, volume=None):
    """Проигрывать случайный трек пула и автоматически переходить к следующему.

    Функцию можно безопасно вызывать каждый кадр. При смене сцены выбирается
    новая композиция; пока она играет, повторных загрузок нет.
    """
    global _current_pool_key, _current_volume, _music_started

    if not pygame.mixer.get_init():
        gs.current_music_track = None
        _current_pool_key = None
        _music_started = False
        return

    if pool_name is None:
        if _music_started or gs.current_music_track is not None:
            pygame.mixer.music.stop()
        gs.current_music_track = None
        _current_pool_key = None
        _music_started = False
        return

    pool_key, tracks = _normalise_pool(pool_name)
    next_volume = volume if volume is not None else SCREEN_MUSIC_VOLUME
    try:
        next_volume = max(0.0, min(1.0, float(next_volume)))
    except (TypeError, ValueError):
        next_volume = SCREEN_MUSIC_VOLUME

    pool_changed = pool_key != _current_pool_key
    if pool_changed:
        _current_pool_key = pool_key
        _current_volume = next_volume
        _music_started = False
    elif next_volume != _current_volume:
        _current_volume = next_volume
        try:
            pygame.mixer.music.set_volume(_current_volume)
        except pygame.error:
            pass

    if not tracks:
        if _music_started or gs.current_music_track is not None:
            pygame.mixer.music.stop()
        gs.current_music_track = None
        _music_started = False
        return

    try:
        playing = bool(pygame.mixer.music.get_busy())
    except pygame.error:
        playing = False

    if pool_changed or not _music_started or not playing:
        _start_next_track(pool_key, tracks, _current_volume)
