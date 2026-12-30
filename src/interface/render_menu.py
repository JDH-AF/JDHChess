"""Главное меню и каталог ботов."""
import math
import random
import pygame
from src.core import game_state as gs
from src.core.settings import *
from src.ai.bots import elo_tier_info, skill_to_elo
from src.audio.assets import (
    font_ui, font_emoji, MENU_FIGURE_FONT, MENU_FONT_TITLE, MENU_FONT_SUBTITLE,
    MENU_FONT_SECTION, MENU_FONT_BTN, MENU_FONT_DESC, MENU_FONT_FOOTER,
)

menu_bg_figures = []
MENU_FIGURE_CHARS = ["♚", "♛", "♜", "♝", "♞", "♟", "♔", "♕", "♖", "♗", "♘", "♙"]
MENU_GRADIENT = None
_scaled_menu_gradient_cache = {}
def build_menu_gradient():
    surf = pygame.Surface((WIN_W, WIN_H))
    top_color = (12, 11, 16)
    bottom_color = (34, 18, 24)
    for y in range(WIN_H):
        t = y / WIN_H
        r = int(top_color[0] + (bottom_color[0] - top_color[0]) * t)
        g = int(top_color[1] + (bottom_color[1] - top_color[1]) * t)
        b = int(top_color[2] + (bottom_color[2] - top_color[2]) * t)
        pygame.draw.line(surf, (r, g, b), (0, y), (WIN_W, y))
    return surf

MENU_GRADIENT = build_menu_gradient()

def spawn_and_draw_menu_figures():
    if random.random() < 0.09 and len(menu_bg_figures) < 36:
        x = random.randint(30, WIN_W - 30)
        y = WIN_H + 70
        vx = random.uniform(-0.15, 0.15)
        vy = random.uniform(-0.7, -0.3)
        size = random.randint(60, 100)
        alpha = random.randint(16, 38)
        char = random.choice(MENU_FIGURE_CHARS)
        rot = random.uniform(-10, 10)
        menu_bg_figures.append([x, y, vx, vy, size, alpha, char, rot])

    for f in menu_bg_figures[:]:
        f[0] += f[2]
        f[1] += f[3]
        if f[1] < -120:
            menu_bg_figures.remove(f)
            continue

        glyph = MENU_FIGURE_FONT.render(f[6], True, (95, 95, 108))
        gh = glyph.get_height() or 1
        scale = f[4] / gh
        glyph = pygame.transform.rotozoom(glyph, f[7], scale)
        glyph.set_alpha(f[5])
        gs.screen.blit(glyph, (int(f[0] - glyph.get_width() / 2), int(f[1] - glyph.get_height() / 2)))#type: ignore

def spawn_and_draw_menu_embers():
    """Тлеющие угольки, всплывающие снизу вверх — тот же эффект, что и в меню."""
    if random.random() < 0.3:
        x = random.randint(0, WIN_W)
        y = WIN_H + 10
        vx = random.uniform(-0.5, 0.5)
        vy = random.uniform(-2, -0.5)
        rad = random.randint(2, 4)
        flicker = random.uniform(0.6, 1.0)
        gs.menu_particles.append([x, y, vx, vy, rad, flicker])

    for p in gs.menu_particles[:]:
        p[0] += p[2]
        p[1] += p[3]
        if p[1] < -10:
            gs.menu_particles.remove(p)
        else:
            flick = p[5]
            ember_core = (int(255 * flick), int(120 * flick), int(20 * flick))
            pygame.draw.circle(gs.screen, (12, 10, 10), (int(p[0]), int(p[1])), p[4] + 1)#type: ignore
            pygame.draw.circle(gs.screen, ember_core, (int(p[0]), int(p[1])), p[4] - 1)#type: ignore

def draw_atmospheric_background():

    surf_h = gs.screen.get_height()#type: ignore
    if surf_h == MENU_GRADIENT.get_height():#type: ignore
        gs.screen.blit(MENU_GRADIENT, (0, 0))#type: ignore
    else:
        cached = _scaled_menu_gradient_cache.get(surf_h)
        if cached is None:
            cached = pygame.transform.smoothscale(MENU_GRADIENT, (WIN_W, surf_h))#type: ignore
            _scaled_menu_gradient_cache[surf_h] = cached
        gs.screen.blit(cached, (0, 0))#type: ignore
    spawn_and_draw_menu_figures()
    spawn_and_draw_menu_embers()

def draw_menu():
    draw_atmospheric_background()

    title_str = "JDH-CHESS"
    title_y = WIN_H // 3 - 55

    glow_surf = MENU_FONT_TITLE.render(title_str, True, (150, 25, 25))
    glow_surf.set_alpha(70)
    title_x = WIN_W // 2 - glow_surf.get_width() // 2
    for ox, oy in [(-3, 0), (3, 0), (0, -3), (0, 3), (-2, -2), (2, 2)]:
        gs.screen.blit(glow_surf, (title_x + ox, title_y + oy))#type: ignore

    title_surf = MENU_FONT_TITLE.render(title_str, True, (238, 238, 242))
    gs.screen.blit(title_surf, (title_x, title_y))#type: ignore

    subtitle_surf = MENU_FONT_SUBTITLE.render("alfa", True, (150, 65, 65))
    gs.screen.blit(subtitle_surf, (WIN_W // 2 - subtitle_surf.get_width() // 2, title_y + 62))#type: ignore

    # Persistent approximate rating, earned only in games without SF Auto.
    elo_value = getattr(gs, "player_elo", None)
    elo_label = f"YOUR EST. RATING: ~{elo_value}" if elo_value is not None else "YOUR EST. RATING: —"
    elo_surf = MENU_FONT_DESC.render(elo_label, True, (210, 175, 100))
    gs.screen.blit(elo_surf, (WIN_W // 2 - elo_surf.get_width() // 2, title_y + 88))#type: ignore

    line_w = 300
    line_y = WIN_H // 2 - 55
    pygame.draw.line(gs.screen, (70, 30, 30), (WIN_W // 2 - line_w // 2, line_y), (WIN_W // 2 + line_w // 2, line_y), 1)#type: ignore

    start_rect = pygame.Rect(WIN_W // 2 - 140, WIN_H // 2, 280, 68)
    is_hover = start_rect.collidepoint(pygame.mouse.get_pos())

    pulse = (math.sin(pygame.time.get_ticks() * 0.004) + 1) / 2   # 0..1 мягкая пульсация
    glow_rect = start_rect.inflate(14 + pulse * 8, 14 + pulse * 8)
    glow_surf2 = pygame.Surface(glow_rect.size, pygame.SRCALPHA)
    glow_alpha = int(50 + pulse * 40) if is_hover else int(20 + pulse * 20)
    pygame.draw.rect(glow_surf2, (220, 120, 40, glow_alpha), glow_surf2.get_rect(), border_radius=14)
    gs.screen.blit(glow_surf2, glow_rect.topleft)#type: ignore

    shadow_rect = start_rect.inflate(10, 10)
    shadow_surf = pygame.Surface(shadow_rect.size, pygame.SRCALPHA)
    pygame.draw.rect(shadow_surf, (0, 0, 0, 90), shadow_surf.get_rect(), border_radius=10)
    gs.screen.blit(shadow_surf, shadow_rect.topleft)#type: ignore

    btn_color = COLOR_BTN_HOVER if is_hover else COLOR_BTN
    border_color = (215, 60, 60) if is_hover else (110, 35, 35)
    pygame.draw.rect(gs.screen, btn_color, start_rect, border_radius=8)#type: ignore
    pygame.draw.rect(gs.screen, border_color, start_rect, 2, border_radius=8)#type: ignore

    text1 = MENU_FONT_BTN.render("START", True, (255, 110, 110) if is_hover else (215, 75, 75))
    gs.screen.blit(text1, (start_rect.centerx - text1.get_width() // 2, start_rect.centery - text1.get_height() // 2))#type: ignore

    footer_surf = MENU_FONT_FOOTER.render("chess core © JDH Labs", True, (75, 75, 85))
    gs.screen.blit(footer_surf, (WIN_W // 2 - footer_surf.get_width() // 2, WIN_H - 40))#type: ignore

    return start_rect

def draw_catalog():
    gs.screen.blit(MENU_GRADIENT, (0, 0))#type: ignore

    title_surf = MENU_FONT_TITLE.render("SELECT OPPONENT", True, (238, 238, 242))
    title_y = 60  # <-- Поднимаем заголовок и все кнопки ближе к верху
    gs.screen.blit(title_surf, (WIN_W // 2 - title_surf.get_width() // 2, title_y))#type: ignore

    line_w = 300
    line_y = title_y + 70
    pygame.draw.line(gs.screen, (70, 30, 30), (WIN_W // 2 - line_w // 2, line_y), (WIN_W // 2 + line_w // 2, line_y), 1)#type: ignore

    section_surf = MENU_FONT_SECTION.render("CHOOSE YOUR OPPONENT", True, (185, 185, 195))
    gs.screen.blit(section_surf, (WIN_W // 2 - section_surf.get_width() // 2, line_y + 12))#type: ignore

    btn_w, btn_h, gap = 420, 68, 20
    start_y = line_y + 55
    bot_rects = {}

    for i, bot in enumerate(BOT_CATALOG):
        base_rect = pygame.Rect(WIN_W // 2 - btn_w // 2, start_y + i * (btn_h + gap), btn_w, btn_h)
        is_hover = base_rect.collidepoint(pygame.mouse.get_pos())
        bot_rects[bot["id"]] = base_rect

        rect = base_rect.inflate(6, 6) if is_hover else base_rect

        glow_rect = rect.inflate(16, 16)
        glow_surf = pygame.Surface(glow_rect.size, pygame.SRCALPHA)
        glow_alpha = 60 if is_hover else 18
        pygame.draw.rect(glow_surf, (220, 60, 60, glow_alpha), glow_surf.get_rect(), border_radius=14)
        gs.screen.blit(glow_surf, glow_rect.topleft)#type: ignore

        shadow_rect = rect.inflate(10, 10)
        shadow_surf = pygame.Surface(shadow_rect.size, pygame.SRCALPHA)
        pygame.draw.rect(shadow_surf, (0, 0, 0, 90), shadow_surf.get_rect(), border_radius=10)
        gs.screen.blit(shadow_surf, shadow_rect.topleft)#type: ignore

        btn_color = COLOR_BTN_HOVER if is_hover else COLOR_BTN
        border_color = (215, 60, 60) if is_hover else (110, 35, 35)
        pygame.draw.rect(gs.screen, btn_color, rect, border_radius=8)#type: ignore
        pygame.draw.rect(gs.screen, border_color, rect, 2, border_radius=8)#type: ignore

        # уголки-акценты по краям карточки
        corner = 14
        for cx, cy, dx, dy in [(rect.left, rect.top, 1, 1), (rect.right, rect.top, -1, 1),
                                (rect.left, rect.bottom, 1, -1), (rect.right, rect.bottom, -1, -1)]:
            pygame.draw.line(gs.screen, border_color, (cx, cy), (cx + corner * dx, cy), 2)#type: ignore
            pygame.draw.line(gs.screen, border_color, (cx, cy), (cx, cy + corner * dy), 2)#type: ignore

        icon_surf = font_emoji.render(bot.get("icon", "♟️"), True, (255, 255, 255))
        icon_x = rect.left + 26
        gs.screen.blit(icon_surf, (icon_x - icon_surf.get_width() // 2, rect.centery - icon_surf.get_height() // 2))#type: ignore

        name_surf = MENU_FONT_BTN.render(bot["name"], True, (255, 110, 110) if is_hover else (215, 75, 75))
        gs.screen.blit(name_surf, (rect.centerx - name_surf.get_width() // 2 + 10, rect.centery - name_surf.get_height() // 2 - 9))#type: ignore

        desc_surf = MENU_FONT_DESC.render(bot["desc"], True, (150, 150, 160))
        gs.screen.blit(desc_surf, (rect.centerx - desc_surf.get_width() // 2 + 10, rect.centery + 15))#type: ignore

        from src.core.progress import config_key
        defeated = getattr(gs, "bot_victories", {}).get(config_key(bot["id"]), False)
        if defeated:
            beaten_surf = MENU_FONT_DESC.render("DEFEATED ✓", True, (115, 205, 130))
            gs.screen.blit(beaten_surf, (rect.left + 18, rect.bottom - 21))#type: ignore

        if "rating" in bot:
            if bot["id"] == 3:
                display_rating = skill_to_elo(gs.custom_bot_skill)
                _, rating_color = elo_tier_info(display_rating)
            else:
                display_rating = bot["rating"]
                rating_color = (200, 170, 90)
            rating_surf = MENU_FONT_DESC.render(f"RATING: ~{display_rating}" if bot["id"] == 3 else f"RATING: {display_rating}", True, rating_color)
            gs.screen.blit(rating_surf, (rect.right - rating_surf.get_width() - 18, rect.centery - rating_surf.get_height() // 2))#type: ignore

    footer_surf = MENU_FONT_FOOTER.render("chess core © JDH Labs", True, (75, 75, 85))
    gs.screen.blit(footer_surf, (WIN_W // 2 - footer_surf.get_width() // 2, WIN_H - 40))#type: ignore

    return bot_rects
