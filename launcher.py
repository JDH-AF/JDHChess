from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
VENV_PYTHON = VENV / "Scripts" / "python.exe"
REQUIREMENTS = ROOT / "requirements.txt"
READY_MARKER = VENV / ".jdh_requirements_sha256"


def say(message: str) -> None:
    print(message, flush=True)


def run_command(command: list[str], *, cwd: Path = ROOT) -> int:
    try:
        return subprocess.run(command, cwd=str(cwd), check=False).returncode
    except OSError as exc:
        say(f"Не удалось запустить команду: {exc}")
        return 1


def venv_has_dependencies() -> bool:
    if not VENV_PYTHON.is_file():
        return False
    try:
        result = subprocess.run(
            [str(VENV_PYTHON), "-c", "import chess, pygame"],
            cwd=str(ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return result.returncode == 0
    except OSError:
        # A copied/moved Windows virtual environment may contain stale paths.
        return False


def create_venv() -> bool:
    say("Создаю локальное окружение Python для игры...")
    result = run_command([sys.executable, "-m", "venv", str(VENV)])
    if result != 0 or not VENV_PYTHON.is_file():
        say("Не получилось создать виртуальное окружение.")
        say("Переустанови Python 3.10 или новее с python.org и попробуй снова.")
        return False
    return True


def install_dependencies(requirements_hash: str) -> bool:
    say("Устанавливаю необходимые библиотеки. Это нужно только при первом запуске или после их обновления.")
    result = run_command([
        str(VENV_PYTHON), "-m", "pip", "install",
        "--disable-pip-version-check", "-r", str(REQUIREMENTS)
    ])
    if result != 0:
        say("")
        say("Не удалось установить библиотеки. Проверь подключение к интернету и запусти START_GAME.bat ещё раз.")
        return False

    if not venv_has_dependencies():
        say("Библиотеки установлены не полностью: не удалось импортировать pygame или python-chess.")
        return False

    try:
        READY_MARKER.write_text(requirements_hash, encoding="ascii")
    except OSError as exc:
        say(f"Предупреждение: не удалось сохранить отметку об установке: {exc}")
    return True



def minimize_console_when_game_ready(game_process: subprocess.Popen) -> None:
    """Minimize the launcher console after the JDH-Chess window appears.

    The console remains visible during first-time dependency installation and
    while the game is loading. If startup fails before a window is created, it
    is deliberately left visible so the error can be read.
    """
    if os.name != "nt":
        return

    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32.GetConsoleWindow.restype = wintypes.HWND
        console_hwnd = kernel32.GetConsoleWindow()
        if not console_hwnd:
            return

        enum_proc_type = ctypes.WINFUNCTYPE(
            wintypes.BOOL, wintypes.HWND, wintypes.LPARAM
        )
        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND, ctypes.POINTER(wintypes.DWORD)
        ]
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.EnumWindows.argtypes = [enum_proc_type, wintypes.LPARAM]

        def game_window_is_visible() -> bool:
            found = False

            def visit(hwnd, _lparam):
                nonlocal found
                process_id = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
                if process_id.value != game_process.pid or not user32.IsWindowVisible(hwnd):
                    return True

                title = ctypes.create_unicode_buffer(512)
                user32.GetWindowTextW(hwnd, title, len(title))
                if "JDH-Chess" in title.value:
                    found = True
                    return False
                return True

            callback = enum_proc_type(visit)
            user32.EnumWindows(callback, 0)
            return found

        # Allow a slow first launch (asset loading and chess-engine startup).
        deadline = time.monotonic() + 180.0
        while game_process.poll() is None and time.monotonic() < deadline:
            if game_window_is_visible():
                SW_MINIMIZE = 6
                user32.ShowWindow(console_hwnd, SW_MINIMIZE)
                return
            time.sleep(0.25)
    except Exception:
        # A Windows API issue must never prevent the game itself from starting.
        return

def main() -> int:
    if sys.version_info < (3, 10):
        say("Для JDH-Chess нужен Python 3.10 или новее.")
        say(f"Сейчас выбран Python {sys.version.split()[0]}.")
        say("Установи актуальный Python с https://www.python.org/downloads/ и запусти START_GAME.bat снова.")
        return 1

    if not REQUIREMENTS.is_file() or not (ROOT / "main.py").is_file():
        say("Не найдены main.py или requirements.txt.")
        say("Проверь, что START_GAME.bat находится в корневой папке JDH_CHESS рядом с main.py.")
        return 1

    requirements_hash = hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()

    # Rebuild a stale virtual environment if the project folder was moved.
    if VENV.exists() and not venv_has_dependencies():
        say("Обнаружено нерабочее окружение Python. Пересоздаю его для текущего расположения папки...")
        try:
            shutil.rmtree(VENV)
        except OSError as exc:
            say(f"Не удалось пересоздать .venv: {exc}")
            return 1

    if not VENV_PYTHON.is_file() and not create_venv():
        return 1

    try:
        saved_hash = READY_MARKER.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        saved_hash = ""

    if saved_hash != requirements_hash or not venv_has_dependencies():
        if not install_dependencies(requirements_hash):
            return 1

    say("Запускаю JDH-Chess...")
    try:
        game_process = subprocess.Popen(
            [str(VENV_PYTHON), "-u", str(ROOT / "main.py")],
            cwd=str(ROOT),
        )
    except OSError as exc:
        say(f"Не удалось запустить игру: {exc}")
        return 1

    minimize_console_when_game_ready(game_process)
    return game_process.wait()


if __name__ == "__main__":
    # Keep console output readable on Windows terminals with a non-UTF-8 locale.
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass
    raise SystemExit(main())
