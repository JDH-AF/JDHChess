"""Окно и обработчики расширенных настроек Custom Bot и Bot vs Bot."""
import pygame
from src.core import game_state as gs
from src.core.settings import *
from src.audio.assets import custom_settings_small_font
from src.ai.bots import (
    difficulty_preset_label, style_preset_label, time_preset_label,
    elo_tier_info, skill_to_elo,
    apply_difficulty_preset, apply_style_preset, apply_time_preset,
    nudge_difficulty, nudge_style, nudge_time,
    load_custom_bot_profile, save_custom_bot_profile,
)

BOT_NAMES = {
    1: "Doctor W.D. Gaster",
    2: "JDH",
    3: "Custom Bot",
    4: "Jevil",
    5: "Selels",
}


def draw_custom_settings(screen, font):
    """Рисует настройки бота и режим, в котором два бота играют друг с другом."""
    gs.custom_ui_rects.clear()
    small_font = custom_settings_small_font
    screen_w, screen_h = screen.get_size()

    menu_w = 700
    menu_h = 760 if gs.bot_vs_bot else (525 if gs.time_control else 625)
    menu_x = (screen_w - menu_w) // 2
    menu_y = (screen_h - menu_h) // 2

    overlay = pygame.Surface((screen_w, screen_h), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 165))
    screen.blit(overlay, (0, 0))

    panel_rect = pygame.Rect(menu_x, menu_y, menu_w, menu_h)
    pygame.draw.rect(screen, (36, 36, 43), panel_rect, border_radius=12)
    pygame.draw.rect(screen, (100, 150, 200), panel_rect, 3, border_radius=12)

    title = font.render("НАСТРОЙКИ CUSTOM BOT", True, (245, 245, 250))
    screen.blit(title, title.get_rect(center=(menu_x + menu_w // 2, menu_y + 23)))
    hint = small_font.render(
        "Пресеты — стрелками или колёсиком мыши; значения можно менять точно через +/-",
        True, (150, 155, 168),
    )
    screen.blit(hint, hint.get_rect(center=(menu_x + menu_w // 2, menu_y + 49)))

    # Режим партии: обычная игра или автоматический матч двух ботов.
    mode_label = font.render("РЕЖИМ ПАРТИИ", True, (170, 180, 198))
    screen.blit(mode_label, (menu_x + 25, menu_y + 78))
    mode_rect = pygame.Rect(menu_x + 410, menu_y + 72, 260, 36)
    mode_color = (75, 110, 85) if gs.bot_vs_bot else (58, 65, 88)
    pygame.draw.rect(screen, mode_color, mode_rect, border_radius=7)
    pygame.draw.rect(screen, (135, 180, 145) if gs.bot_vs_bot else (105, 125, 175), mode_rect, 2, border_radius=7)
    mode_text = "БОТ  ↔  БОТ" if gs.bot_vs_bot else "ИГРОК  ↔  БОТ"
    mode_surf = font.render(mode_text, True, (245, 245, 250))
    screen.blit(mode_surf, mode_surf.get_rect(center=mode_rect.center))
    gs.custom_ui_rects["mode"] = mode_rect

    if gs.bot_vs_bot:
        def draw_bot_choice(side, y_pos):
            label = "БЕЛЫЕ" if side == "white" else "ЧЁРНЫЕ"
            bot_id = gs.bot_vs_bot_bots.get(side, 3 if side == "white" else 1)
            color = (225, 225, 235) if side == "white" else (175, 185, 205)
            label_surf = font.render(label, True, color)
            screen.blit(label_surf, (menu_x + 25, y_pos + 4))

            prev_rect = pygame.Rect(menu_x + 382, y_pos, 34, 32)
            next_rect = pygame.Rect(menu_x + 636, y_pos, 34, 32)
            for rect in (prev_rect, next_rect):
                pygame.draw.rect(screen, (59, 61, 75), rect, border_radius=6)
                pygame.draw.rect(screen, (92, 98, 120), rect, 1, border_radius=6)
            prev = small_font.render("◀", True, (235, 235, 245))
            nxt = small_font.render("▶", True, (235, 235, 245))
            screen.blit(prev, prev.get_rect(center=prev_rect.center))
            screen.blit(nxt, nxt.get_rect(center=next_rect.center))

            name = font.render(BOT_NAMES.get(bot_id, "Custom Bot"), True, (240, 200, 125))
            name_area = pygame.Rect(menu_x + 420, y_pos, 212, 32)
            screen.blit(name, name.get_rect(center=name_area.center))
            gs.custom_ui_rects[f"{side}_bot_prev"] = prev_rect
            gs.custom_ui_rects[f"{side}_bot_next"] = next_rect

        draw_bot_choice("white", menu_y + 116)
        draw_bot_choice("black", menu_y + 154)

        edit_label = small_font.render(
            "Настраивать Custom Bot для стороны:", True, (160, 170, 188)
        )
        screen.blit(edit_label, (menu_x + 25, menu_y + 199))
        for side, x in (("white", menu_x + 390), ("black", menu_x + 525)):
            rect = pygame.Rect(x, menu_y + 192, 120, 30)
            active = gs.custom_settings_side == side
            pygame.draw.rect(screen, (74, 104, 82) if active else (52, 54, 65), rect, border_radius=6)
            pygame.draw.rect(screen, (130, 190, 145) if active else (83, 86, 100), rect, 2 if active else 1, border_radius=6)
            caption = "БЕЛЫЕ" if side == "white" else "ЧЁРНЫЕ"
            caption_surf = small_font.render(caption, True, (245, 245, 245) if active else (165, 170, 182))
            screen.blit(caption_surf, caption_surf.get_rect(center=rect.center))
            gs.custom_ui_rects[f"profile_{side}"] = rect
        profile_hint = small_font.render(
            "Профили независимы; они используются, когда на стороне выбран Custom Bot.",
            True, (132, 140, 154),
        )
        screen.blit(profile_hint, (menu_x + 25, menu_y + 224))
        content_top = menu_y + 252
    else:
        content_top = menu_y + 119

    # Движок.
    engine_y = content_top
    engine_text = font.render(f"ДВИЖОК: {gs.custom_bot_engine.upper()}", True, (210, 215, 225))
    screen.blit(engine_text, (menu_x + 28, engine_y + 4))
    engine_rect = pygame.Rect(menu_x + 535, engine_y, 135, 32)
    pygame.draw.rect(screen, (68, 71, 105), engine_rect, border_radius=6)
    pygame.draw.rect(screen, (105, 115, 165), engine_rect, 1, border_radius=6)
    engine_btn = font.render("Сменить", True, (245, 245, 250))
    screen.blit(engine_btn, engine_btn.get_rect(center=engine_rect.center))
    gs.custom_ui_rects["engine"] = engine_rect

    def draw_preset_row(section_label, preset_name, desc_text, y_pos,
                        key_prev, key_next, zone_key, accent_color=(200, 200, 200)):
        label_surf = small_font.render(section_label, True, (155, 165, 185))
        screen.blit(label_surf, (menu_x + 28, y_pos))

        btn_prev = pygame.Rect(menu_x + 28, y_pos + 20, 32, 30)
        btn_next = pygame.Rect(menu_x + menu_w - 60, y_pos + 20, 32, 30)
        for rect in (btn_prev, btn_next):
            pygame.draw.rect(screen, (58, 60, 73), rect, border_radius=6)
            pygame.draw.rect(screen, (84, 88, 105), rect, 1, border_radius=6)
        prev_txt = small_font.render("◀", True, (225, 225, 235))
        next_txt = small_font.render("▶", True, (225, 225, 235))
        screen.blit(prev_txt, prev_txt.get_rect(center=btn_prev.center))
        screen.blit(next_txt, next_txt.get_rect(center=btn_next.center))

        name_surf = font.render(preset_name, True, accent_color)
        screen.blit(name_surf, name_surf.get_rect(center=(menu_x + menu_w // 2, y_pos + 32)))
        desc_surf = small_font.render(desc_text, True, (145, 150, 164))
        screen.blit(desc_surf, desc_surf.get_rect(center=(menu_x + menu_w // 2, y_pos + 57)))

        gs.custom_ui_rects[key_prev] = btn_prev
        gs.custom_ui_rects[key_next] = btn_next
        gs.custom_ui_rects[zone_key] = pygame.Rect(menu_x + 15, y_pos - 3, menu_w - 30, 64)

    def draw_fine_row(label, value, y_pos, key_minus, key_plus, value_color=(210, 210, 220)):
        label_surf = small_font.render(f"{label}: {value}", True, value_color)
        screen.blit(label_surf, (menu_x + 30, y_pos + 6))
        btn_minus = pygame.Rect(menu_x + 555, y_pos, 34, 27)
        btn_plus = pygame.Rect(menu_x + 600, y_pos, 34, 27)
        pygame.draw.rect(screen, (145, 67, 72), btn_minus, border_radius=5)
        pygame.draw.rect(screen, (65, 140, 86), btn_plus, border_radius=5)
        minus_txt = small_font.render("−", True, (255, 255, 255))
        plus_txt = small_font.render("+", True, (255, 255, 255))
        screen.blit(minus_txt, minus_txt.get_rect(center=btn_minus.center))
        screen.blit(plus_txt, plus_txt.get_rect(center=btn_plus.center))
        gs.custom_ui_rects[key_minus] = btn_minus
        gs.custom_ui_rects[key_plus] = btn_plus

    difficulty_y = content_top + 35
    current_elo = skill_to_elo(gs.custom_bot_skill)
    tier_label, tier_color = elo_tier_info(current_elo)
    diff_name = difficulty_preset_label(gs.custom_bot_skill)
    diff_desc = (
        CUSTOM_DIFFICULTY_PRESETS[gs.custom_bot_diff_preset_index]["desc"]
        if diff_name != "Custom" else "Своё значение силы движка"
    )
    draw_preset_row(
        "СЛОЖНОСТЬ", diff_name, diff_desc,
        difficulty_y, "diff_prev", "diff_next", "diff_zone", accent_color=tier_color,
    )
    draw_fine_row("Примерный Elo / Skill", f"~{current_elo} / {gs.custom_bot_skill}",
                  difficulty_y + 67, "skill_minus", "skill_plus", value_color=tier_color)

    style_y = content_top + 135
    style_name = style_preset_label(gs.custom_bot_contempt)
    style_desc = (
        CUSTOM_STYLE_PRESETS[gs.custom_bot_style_preset_index]["desc"]
        if style_name != "Custom" else "Своё значение склонности к атаке"
    )
    draw_preset_row(
        "СТИЛЬ ИГРЫ", style_name, style_desc,
        style_y, "style_prev", "style_next", "style_zone", accent_color=(220, 190, 120),
    )
    draw_fine_row("Contempt", gs.custom_bot_contempt, style_y + 67, "cont_minus", "cont_plus")

    # В партии с часами скорость хода определяют часы, настройка не нужна.
    if gs.bot_vs_bot or not gs.time_control:
        time_y = content_top + 235
        time_name = time_preset_label(gs.custom_bot_time)
        time_desc = (
            CUSTOM_TIME_PRESETS[gs.custom_bot_time_preset_index]["desc"]
            if time_name != "Custom" else "Своё время обдумывания на ход"
        )
        draw_preset_row(
            "ВРЕМЯ НА ХОД", time_name, time_desc,
            time_y, "time_prev", "time_next", "time_zone", accent_color=(145, 190, 230),
        )
        draw_fine_row("Время (сек.)", round(gs.custom_bot_time, 1), time_y + 67,
                      "time_minus", "time_plus")

    close_y = menu_y + (692 if gs.bot_vs_bot else menu_h - 80)
    close_rect = pygame.Rect(menu_x + menu_w // 2 - 105, close_y, 210, 42)
    pygame.draw.rect(screen, (73, 119, 84), close_rect, border_radius=8)
    pygame.draw.rect(screen, (120, 175, 130), close_rect, 2, border_radius=8)
    close_text = font.render("ЗАПУСТИТЬ МАТЧ" if gs.bot_vs_bot else "ИГРАТЬ", True, (255, 255, 255))
    screen.blit(close_text, close_text.get_rect(center=close_rect.center))
    gs.custom_ui_rects["close"] = close_rect


def handle_custom_settings_click(pos):
    """Обрабатывает клики по настройкам; фоновые экраны клики не получают."""
    if not gs.show_custom_settings:
        return False

    if gs.custom_ui_rects.get("mode") and gs.custom_ui_rects["mode"].collidepoint(pos):
        save_custom_bot_profile()
        gs.bot_vs_bot = not gs.bot_vs_bot
        if gs.bot_vs_bot:
            # Первая сторона — настраиваемый бот, вторая — Gaster.
            gs.bot_vs_bot_bots.setdefault("white", 3)
            gs.bot_vs_bot_bots.setdefault("black", 1)
            load_custom_bot_profile(gs.custom_settings_side)
        else:
            load_custom_bot_profile("white")

    elif gs.bot_vs_bot and gs.custom_ui_rects.get("white_bot_prev", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
        order = [1, 2, 3, 5]
        current = gs.bot_vs_bot_bots.get("white", 3)
        gs.bot_vs_bot_bots["white"] = order[(order.index(current) - 1) % len(order)]
    elif gs.bot_vs_bot and gs.custom_ui_rects.get("white_bot_next", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
        order = [1, 2, 3, 5]
        current = gs.bot_vs_bot_bots.get("white", 3)
        gs.bot_vs_bot_bots["white"] = order[(order.index(current) + 1) % len(order)]
    elif gs.bot_vs_bot and gs.custom_ui_rects.get("black_bot_prev", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
        order = [1, 2, 3, 5]
        current = gs.bot_vs_bot_bots.get("black", 1)
        gs.bot_vs_bot_bots["black"] = order[(order.index(current) - 1) % len(order)]
    elif gs.bot_vs_bot and gs.custom_ui_rects.get("black_bot_next", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
        order = [1, 2, 3, 5]
        current = gs.bot_vs_bot_bots.get("black", 1)
        gs.bot_vs_bot_bots["black"] = order[(order.index(current) + 1) % len(order)]

    elif gs.bot_vs_bot and gs.custom_ui_rects.get("profile_white", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
        save_custom_bot_profile()
        load_custom_bot_profile("white")
    elif gs.bot_vs_bot and gs.custom_ui_rects.get("profile_black", pygame.Rect(0, 0, 0, 0)).collidepoint(pos):
        save_custom_bot_profile()
        load_custom_bot_profile("black")

    elif gs.custom_ui_rects.get("engine") and gs.custom_ui_rects["engine"].collidepoint(pos):
        gs.custom_bot_engine = "reckless" if gs.custom_bot_engine == "stockfish" else "stockfish"
        save_custom_bot_profile()

    elif gs.custom_ui_rects.get("diff_next") and gs.custom_ui_rects["diff_next"].collidepoint(pos):
        apply_difficulty_preset(gs.custom_bot_diff_preset_index + 1)
    elif gs.custom_ui_rects.get("diff_prev") and gs.custom_ui_rects["diff_prev"].collidepoint(pos):
        apply_difficulty_preset(gs.custom_bot_diff_preset_index - 1)
    elif gs.custom_ui_rects.get("skill_plus") and gs.custom_ui_rects["skill_plus"].collidepoint(pos):
        nudge_difficulty(1)
    elif gs.custom_ui_rects.get("skill_minus") and gs.custom_ui_rects["skill_minus"].collidepoint(pos):
        nudge_difficulty(-1)

    elif gs.custom_ui_rects.get("style_next") and gs.custom_ui_rects["style_next"].collidepoint(pos):
        apply_style_preset(gs.custom_bot_style_preset_index + 1)
    elif gs.custom_ui_rects.get("style_prev") and gs.custom_ui_rects["style_prev"].collidepoint(pos):
        apply_style_preset(gs.custom_bot_style_preset_index - 1)
    elif gs.custom_ui_rects.get("cont_plus") and gs.custom_ui_rects["cont_plus"].collidepoint(pos):
        nudge_style(10)
    elif gs.custom_ui_rects.get("cont_minus") and gs.custom_ui_rects["cont_minus"].collidepoint(pos):
        nudge_style(-10)

    elif gs.custom_ui_rects.get("time_next") and gs.custom_ui_rects["time_next"].collidepoint(pos):
        apply_time_preset(gs.custom_bot_time_preset_index + 1)
    elif gs.custom_ui_rects.get("time_prev") and gs.custom_ui_rects["time_prev"].collidepoint(pos):
        apply_time_preset(gs.custom_bot_time_preset_index - 1)
    elif gs.custom_ui_rects.get("time_plus") and gs.custom_ui_rects["time_plus"].collidepoint(pos):
        nudge_time(0.1)
    elif gs.custom_ui_rects.get("time_minus") and gs.custom_ui_rects["time_minus"].collidepoint(pos):
        nudge_time(-0.1)

    elif gs.custom_ui_rects.get("close") and gs.custom_ui_rects["close"].collidepoint(pos):
        save_custom_bot_profile()
        if not gs.bot_vs_bot:
            load_custom_bot_profile("white")
        gs.show_custom_settings = False

    return True


def handle_custom_settings_scroll(direction, pos):
    """Колёсико меняет пресет только под соответствующим блоком настроек."""
    if not gs.show_custom_settings:
        return False
    step = 1 if direction > 0 else -1
    if gs.custom_ui_rects.get("diff_zone") and gs.custom_ui_rects["diff_zone"].collidepoint(pos):
        apply_difficulty_preset(gs.custom_bot_diff_preset_index + step)
        return True
    if gs.custom_ui_rects.get("style_zone") and gs.custom_ui_rects["style_zone"].collidepoint(pos):
        apply_style_preset(gs.custom_bot_style_preset_index + step)
        return True
    if gs.custom_ui_rects.get("time_zone") and gs.custom_ui_rects["time_zone"].collidepoint(pos):
        apply_time_preset(gs.custom_bot_time_preset_index + step)
        return True
    return False
