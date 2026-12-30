import os
import sys
import threading
from pathlib import Path
import chess
import chess.engine
import pygame

from src.core import game_state as gs
from src.core.settings import *
from src.core.runtime import initialize, load_engines

# Окно, шрифты, mixer и display подготавливаются до импорта модулей ресурсов.
initialize()
gs.current_state = STATE_MENU
gs.APP_FONT_PATH = None

# Импорт модулей после инициализации pygame.
from src.audio import assets
assets.initialize_assets()
from src.audio import audio
from src.chess import geometry
from src.characters import dialogue
from src.ai import bots
from src.ai import analysis
from src.interface import review
from src.core import game_actions
from src.interface import custom_ui
from src.interface import render_board
from src.interface import render_top
from src.interface import render_characters
from src.interface import render_menu

# Инициализация статистики/анализа.
gs.move_stats = analysis.make_empty_move_stats()
analysis.start_eval_worker()

# Опциональные внешние аномалии Gaster не должны ломать запуск игры.
try:
    from src.characters.gaster_anomalies import GasterAnomalies
    gaster_brain = GasterAnomalies()
    bots.gaster_brain = gaster_brain
except Exception as e:
    gaster_brain = None
    print(f"[Система]> Модуль шифрования/нейросети недоступен, пропускаем: {e}")

# Загрузка шахматных движков.
load_engines()

# Старый ch.py экспортировал функции напрямую. Оставляем это поведение,
# чтобы сторонние скрипты/старые импорты не пришлось переписывать.
from src.audio.assets import *
from src.audio.audio import *
from src.chess.geometry import *
from src.characters.dialogue import *
from src.ai.bots import *
from src.ai.analysis import *
from src.interface.review import *
from src.core.game_actions import *
from src.interface.custom_ui import *
from src.interface.render_board import *
from src.interface.render_top import *
from src.interface.render_characters import *
from src.interface.render_menu import *

if __name__ == "__main__":
    from src.core.main_loop import run
    run()
