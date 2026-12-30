"""Шахматные часы для игры против бота."""
import time

import chess

# key: (название, секунд на партию, добавка за ход)
TIME_CONTROLS = {None: ("Без часов", 0, 0)}
for _group, _minutes, _increment in (
        ("Пуля", 1, 0), ("Пуля", 2, 1),
        ("Блиц", 3, 0), ("Блиц", 3, 2), ("Блиц", 5, 0), ("Блиц", 5, 3),
        ("Рапид", 10, 0), ("Рапид", 10, 5), ("Рапид", 15, 10),
        ("Классика", 30, 0), ("Классика", 30, 20)):
    _key = f"{_minutes}+{_increment}"
    TIME_CONTROLS[_key] = (f"{_group} {_key}", _minutes * 60, _increment)


class ChessClock:
    def __init__(self, key):
        _, base, inc = TIME_CONTROLS[key]
        self.key, self.increment = key, inc
        self.remaining = {chess.WHITE: float(base), chess.BLACK: float(base)}
        self.flagged = None          # цвет, у которого упал флажок
        self.plies = 0
        self.last = None

    def tick(self, board, paused=False, now=None):
        """Вызывать каждый кадр, пока партия идёт. paused: ход уже анимируется."""
        now = time.monotonic() if now is None else now
        elapsed = 0.0 if self.last is None else now - self.last
        self.last = now
        if self.flagged is not None:
            return
        if len(board.move_stack) > self.plies:       # ход сделан: добавка
            self.remaining[not board.turn] += self.increment
            self.plies = len(board.move_stack)
            return
        if paused or board.is_game_over():
            return
        side = board.turn
        self.remaining[side] = max(0.0, self.remaining[side] - elapsed)
        if self.remaining[side] <= 0.0:
            self.flagged = side

    @staticmethod
    def text(seconds):
        if seconds < 20:
            return f"0:{seconds:04.1f}"
        whole = int(seconds)
        return f"{whole // 60}:{whole % 60:02d}"
