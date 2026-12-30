"""Persistent player rating and per-configuration bot victory tracking."""
import json
import os
import math
from src.core import game_state as gs
from src.core.settings import JEVIL_ELO, SELELS_ELO, PROJECT_ROOT
from src.ai.bots import skill_to_elo

PROGRESS_FILE = str(PROJECT_ROOT / "player_progress.json")
INITIAL_RATING_PRIOR_GAMES = 2.0
INITIAL_RATING_MIN = 100.0
INITIAL_RATING_MAX = 3000.0


def _expected_score(player_elo, opponent_elo):
    """Стандартное ожидание Elo для одной партии."""
    exponent = max(-10.0, min(10.0, (float(opponent_elo) - float(player_elo)) / 400.0))
    return 1.0 / (1.0 + 10.0 ** exponent)


def estimate_initial_rating(opponent_elos, results):
    """Оценить стартовый Elo по результатам первых партий, а не по силе ботов.

    Решаем уравнение максимального правдоподобия Elo: суммарное ожидаемое
    количество очков против тех же соперников должно совпадать с фактическим.
    Два условных нейтральных очка против среднего соперника служат слабым
    априорным сглаживанием и не дают пяти победам/поражениям создавать бесконечный рейтинг.
    """
    pairs = []
    for opponent, result in zip(opponent_elos, results):
        try:
            opponent = float(opponent)
            result = float(result)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(opponent) or not math.isfinite(result):
            continue
        pairs.append((max(INITIAL_RATING_MIN, min(INITIAL_RATING_MAX, opponent)),
                      max(0.0, min(1.0, result))))

    if not pairs:
        return None

    prior_opponent = sum(opp for opp, _ in pairs) / len(pairs)
    target_points = sum(score for _, score in pairs) + INITIAL_RATING_PRIOR_GAMES * 0.5

    def expected_points(rating):
        observed = sum(_expected_score(rating, opponent) for opponent, _ in pairs)
        prior = INITIAL_RATING_PRIOR_GAMES * _expected_score(rating, prior_opponent)
        return observed + prior

    low, high = INITIAL_RATING_MIN, INITIAL_RATING_MAX
    # Expected points increase monotonically with candidate player rating.
    for _ in range(80):
        middle = (low + high) / 2.0
        if expected_points(middle) < target_points:
            low = middle
        else:
            high = middle
    return int(round((low + high) / 2.0))


def config_key(bot_id):
    if bot_id == 3:
        return f"custom:skill={gs.custom_bot_skill}:style={gs.custom_bot_contempt}:time={gs.custom_bot_time:.1f}"
    return f"bot:{bot_id}"

def bot_elo():
    if gs.selected_bot == 1: return 666
    if gs.selected_bot == 2: return 2400
    if gs.selected_bot == 4: return JEVIL_ELO
    if gs.selected_bot == 5: return SELELS_ELO
    return skill_to_elo(gs.custom_bot_skill)

def load_progress():
    try:
        with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        gs.player_elo = data.get("player_elo")
        gs.honest_opponent_elos = data.get("honest_opponent_elos", [])
        gs.honest_opponent_results = data.get("honest_opponent_results", [])
        # Older saves stored the five opponent ratings but not their results.
        # Such incomplete samples cannot be used to infer a fair starting Elo.
        if gs.player_elo is None and len(gs.honest_opponent_elos) != len(gs.honest_opponent_results):
            gs.honest_opponent_elos = []
            gs.honest_opponent_results = []
        gs.elo_games_played = int(data.get("elo_games_played", 0))
        gs.bot_victories = data.get("bot_victories", {})
    except (OSError, ValueError, TypeError):
        pass

def save_progress():
    data = {
        "player_elo": gs.player_elo,
        "honest_opponent_elos": gs.honest_opponent_elos,
        "honest_opponent_results": gs.honest_opponent_results,
        "elo_games_played": gs.elo_games_played,
        "bot_victories": gs.bot_victories,
    }
    temp = PROGRESS_FILE + ".tmp"
    try:
        with open(temp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(temp, PROGRESS_FILE)
    except OSError:
        try: os.remove(temp)
        except OSError: pass

def record_finished_game():
    """Record a completed game once; SF Auto games never affect progress."""
    if gs.bot_vs_bot or gs.game_sf_auto_used or gs.stockfish_autoplay or gs.recorded_game_token == gs.game_session_id: return
    outcome = gs.board.outcome(claim_draw=True)
    if gs.match_clock is not None and gs.match_clock.flagged is not None:
        side = not gs.match_clock.flagged
        score = 0.5 if gs.board.has_insufficient_material(side) else float(side == gs.player_color)
    elif gs.player_resigned: score = 0.0
    elif outcome is None: return
    elif outcome.winner is None: score = 0.5
    else: score = 1.0 if outcome.winner == gs.player_color else 0.0
    gs.recorded_game_token = gs.game_session_id
    opponent = bot_elo()
    # Jevil requires both a chess checkmate and completion of his battle; the
    # chess result alone must never mark this multi-stage boss as defeated.
    if score == 1.0 and gs.selected_bot != 4:
        gs.bot_victories[config_key(gs.selected_bot)] = True
    if gs.player_elo is None:
        gs.honest_opponent_elos.append(opponent)
        gs.honest_opponent_results.append(score)
        if len(gs.honest_opponent_elos) >= 5:
            gs.player_elo = estimate_initial_rating(
                gs.honest_opponent_elos[:5], gs.honest_opponent_results[:5]
            )
            gs.honest_opponent_elos = gs.honest_opponent_elos[:5]
            gs.honest_opponent_results = gs.honest_opponent_results[:5]
    else:
        expected = 1.0 / (1.0 + 10.0 ** ((opponent - gs.player_elo) / 400.0))
        gs.player_elo = round(gs.player_elo + 32 * (score - expected))
    gs.elo_games_played += 1
    save_progress()
