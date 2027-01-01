#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""golden.py <crawl> [--update] [--scenario NAME]

Эталонные партии console-сборки в псевдотерминале 80x24 (только stdlib).
Фиксирует нормализованный экран на контрольных точках для разных рас/классов
и для language=en (проверка, что английская игра не меняется).
Обновление эталонов только явным флагом --update.
"""
import argparse
import difflib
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

ROWS, COLS = 24, 80
CYRILLIC = re.compile(r"[а-яё]", re.I)
CSI_RE = re.compile(r"\x1b(?:\[([0-9;?]*)([ -/]*[@-~])|[()][A-Z0-9]|([=>78DMc]))")

SCENARIOS = [
    {
        "name": "mi_fi_ru",
        "args": ["-seed", "1", "-name", "GoldMi", "-species", "Mi", "-background", "Fi",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            ("c", "start"),
            (["o", "o", "\t", "\t", "\t", "\t", "\t", "\t", "\t", "\t", "g"], "after_combat"),
            ("\x10", "messages"),
            (["\x1b", "i"], "inventory"),
            (["\x1b", "m"], "skills"),
            (["\x1b", "S", "y"], None),
        ],
        "expect_no_cyrillic": False,
    },
    {
        "name": "gn_gl_ru",
        "args": ["-seed", "2", "-name", "GoldGn", "-species", "Gn", "-background", "Gl",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            ("a", "start"),
            (["o", "o", "\t", "\t", "\t", "\t", "\t", "\t", "g"], "after_combat"),
            ("\x10", "messages"),
            (["\x1b", "i"], "inventory"),
            (["\x1b", "m"], "skills"),
            (["\x1b", "S", "y"], None),
        ],
        "expect_no_cyrillic": False,
    },
    {
        "name": "mi_fi_en",
        "args": ["-seed", "1", "-name", "GoldMi", "-species", "Mi", "-background", "Fi",
                 "-extra-opt-last", "language=en"],
        "steps": [
            ("c", "start"),
            (["o", "o", "\t", "\t", "\t", "\t", "\t", "\t", "\t", "\t", "g"], "after_combat"),
            ("\x10", "messages"),
            (["\x1b", "i"], "inventory"),
            (["\x1b", "m"], "skills"),
            (["\x1b", "S", "y"], None),
        ],
        "expect_no_cyrillic": True,
    },
    {
        "name": "hu_cj_ru",
        "args": ["-seed", "3", "-name", "GoldMg", "-species", "Hu", "-background", "Cj",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            ("", "start"),
            ("I", "spells_menu"),
            ("a", "spell_desc"),
            (["\x1b", "\x1b", "M"], "memorise_menu"),
            (["\x1b", "o", "z", "a", "."], "after_cast"),
            (["\x1b", "m"], "skills"),
            (["\x1b", "S", "y"], None),
        ],
        "expect_no_cyrillic": False,
    },
    {
        "name": "mi_be_ru",
        "args": ["-seed", "4", "-name", "GoldBe", "-species", "Mi", "-background", "Be",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            ("c", "start"),
            ("^", "religion_screen"),
            ("!", "religion_powers"),
            ("!", "religion_wrath"),
            (["\x1b", "a"], "abilities_menu"),
            (["\x1b", "S", "y"], None),
        ],
        "expect_no_cyrillic": False,
    },
]


# Создание персонажа с запомненной предыдущей комбинацией.
NEWGAME_PREFS = ("name =\n"
                 "species = Deep Elf\n"
                 "background = Hedge Wizard\n"
                 "weapon = long sword\n"
                 "fully_random = no\n")
for _lang in ("ru", "en"):
    _steps = [
        ("", "startup"),
        ("\r", "species"),
        ("?", "species_help"),
        (["\x1b", "f"], "class"),
        ("?", "class_help"),
        (["\x1b", "%", " ", " ", " "], "aptitudes"),
        (["\x1b", "a"], "weapon"),
        (["\x7f", "\x7f", " ", "A"], "female_class"),
        ("\x11", None),
    ]
    SCENARIOS.append({
        "name": f"newgame_{_lang}",
        "args": ["-seed", "1", "-extra-opt-last", f"language={_lang}"],
        "prefs": NEWGAME_PREFS,
        "steps": _steps,
        "expect_no_cyrillic": _lang == "en",
    })
SCENARIOS.extend([
    {
        "name": "item_describe_ru",
        "args": ["-seed", "1", "-name", "GoldItem", "-species", "Mi", "-background", "Fi",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            ("c", None),
            (["i", "a"], "weapon_describe"),
            (["", "b"], "armour_describe"),
            (["", "", "S", "y"], None),
        ],
        "expect_no_cyrillic": False,
    },
    {
        "name": "examine_tile_ru",
        "args": ["-seed", "1", "-name", "GoldExam", "-species", "Mi", "-background", "Fi",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            ("c", None),
            (["x", "k", "k", "v"], "wall_describe"),
            (["", "", "S", "y"], None),
        ],
        "expect_no_cyrillic": False,
    },
    {
        "name": "aiming_spell_ru",
        "args": ["-seed", "3", "-name", "GoldAim", "-species", "Hu", "-background", "Cj",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            (["z", "a"], "aiming_prompt"),
            (["", "M", "a"], "memorise_spell_desc"),
            (["", "", "S", "y"], None),
        ],
        "expect_no_cyrillic": False,
    },
    {
        "name": "item_prompt_ru",
        "args": ["-seed", "1", "-name", "GoldPrm", "-species", "Mi", "-background", "Fi",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            ("c", None),
            ("w", "wield_prompt"),
            (["", "d"], "drop_prompt"),
            (["", "?", "?"], "help_commands"),
            (["", "", "S", "y"], None),
        ],
        "expect_no_cyrillic": False,
    },
])

SCENARIOS.append({
    "name": "newgame_named_ru",
    "args": ["-seed", "1", "-name", "Fighter", "-extra-opt-last", "language=ru"],
    "prefs": NEWGAME_PREFS,
    "steps": [
        ("", "species"),
        (" ", "class_first"),
        ("a", "class_selected"),
        ("d", "weapon"),
        (["\x7f", "\x7f"], "back"),
        ("\x11", None),
    ],
    "expect_no_cyrillic": False,
})

SCENARIOS.append({
    "name": "charsheet_ru",
    "args": ["-seed", "1", "-name", "GoldCS", "-species", "Mi", "-background", "Fi",
             "-extra-opt-last", "language=ru"],
    "steps": [
        ("c", None),
        ("%", "char_sheet"),
        (["\x1b", "A"], "mutations"),
        (["\x1b", "\x0f"], "overview"),
        (["\x1b", "S", "y"], None),
    ],
    "expect_no_cyrillic": False,
})


SCENARIOS.append({
    "name": "sigmund_speech_ru",
    "args": ["-seed", "1", "-name", "GoldWiz", "-species", "Mi", "-background", "Fi",
             "-wizard", "-extra-opt-last", "language=ru"],
    "steps": [
        ("c", None),
        ("&", None),
        ("wiz\r", None),
        ("m", None),
        ("Sigmund\r", None),
        (" ", "encounter"),
        ([".", ".", ".", ".", ".", ".", ".", "."], "speech"),
        ("", "messages"),
        (["", ""], None),
    ],
    "expect_no_cyrillic": False,
})

SCENARIOS.append({
    "name": "ignis_ability_ru",
    "args": ["-seed", "7", "-name", "GoldIg", "-species", "MD", "-background", "CA",
             "-extra-opt-last", "language=ru"],
    "steps": [
        ("c", "start"),
        ("a", "abilities_menu"),
        ("?", "abilities_desc_mode"),
        ("a", "foxfire_swarm_desc"),
        (["\x1b", "\x1b"], "back"),
        ("\x13", None),
    ],
    "expect_no_cyrillic": False,
})
SCENARIOS.append({
    "name": "death_screen_ru",
    "args": ["-seed", "1", "-name", "GoldWiz", "-species", "Mi", "-background", "Fi",
             "-wizard", "-extra-opt-last", "language=ru"],
    "steps": [
        ("c", None),
        ("&", None),
        ("wiz\r", None),
        ("m", None),
        ("Sigmund\r", None),
        (" ", None),
        (["."] * 20, "die_prompt"),
        ("Y", None),
        (" ", "died"),
        ("", "death_screen"),
    ],
    "expect_no_cyrillic": False,
})


class Screen:
    """Минимальный эмулятор терминала 80x24 для детерминированных снимков."""

    def __init__(self, rows=ROWS, cols=COLS):
        self.rows = rows
        self.cols = cols
        self.grid = [[" "] * cols for _ in range(rows)]
        self.r = 0
        self.c = 0
        self.top = 0
        self.bot = rows - 1
        self.buf = ""

    def _clear_all(self):
        self.grid = [[" "] * self.cols for _ in range(self.rows)]

    def _scroll_up(self):
        self.grid.pop(self.top)
        self.grid.insert(self.bot, [" "] * self.cols)

    def _put(self, ch):
        if ch == "\r":
            self.c = 0
        elif ch == "\n":
            if self.r == self.bot:
                self._scroll_up()
            elif self.r + 1 < self.rows:
                self.r += 1
        elif ch == "\b":
            self.c = max(0, self.c - 1)
        elif ch == "\t":
            self.c = min(self.cols - 1, (self.c + 8) & ~7)
        elif ord(ch) >= 32:
            if 0 <= self.r < self.rows and 0 <= self.c < self.cols:
                self.grid[self.r][self.c] = ch
            self.c += 1
            if self.c >= self.cols:
                self.c = self.cols - 1

    def feed(self, text):
        data = self.buf + text
        self.buf = ""
        i = 0
        n = len(data)
        while i < n:
            if data[i] == "\x1b":
                m = CSI_RE.match(data, i)
                if not m:
                    # Незавершённая escape-последовательность на границе чанка
                    if n - i < 16:
                        self.buf = data[i:]
                        break
                    i += 1
                    continue
                params_s, cmd, esc = m.group(1), m.group(2), m.group(3)
                i = m.end()
                if esc == "c":
                    self._clear_all()
                    self.r = self.c = 0
                    self.top, self.bot = 0, self.rows - 1
                elif esc == "D":
                    if self.r == self.bot:
                        self._scroll_up()
                    elif self.r + 1 < self.rows:
                        self.r += 1
                elif esc == "M":
                    if self.r == self.top:
                        self.grid.pop(self.bot)
                        self.grid.insert(self.top, [" "] * self.cols)
                    elif self.r > 0:
                        self.r -= 1
                elif cmd:
                    self._csi(params_s or "", cmd)
            else:
                self._put(data[i])
                i += 1

    def _csi(self, params_s, cmd):
        if params_s.startswith("?"):
            return
        nums = [int(p) if p else 0 for p in params_s.split(";")] if params_s else []
        p1 = nums[0] if nums else 0
        p2 = nums[1] if len(nums) > 1 else 0
        if cmd in ("H", "f"):
            self.r = max(0, min(self.rows - 1, (p1 or 1) - 1))
            self.c = max(0, min(self.cols - 1, (p2 or 1) - 1))
        elif cmd == "A":
            self.r = max(0, self.r - (p1 or 1))
        elif cmd == "B":
            self.r = min(self.rows - 1, self.r + (p1 or 1))
        elif cmd == "C":
            self.c = min(self.cols - 1, self.c + (p1 or 1))
        elif cmd == "D":
            self.c = max(0, self.c - (p1 or 1))
        elif cmd == "G":
            self.c = max(0, min(self.cols - 1, (p1 or 1) - 1))
        elif cmd == "d":
            self.r = max(0, min(self.rows - 1, (p1 or 1) - 1))
        elif cmd == "J":
            if p1 in (2, 3):
                self._clear_all()
            elif p1 == 0:
                for c in range(self.c, self.cols):
                    self.grid[self.r][c] = " "
                for r in range(self.r + 1, self.rows):
                    self.grid[r] = [" "] * self.cols
            elif p1 == 1:
                for r in range(self.r):
                    self.grid[r] = [" "] * self.cols
                for c in range(self.c + 1):
                    self.grid[self.r][c] = " "
        elif cmd == "K":
            if p1 == 0:
                for c in range(self.c, self.cols):
                    self.grid[self.r][c] = " "
            elif p1 == 1:
                for c in range(self.c + 1):
                    self.grid[self.r][c] = " "
            elif p1 == 2:
                self.grid[self.r] = [" "] * self.cols
        elif cmd == "X":
            for c in range(self.c, min(self.cols, self.c + (p1 or 1))):
                self.grid[self.r][c] = " "
        elif cmd == "P":
            cnt = p1 or 1
            row = self.grid[self.r]
            del row[self.c:self.c + cnt]
            row.extend([" "] * (self.cols - len(row)))
        elif cmd == "@":
            cnt = p1 or 1
            row = self.grid[self.r]
            self.grid[self.r] = (row[:self.c] + [" "] * cnt + row[self.c:])[:self.cols]
        elif cmd == "r":
            self.top = max(0, (p1 or 1) - 1)
            self.bot = min(self.rows - 1, (p2 or self.rows) - 1)
            if self.top > self.bot:
                self.top, self.bot = 0, self.rows - 1
            self.r = self.c = 0
        elif cmd == "L":
            cnt = min(p1 or 1, self.bot - self.r + 1)
            for _ in range(cnt):
                self.grid.pop(self.bot)
                self.grid.insert(self.r, [" "] * self.cols)
        elif cmd == "M":
            cnt = min(p1 or 1, self.bot - self.r + 1)
            for _ in range(cnt):
                self.grid.pop(self.r)
                self.grid.insert(self.bot, [" "] * self.cols)

    def snapshot(self):
        lines = ["".join(row).rstrip() for row in self.grid]
        while lines and not lines[-1]:
            lines.pop()
        return "\n".join(lines)


def run_scenario(exe, sc):
    with tempfile.TemporaryDirectory() as home:
        if "prefs" in sc:
            (pathlib.Path(home) / "saves").mkdir()
            (pathlib.Path(home) / "saves" / "start-ns.prf").write_text(sc["prefs"], encoding="utf-8")
        env = dict(os.environ, TERM="xterm", LC_ALL="C.UTF-8", HOME=home)
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(os.path.dirname(exe))
            os.execve(exe, [exe, "-dir", home, *sc["args"]], env)
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
        scr = Screen()
        utf8_tail = b""

        def pump(first, idle):
            nonlocal utf8_tail
            deadline = time.monotonic() + first
            while time.monotonic() < deadline:
                if select.select([fd], [], [], 0.05)[0]:
                    try:
                        data = os.read(fd, 65536)
                    except OSError:
                        return False
                    if not data:
                        return False
                    raw = utf8_tail + data
                    # Сохранить незавершённый UTF-8 символ на границе чанка
                    cut = len(raw)
                    for k in range(1, min(4, len(raw)) + 1):
                        b = raw[-k]
                        if b & 0xC0 == 0xC0:
                            expected = 2 if b < 0xE0 else (3 if b < 0xF0 else 4)
                            if k < expected:
                                cut = len(raw) - k
                            break
                        if b < 0x80:
                            break
                    utf8_tail = raw[cut:]
                    scr.feed(raw[:cut].decode("utf-8", "replace"))
                    deadline = time.monotonic() + idle
            return True

        alive = pump(180, 1.0)
        parts = []
        for keys, label in sc["steps"]:
            seq = [keys] if isinstance(keys, str) else keys
            for k in seq:
                if not alive:
                    break
                os.write(fd, k.encode())
                alive = pump(3.0, 0.25)
            if label:
                parts.append(f"=== {label} ===\n{scr.snapshot()}\n")
        if alive:
            os.kill(pid, signal.SIGKILL)
        _, status = os.waitpid(pid, 0)
        os.close(fd)
        exit_ok = (not alive) and os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0
        parts.append(f"=== exit ===\nclean_exit={exit_ok}\n")
        text = "\n".join(parts)
        text = re.sub(r"The game lasted \d\d:\d\d:\d\d", "The game lasted HH:MM:SS", text)
        text = re.sub(r"Игра длилась \d\d:\d\d:\d\d", "Игра длилась HH:MM:SS", text)
        text = re.sub(r"/tmp/tmp[^/\s]+/", "/tmp/TMP/", text)
        text = re.sub(r"Began as (.+) on [A-Z][a-z]{2} \d{1,2}, \d{4}\.", r"Began as \1 on DATE.", text)
        text = re.sub(r"Начало пути: (.+) \(\d{1,2} [а-яё]{3,4}\.? \d{4}\)\.", r"Начало пути: \1 (DATE).", text)
        return text


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("crawl", help="Путь к бинарнику console-сборки crawl")
    ap.add_argument("--update", action="store_true", help="Явно перезаписать эталоны")
    ap.add_argument("--scenario", help="Запустить только один сценарий по имени")
    ap.add_argument("--dir", default=None, help="Каталог эталонов (по умолчанию tests/golden)")
    args = ap.parse_args()

    exe = str(pathlib.Path(args.crawl).resolve())
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    golden_dir = pathlib.Path(args.dir) if args.dir else (repo_root / "tests" / "golden")
    golden_dir.mkdir(parents=True, exist_ok=True)

    selected = [s for s in SCENARIOS if not args.scenario or s["name"] == args.scenario]
    if not selected:
        print(f"Неизвестный сценарий: {args.scenario}", file=sys.stderr)
        return 2

    failed = 0
    for sc in selected:
        actual = run_scenario(exe, sc)
        if sc["expect_no_cyrillic"] and CYRILLIC.search(actual):
            print(f"ОШИБКА {sc['name']}: обнаружена кириллица при language=en")
            failed += 1
        target = golden_dir / f"{sc['name']}.golden"
        if args.update:
            target.write_text(actual, encoding="utf-8")
            print(f"updated {sc['name']} -> {target}")
            continue
        if not target.exists():
            print(f"ОШИБКА {sc['name']}: нет эталона {target} (запусти с --update)")
            failed += 1
            continue
        expected = target.read_text(encoding="utf-8")
        if actual == expected:
            print(f"ok     {sc['name']}")
        else:
            failed += 1
            print(f"DIFF   {sc['name']}:")
            diff = difflib.unified_diff(
                expected.splitlines(keepends=True),
                actual.splitlines(keepends=True),
                fromfile=f"golden/{sc['name']}.golden",
                tofile=f"actual/{sc['name']}",
                n=2,
            )
            sys.stdout.writelines(list(diff)[:120])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
