"""Боты в партиях с часами: отдельный Stockfish и свой менеджер времени.

Движок работает в один поток и с ограниченным числом узлов в секунду: считает
короткими порциями, каждый раз всё глубже. Поэтому потраченное время реально
влияет на качество хода.
"""
import contextlib
import random
import threading
import time

import chess
import chess.engine

from src.core import game_state as gs
from src.core.settings import STOCKFISH_PATH, RECKLESS_PATH_CANDIDATES, SELELS_ELO
from src.ai import bots

# (эло, узлов в секунду). Обычный Stockfish считает около миллиона и больше.
NPS_TABLE = [(400, 1500), (800, 3000), (1200, 7000), (1600, 14000),
             (2000, 30000), (2400, 80000), (3000, 220000)]

# (эло, предельная глубина расчёта).
DEPTH_TABLE = [(800, 8), (1200, 10), (1600, 12), (2000, 14), (2400, 16), (3000, 20)]

TRUE_FORM_NPS = 200000

_reckless = None
_engine = None
_engine_lock = threading.Lock()
_current = None


def _get_engine():
    global _engine
    if _engine is None:
        _engine = chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH)
        options = {k: v for k, v in (("Threads", 1), ("Hash", 32)) if k in _engine.options}
        _engine.configure(options)
    return _engine


def _get_true_form_engine():
    """Reckless для True Form, как в обычной партии; иначе свой Stockfish."""
    global _reckless
    if _reckless is None:
        for path in RECKLESS_PATH_CANDIDATES:
            try:
                _reckless = chess.engine.SimpleEngine.popen_uci(path)
                break
            except Exception:
                continue
    return _reckless or _get_engine()


def shutdown():
    global _engine, _reckless
    cancel()
    with _engine_lock:
        for engine in (_engine, _reckless):
            if engine is not None:
                try:
                    engine.quit()
                except Exception:
                    pass
        _engine = _reckless = None


def time_budget(remaining, increment):
    """Предел на ход. Это только потолок: сколько потратить, решает анализ."""
    budget = remaining / 25 + increment * 0.8
    hard = min(budget * 2, remaining * 0.2 + increment * 0.5, remaining - 0.15)
    return max(0.05, hard)


class TimedSearch(threading.Thread):
    def __init__(self, board, remaining, increment, persona, style, bot_id):
        super().__init__(daemon=True)
        self.board = board.copy()
        self.remaining, self.increment = remaining, increment
        self.persona, self.style, self.bot_id = dict(persona or {}), style, bot_id
        self.stop_event = threading.Event()
        self.move = None
        self.spent = 0.0
        self.checked = 0             # сколько расчётов отдельных кандидатов
        self.deadline = 0.0

    def _elo(self):
        if self.bot_id == 4:
            return 1700
        if self.bot_id == 5:
            return self.persona.get("elo", SELELS_ELO)
        if self.persona.get("max_strength") or self.persona.get("is_true_form"):
            return 3000
        if self.persona.get("elo") is not None:
            return self.persona["elo"]
        return bots.skill_to_elo(self.persona.get("skill", 12))

    def run(self):
        started = time.monotonic()
        try:
            with _engine_lock:
                if not self.stop_event.is_set():
                    true_form = self.persona.get("is_true_form")
                    wants_reckless = true_form or (
                        self.bot_id == 3 and gs.custom_bot_engine == "reckless")
                    engine = _get_true_form_engine() if wants_reckless else _get_engine()
                    self.move = self._search(engine, started)
        except Exception as exc:
            print(f"[Timed Bot]> {exc}")
            global _engine, _reckless
            _engine = _reckless = None          # перезапустим движок на следующем ходу
        self.spent = time.monotonic() - started

    def _probe(self, engine, nps, depth, **kwargs):
        """Один настоящий расчёт. Время = просмотренные узлы / скорость бота."""
        left = self.deadline - time.monotonic()
        if left <= 0.02 or self.stop_event.is_set():
            return []
        begun = time.monotonic()
        limit = chess.engine.Limit(depth=depth, time=left, nodes=max(300, int(nps * left)))
        infos = bots._analyse(engine, self.board, limit, **kwargs)
        infos = infos if isinstance(infos, list) else [infos]
        infos = [i for i in infos if i.get("pv") and i.get("score") is not None]
        if infos:
            # Замедление движка: узлы "стоят" столько, сколько считал бы бот.
            cost = max(i.get("nodes", 0) for i in infos) / nps
            wait = min(cost, left) - (time.monotonic() - begun)
            if wait > 0:
                self.stop_event.wait(wait)
        return infos

    def _cp(self, info):
        return info["score"].pov(self.board.turn).score(mate_score=10000)

    def _temptations(self, scores, candidates, elo):
        """Заманчивый, но сомнительный шах или взятие, который тянет проверить."""
        if elo >= 2200:
            return []
        board = self.board
        tempting = [m for m in scores if m not in candidates
                    and (board.is_capture(m) or board.gives_check(m))]
        return sorted(tempting, key=scores.get, reverse=True)[:1]

    def _deliberate(self, engine, nps, elo):
        """Обзор всех ходов, затем кандидаты по одному, всё глубже.

        Вернуть (оценки ходов, кандидаты, достигнутая глубина).
        """
        count = self.board.legal_moves.count()
        infos = self._probe(engine, nps, 4, multipv=min(count, 40))
        if not infos:
            return {}, [], 0
        scores = {i["pv"][0]: self._cp(i) for i in infos}
        margin = 60 + max(0, 2000 - elo) / 10
        top = max(scores.values())
        candidates = [m for m in sorted(scores, key=scores.get, reverse=True)
                      if top - scores[m] <= margin][:5]
        candidates += self._temptations(scores, candidates, elo)
        max_depth = int(round(bots._interp(elo, DEPTH_TABLE)))
        # Много времени на часах - можно копать глубже, в цейтноте не выйдет само.
        if self.deadline - time.monotonic() > 40:
            max_depth += 2
        best, stable, reached = candidates[0], 0, 4

        for depth in range(6, max_depth + 1, 2):
            fresh = {}
            for move in candidates:
                info = self._probe(engine, nps, depth, root_moves=[move])
                if not info:
                    return scores, candidates, reached      # время вышло
                fresh[move] = self._cp(info[0])
                self.checked += 1
            expected = scores[best]
            scores.update(fresh)
            reached = depth
            ranked = sorted(candidates, key=scores.get, reverse=True)
            stable = stable + 1 if ranked[0] == best else 0
            best = ranked[0]

            if scores[best] < expected - 70 and count > len(candidates):
                # Неприятный сюрприз: ищем другие ходы.
                for info in self._probe(engine, nps, depth - 2, multipv=min(count, 5)):
                    move = info["pv"][0]
                    if move not in candidates:
                        scores[move] = self._cp(info)
                        candidates.append(move)
                stable = 0
                continue

            cut_off = max(25, margin * 0.7 ** ((depth - 6) / 2))
            candidates = [m for m in ranked if scores[best] - scores[m] <= cut_off]
            if len(candidates) == 1 and depth >= 8:
                break                                        # решение очевидно
            if stable >= 2 and scores[best] - scores[candidates[1] if len(candidates) > 1 else best] > 20:
                break                                        # лучший ход держится
            if stable >= 4:
                break                                        # ходы равноценны
        return scores, candidates, reached

    def _selels(self, engine, board, nps, depth):
        """Обычный выбор Selels (охота и жертвы) на той глубине, что потребовала позиция."""
        def analyse(engine_, board_, limit, multipv=1, root_moves=None):
            extra = {"root_moves": root_moves} if root_moves else {}
            return self._probe(engine_, nps, max(6, depth), multipv=multipv, **extra)

        self.deadline = max(self.deadline, time.monotonic() + min(2.0, self.remaining * 0.05))
        return bots.bot_selels_move(board=board, engine=engine, analyse=analyse,
                                    lock=contextlib.nullcontext())

    def _search(self, engine, started):
        board, elo = self.board, self._elo()
        legal = list(board.legal_moves)
        if len(legal) <= 1:
            return legal[0] if legal else None
        bots._reset_engine_to_full_strength(engine, engine.options)
        bots._clear_engine_hash(engine, engine.options)

        book_elo = min(2400, elo)
        if self.bot_id != 5 and self.remaining > 10 and bots._weak_book_allowed(board, book_elo):
            book = None
            if self.style:
                book = bots._try_personal_repertoire_move(
                    engine, board.copy(), self.style, elo=book_elo)
            book = book or bots._try_polyglot_book_move(engine, board.copy(), book_elo)
            if book is not None:
                return book                      # дебют "из памяти"

        self.deadline = started + time_budget(self.remaining, self.increment)
        nps = TRUE_FORM_NPS if self.persona.get("is_true_form") else bots._interp(elo, NPS_TABLE)
        scores, candidates, depth = self._deliberate(engine, nps, elo)
        if self.bot_id == 5:
            return self._selels(engine, board, nps, depth)
        if not scores:
            return random.choice(legal)
        best = max(candidates, key=scores.get)
        scored = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        if self.bot_id == 4:          # Джевил выбирает из приличных ходов случайно
            window = [m for m, cp in scored if scores[best] - cp <= 320]
            return random.choice(window[:6] or [best])
        if elo < bots.WEAKEN_ELO_CEILING:
            move = bots._choose_weakened_candidate(
                [(m, bots._humanize_cp(cp)) for m, cp in scored[:16]], elo, board=board,
                style=self.style, state=bots._weak_state_for(board))
            if move in legal:
                return move
        return best


def start(remaining, increment, bot_id):
    """Подготовить персону бота и начать обдумывание (вызывать из главного потока)."""
    global _current
    cancel()
    if bot_id == 3:
        bots.prepare_custom_bot_persona()
    elif bot_id in (1, 2, 5):
        bots.prepare_character_persona(bot_id)
    _current = TimedSearch(gs.board, remaining, increment, gs.current_bot_persona,
                           gs.current_bot_style, bot_id)
    _current.start()
    return _current


def cancel():
    global _current
    if _current is not None:
        _current.stop_event.set()
        _current = None
