"""Инициализация pygame runtime до импорта модулей, которым нужны display/audio."""
import threading
import os
import ctypes
from pathlib import Path
import chess.engine
import pygame
from src.core import game_state as gs
from src.core.settings import *

def _physical_memory_mb():
    """Return installed physical RAM in MiB without adding third-party dependencies."""
    try:
        if os.name == "nt":
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = MEMORYSTATUSEX()
            status.dwLength = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return max(256, int(status.ullTotalPhys // (1024 * 1024)))
        if hasattr(os, "sysconf"):
            page_size = os.sysconf("SC_PAGE_SIZE")
            page_count = os.sysconf("SC_PHYS_PAGES")
            if page_size > 0 and page_count > 0:
                return max(256, int(page_size * page_count // (1024 * 1024)))
    except (AttributeError, OSError, ValueError, TypeError):
        pass
    return None


def _clamp_engine_option(engine, name, requested):
    """Clamp a desired spin option to the range advertised by this exact engine."""
    option = engine.options.get(name)
    if option is None:
        return None
    try:
        value = int(requested)
        minimum = getattr(option, "min", None)
        maximum = getattr(option, "max", None)
        if minimum is not None:
            value = max(int(minimum), value)
        if maximum is not None:
            value = min(int(maximum), value)
        return value
    except (TypeError, ValueError, AttributeError):
        return None


def _configure_engine_resources(engines):
    """Auto-tune CPU threads and the shared hash-memory budget for available UCI engines."""
    unique_engines = []
    for name, engine in engines:
        if engine is not None and all(engine is not existing for _, existing in unique_engines):
            unique_engines.append((name, engine))
    if not unique_engines:
        return

    logical_cpus = max(1, os.cpu_count() or 1)
    # Both main engines stay resident, and Game Review may also start two
    # one-thread Stockfish workers. Do not give every loaded engine all CPUs:
    # divide the main-engine budget and reserve capacity for review/UI/Windows.
    review_reserve = min(2, max(0, logical_cpus - 2))
    main_engine_budget = max(1, logical_cpus - 1 - review_reserve)
    requested_threads = max(1, main_engine_budget // len(unique_engines))

    physical_ram_mb = _physical_memory_mb() or 4096
    # Both engines remain loaded, so divide a shared budget between them.
    # 1/4 RAM (capped at 8 GiB) is a better Stockfish default than the former
    # 1/8 allocation, while leaving ample memory for Windows, pygame and assets.
    total_hash_budget_mb = min(8192, max(128, physical_ram_mb // 4))
    hash_engines = [(name, engine) for name, engine in unique_engines if "Hash" in engine.options]
    per_engine_hash_mb = max(16, total_hash_budget_mb // max(1, len(hash_engines)))

    for name, engine in unique_engines:
        options = engine.options
        config = {}
        threads = _clamp_engine_option(engine, "Threads", requested_threads)
        if threads is not None:
            config["Threads"] = threads

        if "Hash" in options:
            hash_mb = _clamp_engine_option(engine, "Hash", per_engine_hash_mb)
            if hash_mb is not None:
                config["Hash"] = hash_mb

        if config:
            try:
                # Stockfish recommends setting Hash after Threads.
                engine.configure(config)
                print(
                    f"[Engine Config]> {name}: "
                    f"Threads={config.get('Threads', 'default')}, "
                    f"Hash={config.get('Hash', 'default')} MB"
                )
            except Exception as exc:
                print(f"[Engine Config]> Не удалось настроить {name}: {exc}")


def initialize():
    pygame.init()
    if gs.engine_lock is None:
        gs.engine_lock = threading.Lock()
    if gs.current_state is None:
        gs.current_state = STATE_MENU
    if not pygame.mixer.get_init():
        try:
            pygame.mixer.init()
        except pygame.error:
            pass
    if not pygame.display.get_init():
        pygame.display.init()
    if not hasattr(gs, "is_fullscreen"):
        gs.is_fullscreen = False
    if pygame.display.get_surface() is None:
        pygame.display.set_caption("JDH-Chess")
        gs.screen = pygame.display.set_mode((WIN_W, WIN_H))
    elif gs.screen is None:
        gs.screen = pygame.display.get_surface()
    if gs.clock is None:
        gs.clock = pygame.time.Clock()
    return gs.screen


def set_fullscreen(enabled=None):
    """Switch the fixed 1200x800 game surface between windowed and fullscreen.

    pygame.SCALED keeps the existing UI coordinates intact and scales the
    rendered game to the monitor while preserving its aspect ratio.
    """
    current = bool(getattr(gs, "is_fullscreen", False))
    target = (not current) if enabled is None else bool(enabled)
    if target == current:
        return gs.screen

    flags = pygame.FULLSCREEN | pygame.SCALED if target else 0
    try:
        gs.screen = pygame.display.set_mode((WIN_W, WIN_H), flags)
        pygame.display.set_caption("JDH-Chess")
    except pygame.error as exc:
        print(f"[Display]> Не удалось переключить режим экрана: {exc}")
        return gs.screen

    gs.is_fullscreen = target
    return gs.screen


def load_engines():
    """Best-effort load of bundled UCI engines; safe to call more than once."""
    if gs.engine_status is None:
        gs.engine_status = {"stockfish": "not loaded", "reckless": "not loaded"}

    # Stockfish
    if gs.engine_stockfish is None:
        try:
            resolved = str(Path(STOCKFISH_PATH).resolve())
            gs.engine_stockfish = chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH)
            gs.engine_status["stockfish"] = "OK"
            if gs.engine is None:
                gs.engine = gs.engine_stockfish
            engine_id = getattr(gs.engine_stockfish, "id", {})
            engine_name = engine_id.get("name", "Stockfish") if isinstance(engine_id, dict) else str(engine_id)
            print(f"[Gaster Core]> {engine_name} загружен: {resolved}")
        except Exception as e:
            gs.engine_status["stockfish"] = f"error: {e}"
            print(f"ВНИМАНИЕ: не удалось загрузить Stockfish ({Path(STOCKFISH_PATH).resolve()}): {e}")

    # Reckless candidates
    if gs.engine_reckless is None:
        errors = []
        for candidate in RECKLESS_PATH_CANDIDATES:
            try:
                resolved = str(Path(candidate).resolve())
                gs.engine_reckless = chess.engine.SimpleEngine.popen_uci(candidate)
                gs.engine_status["reckless"] = "OK"
                engine_id = getattr(gs.engine_reckless, "id", {})
                engine_name = engine_id.get("name", "Reckless") if isinstance(engine_id, dict) else str(engine_id)
                print(f"[Gaster Core]> {engine_name} загружен: {resolved}")
                break
            except Exception as e:
                errors.append(f"{candidate}: {e}")
        if gs.engine_reckless is None:
            gs.engine_status["reckless"] = f"error: {'; '.join(errors)}"
            print("[Gaster Core]> Reckless.exe недоступен. True Form будет работать на доступном движке.")

    _configure_engine_resources((
        ("Stockfish", gs.engine_stockfish),
        ("Reckless", gs.engine_reckless),
    ))
    return gs.engine


def quit_engines():
    """Stop review work before closing its UCI processes.

    Closing a SimpleEngine while a worker is in ``analyse()`` causes the exact
    ``engine event loop dead`` / ``process died unexpectedly (exit code: 0)``
    errors seen when the Pygame window is closed mid-review. Invalidate the
    generation first, let current bounded searches finish, and only then quit.
    """
    from src.ai import timed_bot
    timed_bot.shutdown()
    gs.review_analysis_gen += 1
    review_thread = gs.review_analysis_thread
    if (
        review_thread is not None
        and review_thread.is_alive()
        and review_thread is not threading.current_thread()
    ):
        print("[Shutdown]> Останавливаю Game Review перед закрытием движков...")
        review_thread.join(timeout=30.0)
        if review_thread.is_alive():
            print("[Shutdown]> Game Review не завершился за 30 с; закрываю движки принудительно.")

    engines = []
    all_engines = (gs.engine_stockfish, gs.engine_reckless, gs.engine, *tuple(gs.review_worker_engines))
    for eng in all_engines:
        if eng is not None and all(eng is not item for item in engines):
            engines.append(eng)
    for eng in engines:
        try:
            eng.quit()
        except Exception:
            pass
    gs.engine = None
    gs.engine_stockfish = None
    gs.engine_reckless = None
    gs.review_worker_engines = []
