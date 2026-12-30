"""Переход Гастера в True Form (общий для партий с часами и без)."""
from src.core import game_state as gs
from src.core.settings import TRUE_FORM_MOVE_TIME
from src.ai.bots import activate_true_form_engine
from src.characters.dialogue import trigger_dialogue


def gaster_track_turn(player_eval):
    """Учесть ход Гастера; True, если именно сейчас включилась True Form."""
    gs.gaster_move_counter += 1
    if player_eval >= 0.75:
        gs.user_advantage_streak += 1
        gs.equal_position_streak = 0
    elif -0.4 <= player_eval <= 0.4:
        gs.equal_position_streak += 1
        gs.user_advantage_streak = 0
    else:
        gs.user_advantage_streak = 0
        gs.equal_position_streak = 0

    if gs.gaster_true_form_active or not (
            gs.user_advantage_streak >= 6 or gs.equal_position_streak >= 16):
        return False
    gs.gaster_true_form_active = True
    activate_true_form_engine()
    gs.current_bot_persona = {
        "name": "GASTER TRUE FORM",
        "skill": 20, "time": TRUE_FORM_MOVE_TIME, "contempt": 0,
        "is_true_form": True, "character_style": "gaster",
    }
    trigger_dialogue("IT  SEEMS \nVERY\nVERY\nINTERESTING...")
    return True
