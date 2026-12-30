
import os
import sys
import random
import importlib
import contextlib
import builtins
import threading
from pathlib import Path

# --- НАСТРОЙКА ПУТЕЙ К ВАШИМ ПАПКАМ НА РАБОЧЕМ СТОЛЕ ---
DESKTOP_PATH = Path.home() / "Desktop"
J_AI_DIR = DESKTOP_PATH / "Solus"
G_JDH_DIR = DESKTOP_PATH / "ChiperH"

sys.path.append(str(J_AI_DIR))
sys.path.append(str(G_JDH_DIR))

# Патч builtins.input — общий на процесс, а не на поток, поэтому все вызовы
# generate_anomalous_speech (в т.ч. из разных потоков) сериализуются через
# этот лок, чтобы не подменить input() друг у друга "под ногами".
_input_patch_lock = threading.Lock()
_working_directory_lock = threading.RLock()


@contextlib.contextmanager
def working_directory(path):
    # The optional legacy integration relies on relative paths. Serialize its
    # CWD switches so two anomaly calls cannot restore each other's directory.
    # The rest of JDH Chess uses project-rooted paths and does not chdir.
    with _working_directory_lock:
        prev_cwd = Path.cwd()
        os.chdir(path)
        try:
            yield
        finally:
            os.chdir(prev_cwd)


class GasterAnomalies:
    def __init__(self):
        self.ai_db = None
        self.crypto_ready = False
        self._init_ai()
        self._init_crypto()

    def _init_ai(self):
        try:
            with working_directory(J_AI_DIR):
                jai_module = importlib.import_module("J-AI")
                self.ai_db = jai_module.ChatDatabase()
                self.ai_db.load_or_create()
            print("[Gaster Core]> Модуль нейросети Solus (J-AI) успешно подключен.")
        except Exception as e:
            print(f"[Gaster Core]> Ошибка подключения нейросети: {e}")

    def _init_crypto(self):
        try:
            with working_directory(G_JDH_DIR):
                if not Path("KEYS/KEYS.txt").exists():
                    print("[Gaster Core]> Отсутствует KEYS.txt. Шифрование недоступно.")
                    return
            self.crypto_ready = True
            print("[Gaster Core]> Криптографический модуль ChiperH готов к работе.")
        except Exception as e:
            print(f"[Gaster Core]> Ошибка инициализации криптографии: {e}")

    def generate_anomalous_speech(self, prompt="что ты думаешь об этом ходе?"):
        if not self.ai_db or not self.crypto_ready:
            return None

        try:
            with working_directory(J_AI_DIR):
                raw_ai_text = self.ai_db.generate(prompt, temperature=0.8)

            with working_directory(G_JDH_DIR):
                with open("INPUT.txt", "w", encoding="utf-8") as f:
                    f.write(raw_ai_text)

                with open("KEYS/KEYS.txt", "r", encoding="utf-8") as f:
                    lines = f.read().splitlines()
                key, key0, key3 = "", "", ""
                for line in lines:
                    if line.startswith("key:"): key = line.replace("key:", "").strip()
                    elif line.startswith("key0:"): key0 = line.replace("key0:", "").strip()
                    elif line.startswith("key3:"): key3 = line.replace("key3:", "").strip()

                from UTILS.MIX import mix_to_50_lists  # type: ignore
                from UTILS.SHUFFLE import shuffle  # type: ignore
                from UTILS.POSITION import position  # type: ignore
                from UTILS.FUN import very_very_fun  # type: ignore

                mix_to_50_lists(
                    input_file='UTILS/MONO_ALFA.py',
                    output_file='UTILS/MONO_MIXED.py',
                    meta_file='UTILS/MONO_META.json',
                    code_file='UTILS/MONO_CODE.py',
                    mad_file='UTILS/MONO_MAD.py',
                    key=key3,
                )
                importlib.invalidate_caches()
                import UTILS.MONO_MIXED as mono_mixed  # type: ignore
                importlib.reload(mono_mixed)

                main_lists = [getattr(mono_mixed, f"L_{i:02d}") for i in range(1, 76)]
                main_lists = shuffle(main_lists, key)
                main_lists = position(main_lists, key0)

                crypto_lists = main_lists[:33]
                num_lists = main_lists[33:43]
                noise_lists = main_lists[43:]

                with _input_patch_lock:
                    orig_input = builtins.input
                    builtins.input = lambda *args, **kwargs: str(random.randint(1, 32))
                    try:
                        encrypted_code = very_very_fun(raw_ai_text, crypto_lists, num_lists, noise_lists)
                    finally:
                        builtins.input = orig_input

                with open("OUTPUT.txt", "w", encoding="utf-8") as f:
                    f.write(encrypted_code)

                clean_encrypted = " ".join(encrypted_code.split())
                return clean_encrypted[:180]

        except Exception as e:
            print(f"[Gaster Core]> Сбой аномалии: {e}")
            return None
