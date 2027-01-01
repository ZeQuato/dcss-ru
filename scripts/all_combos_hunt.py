#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""all_combos_hunt.py: прогон всех допустимых комбинаций раса x класс DCSS 0.35.0
в консоли (language=ru) и сбор непереведённых английских фрагментов.
"""
import argparse
import collections
import concurrent.futures
import fcntl
import json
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

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import golden  # noqa: E402

ROWS, COLS = 24, 80

ALLOWED_WORDS = {
    "ac", "ev", "sh", "xl", "xls", "hp", "hps", "mp", "str", "int", "dex",
    "tab", "esc", "ctrl", "shift", "alt", "enter", "space", "del", "ins",
    "pgup", "pgdn", "home", "end", "num", "click", "meta",
    "dcss", "crawl", "stone", "soup", "version", "seed", "seeded", "utf", "ascii",
    "hunt", "wiz", "wizard", "morgue", "tmp",
    "ii", "iii", "iv", "vi", "vii", "viii", "ix", "xi", "xii",
    "rf", "rc", "rn", "rpois", "relec", "rcorr", "will", "sinv", "fly", "rmut",
    "regen", "slay", "stlh", "mr", "aut", "auts", "turn",
    "ok", "no", "yes",
}

LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'_-]{2,}")
TMP_PATH_RE = re.compile(r"/tmp/\S+")


def load_species_and_jobs(repo_root: pathlib.Path):
    sp_dir = repo_root / "upstream/crawl-ref/source/dat/species"
    species = []
    for f in sorted(sp_dir.glob("*.yaml")):
        if f.name.startswith("deprecated"):
            continue
        t = f.read_text(encoding="utf-8")
        m_diff = re.search(r"^difficulty:\s*(\S+)", t, re.M)
        if not m_diff or m_diff.group(1) == "False":
            continue
        m_name = re.search(r"^name:\s*(.+)", t, re.M)
        m_short = re.search(r"^short_name:\s*(\S+)", t, re.M)
        name = m_name.group(1).strip().strip('"')
        short = m_short.group(1).strip().strip('"') if m_short else name[:2]
        species.append((short, name))

    job_h = repo_root / "dist/tree-linux-console/crawl-ref/source/job-data.h"
    jobs = []
    jd = job_h.read_text(encoding="utf-8")
    for m in re.finditer(r'\{\s*JOB_(\w+),\s*\{\s*"([^"]+)",\s*"([^"]+)"', jd):
        pos = m.start()
        ctx = jd[max(0, pos - 220):pos]
        if "TAG_MAJOR_VERSION == 34" in ctx and "#endif" not in ctx.split("TAG_MAJOR_VERSION == 34")[-1]:
            continue
        jobs.append((m.group(2), m.group(3)))
    return species, jobs


def extract_english_lines(screen_text: str):
    found = []
    for raw in screen_text.splitlines():
        line = raw.strip()
        if not line:
            continue
        cleaned = TMP_PATH_RE.sub("/tmp/TMP", line)
        if cleaned.startswith("Enter Wizard Command") or cleaned.startswith("WARNING: ABOUT TO ENTER WIZARD"):
            continue
        if cleaned.startswith("If you continue, your game will not be scored"):
            continue
        if cleaned.startswith("You are now in wizard mode") or cleaned.startswith("Really enter wizard mode"):
            continue
        if cleaned.startswith("Gain how many experience") or cleaned.startswith("Enter monster name"):
            continue
        if cleaned.startswith("You are already at"):
            continue
        if "Seeded" in cleaned and "Лучшие исследователи" in cleaned:
            continue
        words = LATIN_WORD_RE.findall(cleaned)
        bad_words = []
        for w in words:
            wl = w.lower().strip("'-_")
            if len(wl) < 3:
                continue
            if wl in ALLOWED_WORDS:
                continue
            if re.fullmatch(r"[ivxlcdm]+", wl):
                continue
            bad_words.append(w)
        if not bad_words:
            continue
        if "#" in cleaned and cleaned.count("#") >= 4 and len(bad_words) == 1 and len(bad_words[0]) <= 4:
            continue
        norm = re.sub(r"\b\d+(?:\.\d+)?%?", "N", cleaned)
        norm = re.sub(r"\s+", " ", norm).strip()
        found.append((norm, cleaned))
    return found


def run_combo(task):
    exe, sp_abbr, sp_name, bg_abbr, bg_name, seed, do_wizard_deep, do_death = task
    combo = f"{sp_abbr}{bg_abbr}"
    args = [
        "-seed", str(seed),
        "-name", "Hunt",
        "-species", sp_name,
        "-background", bg_name,
        "-extra-opt-last", "language=ru",
    ]
    if do_wizard_deep or do_death:
        args.append("-wizard")

    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, TERM="xterm", LC_ALL="C.UTF-8", HOME=home)
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(os.path.dirname(exe))
            os.execve(exe, [exe, "-dir", home, *args], env)
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
        scr = golden.Screen()
        utf8_tail = b""

        def pump(first=1.2, idle=0.05):
            nonlocal utf8_tail
            dl = time.monotonic() + first
            while time.monotonic() < dl:
                if select.select([fd], [], [], 0.02)[0]:
                    try:
                        data = os.read(fd, 65536)
                    except OSError:
                        return False
                    if not data:
                        return False
                    raw = utf8_tail + data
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
                    dl = time.monotonic() + idle
            return True

        def send(keys, first=0.8, idle=0.05):
            for k in ([keys] if isinstance(keys, str) else keys):
                try:
                    os.write(fd, k.encode())
                except OSError:
                    return False
                if not pump(first, idle):
                    return False
            return True

        alive = pump(8.0, 0.10)
        if not alive:
            os.waitpid(pid, 0)
            os.close(fd)
            return {"combo": combo, "status": "forbidden", "hits": []}

        for _ in range(3):
            snap0 = scr.snapshot()
            if "ОЗ:" in snap0 or "HP:" in snap0:
                break
            if "Выбери вид" in snap0 or "Select your species" in snap0 or "Выбери класс" in snap0:
                break
            if not send("a", 1.2, 0.07):
                alive = False
                break
        snap_start = scr.snapshot()
        if not alive or ("ОЗ:" not in snap_start and "HP:" not in snap_start):
            if alive:
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
            os.waitpid(pid, 0)
            os.close(fd)
            return {"combo": combo, "status": "forbidden", "hits": []}

        screens = {}
        screens["start"] = snap_start

        if send("\x10"):
            screens["messages_start"] = scr.snapshot()
            send("\x1b")

        if send("%"):
            screens["char_sheet"] = scr.snapshot()
            send("\x1b")

        if send("A"):
            screens["mutations"] = scr.snapshot()
            send("\x1b")

        if send("a"):
            s_ab = scr.snapshot()
            screens["abilities"] = s_ab
            if " - " in s_ab:
                if send("?"):
                    screens["abilities_help"] = scr.snapshot()
                    if send("a"):
                        screens["ability_desc"] = scr.snapshot()
            send(["\x1b", "\x1b", "\x1b"])

        if send("I"):
            s_sp = scr.snapshot()
            screens["spells"] = s_sp
            if "a - " in s_sp:
                if send("a"):
                    screens["spell_desc"] = scr.snapshot()
            send(["\x1b", "\x1b", "\x1b"])

        if send("i"):
            s_inv = scr.snapshot()
            screens["inventory"] = s_inv
            for letter in ("a", "b", "c"):
                if f" {letter} - " in s_inv or s_inv.startswith(f"{letter} - "):
                    if send(letter):
                        screens[f"item_desc_{letter}"] = scr.snapshot()
                        send("\x1b")
            send(["\x1b", "\x1b"])

        if send("m"):
            screens["skills"] = scr.snapshot()
            send("\x1b")

        if send("^"):
            s_rel = scr.snapshot()
            if "не поклоня" not in s_rel.lower() and "not religious" not in s_rel.lower():
                screens["religion_main"] = s_rel
                if send("!"):
                    screens["religion_powers"] = scr.snapshot()
                if send("!"):
                    screens["religion_wrath"] = scr.snapshot()
            send(["\x1b", "\x1b"])

        if do_wizard_deep:
            if send(["&", "wiz\r", " "], 0.8, 0.05):
                send(["&", "L", "5\r", " ", " ", " "], 0.8, 0.05)
                if send("A"):
                    screens["mutations_xl5"] = scr.snapshot()
                    send("\x1b")
                send(["o", "o", "\t", "\t", "\t", "\t", "\t", "\t", "g", " "], 0.6, 0.04)
                if send("\x10"):
                    screens["messages_deep"] = scr.snapshot()
                    send("\x1b")

        if do_death:
            if not do_wizard_deep:
                send(["&", "wiz\r", " "], 0.8, 0.05)
            send(["&", "m", "Sigmund\r", " "], 0.8, 0.05)
            send(["."] * 18, 0.35, 0.03)
            send(["Y", " ", " ", "\x1b"], 0.8, 0.06)
            screens["death_screen"] = scr.snapshot()

        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
        try:
            os.waitpid(pid, 0)
        except OSError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass

        hits = []
        for scr_name, scr_text in screens.items():
            for norm, raw in extract_english_lines(scr_text):
                hits.append((scr_name, norm, raw))
        return {"combo": combo, "status": "ok", "screens": len(screens), "hits": hits}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--crawl", default="dist/tree-linux-console/crawl-ref/source/crawl")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out-md", default="notes/english-hunt-ru8.md")
    ap.add_argument("--out-json", default="/tmp/english-hunt-ru8.json")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    repo_root = SCRIPT_DIR.parent
    exe = str((repo_root / args.crawl).resolve())
    species, jobs = load_species_and_jobs(repo_root)
    print(f"Loaded {len(species)} species x {len(jobs)} jobs = {len(species)*len(jobs)} pairs", flush=True)

    tasks = []
    seen_sp_death = set()
    seen_bg_death = set()
    seed = 100
    for si, (sp_a, sp_n) in enumerate(species):
        for bi, (bg_a, bg_n) in enumerate(jobs):
            seed += 1
            do_deep = (sp_a in ("Ds", "Dr")) or (bi < 3) or (si < 2)
            do_death = (sp_a not in seen_sp_death) or (bg_a not in seen_bg_death)
            if do_death:
                seen_sp_death.add(sp_a)
                seen_bg_death.add(bg_a)
            tasks.append((exe, sp_a, sp_n, bg_a, bg_n, seed, do_deep, do_death))

    if args.limit > 0:
        tasks = tasks[:args.limit]

    t0 = time.monotonic()
    ok_count = 0
    forb_count = 0
    total_hits = 0
    agg = {}

    with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as ex:
        for idx, res in enumerate(ex.map(run_combo, tasks), 1):
            if res["status"] == "ok":
                ok_count += 1
                for scr_name, norm, raw in res["hits"]:
                    total_hits += 1
                    e = agg.get(norm)
                    if e is None:
                        e = {"count": 0, "screens": collections.Counter(), "combos": [], "sample": raw}
                        agg[norm] = e
                    e["count"] += 1
                    e["screens"][scr_name] += 1
                    if len(e["combos"]) < 8 and res["combo"] not in e["combos"]:
                        e["combos"].append(res["combo"])
            else:
                forb_count += 1
            if idx % 100 == 0 or idx == len(tasks):
                dt = time.monotonic() - t0
                print(f"[{idx}/{len(tasks)}] ok={ok_count} forbidden={forb_count} hits={total_hits} unique={len(agg)} ({dt:.1f}s)", flush=True)

    sorted_items = sorted(agg.items(), key=lambda kv: (-kv[1]["count"], kv[0]))

    json_data = {
        "total_pairs": len(tasks),
        "ok_combos": ok_count,
        "forbidden_combos": forb_count,
        "total_hits": total_hits,
        "unique_fragments": len(sorted_items),
        "items": [
            {
                "norm": k,
                "count": v["count"],
                "screens": dict(v["screens"]),
                "combos": v["combos"],
                "sample": v["sample"],
            }
            for k, v in sorted_items
        ],
    }
    pathlib.Path(args.out_json).write_text(json.dumps(json_data, ensure_ascii=False, indent=2), encoding="utf-8")

    bt = chr(96)
    out_md = repo_root / args.out_md
    out_md.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Поиск английского текста по всем комбинациям раса x класс (DCSS 0.35.0)",
        "",
        f"- Всего пар проверено: **{len(tasks)}**",
        f"- Допустимых комбинаций прогнано: **{ok_count}** (запрещённых: {forb_count})",
        f"- Всего показов английских фрагментов: **{total_hits}**",
        f"- Уникальных фрагментов: **{len(sorted_items)}**",
        "",
        "## Топ-150 по частоте",
        "",
        "| # | Показов | Экраны | Примеры комбинаций | Фрагмент |",
        "|---|---:|---|---|---|",
    ]
    for i, (k, v) in enumerate(sorted_items[:150], 1):
        scrs = ", ".join(f"{s}({c})" for s, c in v["screens"].most_common(3))
        cmbs = ", ".join(v["combos"][:5])
        frag = v["sample"].replace("|", "\\|").replace(bt, "'")
        lines.append(f"| {i} | {v['count']} | {scrs} | {cmbs} | {bt}{frag}{bt} |")

    if len(sorted_items) > 150:
        lines.append("")
        lines.append(f"## Остальные уникальные фрагменты ({len(sorted_items) - 150} шт.)")
        lines.append("")
        for i, (k, v) in enumerate(sorted_items[150:], 151):
            scrs = ", ".join(s for s, _ in v["screens"].most_common(2))
            frag = v["sample"].replace(bt, "'")
            lines.append(f"{i}. ({v['count']}x, {scrs}) {bt}{frag}{bt}")

    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved report -> {out_md} and {args.out_json}")


if __name__ == "__main__":
    main()
