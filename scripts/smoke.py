#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""smoke.py <crawl>: console-сборка в псевдотерминале, только стандартная библиотека.

1. Русский запуск: создаём персонажа, проверяем панель и сообщение, сохраняемся.
2. Тот же персонаж с language=en: на экране и в истории нет кириллицы.
Второй шаг доказывает, что в сохранение попал английский текст.
"""
import fcntl
import os
import pathlib
import pty
import re
import select
import signal
import struct
import sys
import tempfile
import termios
import time

CYRILLIC = re.compile(r"[а-яё]", re.I)


def session(exe, home, args, keys):
    env = dict(os.environ, TERM="xterm", LC_ALL="C.UTF-8", HOME=home)
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(os.path.dirname(exe))
        os.execve(exe, [exe, "-dir", home, "-name", "Smoke", *args], env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
    chunks = []

    def pump(first, idle):
        """Читать до idle секунд тишины после первого вывода."""
        deadline = time.time() + first
        while time.time() < deadline:
            if select.select([fd], [], [], 0.1)[0]:
                try:
                    data = os.read(fd, 65536)
                except OSError:
                    return False
                if not data:
                    return False
                chunks.append(data)
                deadline = time.time() + idle
        return True

    alive = pump(180, 2)  # первый запуск строит базы данных
    for k in keys:
        if not alive:
            break
        os.write(fd, k.encode())
        alive = pump(5, 0.7)
    if alive:
        os.kill(pid, signal.SIGKILL)
    _, status = os.waitpid(pid, 0)
    text = b"".join(chunks).decode("utf-8", "replace")
    return re.sub(r"\x1b(?:\[[0-9;?]*[ -/]*[@-~]|[()][A-Z0-9]|[=>78])", "", text), alive, status


def main():
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    exe = str(pathlib.Path(sys.argv[1]).resolve())
    failed = 0

    def check(name, ok):
        nonlocal failed
        failed += not ok
        print(("ok    " if ok else "ОШИБКА"), name)

    with tempfile.TemporaryDirectory() as home:
        ru, alive, status = session(exe, home, ["-seed", "1"], ["b", "a", "a", "\x10", "\x1b", "S", "y"])
        check("панель статуса на русском", "Жизнь:" in ru and "Health:" not in ru)
        check("сообщение на русском", "Найдена лестница" in ru)
        check("описание вида на русском", "Гнолл" in ru or "Минотавр" in ru)
        check("игра сохранилась и вышла сама", not alive and os.WIFEXITED(status)
              and os.WEXITSTATUS(status) == 0)
        check("файл сохранения на месте", bool(list(pathlib.Path(home, "saves").glob("Smoke*.cs"))))
        en, alive, _ = session(exe, home, ["-extra-opt-last", "language=en"], ["\x10", "\x1b"])
        check("сохранение загрузилось", alive and "Health:" in en)
        check("история в сохранении английская", "Found a staircase" in en)
        check("language=en: кириллицы нет", not CYRILLIC.search(en))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
