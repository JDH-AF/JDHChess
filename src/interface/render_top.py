"""Верхняя панель партии."""
import random
import pygame
from src.core import game_state as gs
from src.core.settings import *
from src.audio.assets import get_glyph_surface, gaster_font
def draw_top_panel():
    pygame.draw.rect(gs.screen, COLOR_TOP_BG, pygame.Rect(0, 0, WIN_W, TOP_HEIGHT))#type: ignore
    pygame.draw.line(gs.screen, (50, 50, 50), (0, TOP_HEIGHT), (WIN_W, TOP_HEIGHT), width=2)#type: ignore
    status_y = 6


    show_character_dialogue = (
        gs.selected_bot in (1, 2, 4, 5)
        or (gs.bot_vs_bot and gs.current_speaker in ("jdh", "jevil", "selels"))
    )
    if show_character_dialogue and gs.current_phrase:
        box_x = WIN_W // 2 - 50
        rect = pygame.Rect(box_x, 20, WIN_W - box_x - 30, TOP_HEIGHT - 40)
        pygame.draw.rect(gs.screen, (0, 0, 0), rect, border_radius=10)#type: ignore
        pygame.draw.rect(gs.screen, (255, 255, 255), rect, width=2, border_radius=10)#type: ignore
        if gs.current_speaker == "jdh":
            text_color = COLOR_LIGHT_JDH
        elif gs.current_speaker == "jevil":
            text_color = (210, 178, 255)
        elif gs.current_speaker == "selels":
            text_color = COLOR_LIGHT_SELELS
        else:
            text_color = COLOR_TEXT_GASTER
        for idx in range(gs.gaster_char_count):   
            char, bx, by = gs.gaster_positions[idx]
            if gs.current_speaker in ("jdh", "selels"):
                jx, jy = bx, by       # JDH and Selels speak with a stable typewriter line
            else:
                jx = bx + random.choice([-1, 0, 1])   
                jy = by + random.choice([-1, 0, 1])   
            surf = get_glyph_surface(char, gaster_font, text_color)
            if surf: gs.screen.blit(surf, (jx, jy))#type: ignore
