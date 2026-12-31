#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""coverage_hunt.py: динамический и статический поиск непереведённых строк DCSS.

Пример:
  python3 scripts/coverage_hunt.py \
    --crawl dist/tree-linux-console/crawl-ref/source/crawl \
    --src translations/ru \
    --upstream upstream \
    --out /workspace/dcss-ru/notes/coverage-ru4.md
"""
import argparse
import collections
import pathlib
import re
import sys

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import golden  # noqa: E402

LATIN_WORD_RE = re.compile(r"\b[A-Za-z]{3,}\b")
TAG_RE = re.compile(r"</?[a-z]+>")

ALLOWED_WORDS = {
    "ac", "ev", "sh", "xl", "xls", "hp", "mp", "str", "int", "dex",
    "tab", "esc", "ctrl", "shift", "alt", "enter", "space", "del", "ins",
    "pgup", "pgdn", "home", "end", "num", "click",
    "dcss", "crawl", "stone", "soup", "version", "seed", "utf", "ascii",
    "huntmi", "huntsu", "huntbe", "huntre", "huntsh", "huntcj",
    "goldmi", "goldgn", "goldmg", "goldbe", "goldcs", "huntds", "huntwiz",
    "iii", "iv", "vi", "vii", "viii", "ix", "xi", "xii",
    "rf", "rc", "rn", "rpois", "relec", "rcorr", "will", "sinv", "fly",
    "regen", "slay", "stlh",
}

HUNT_SCENARIOS = [
    {
        "name": "mi_fi_warrior",
        "args": ["-seed", "11", "-name", "HuntMi", "-species", "Mi", "-background", "Fi",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            ("c", "start"),
            (["o", "o", "\t", "\t", "\t", "\t", "\t", "\t", "g"], "combat"),
            ("i", "inventory"),
            ("a", "item_describe"),
            (["\x1b", "\x1b", "w"], "prompt_wield"),
            (["\x1b", "W"], "prompt_wear"),
            (["\x1b", "d"], "prompt_drop"),
            (["\x1b", "%"], "char_sheet"),
            (["\x1b", "m"], "skills"),
            (["\x1b", "?"], "help_menu"),
            ("?", "help_commands"),
            (["\x1b", "\x1b", "\x0f"], "overview"),
            (["\x1b", "x", "l", "l", "v"], "examine_tile"),
            (["\x1b", "\x1b", "\x10"], "messages"),
            (["\x1b", "S", "y"], None),
        ],
    },
    {
        "name": "de_su_summoner",
        "args": ["-seed", "12", "-name", "HuntSu", "-species", "DE", "-background", "Su",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            ("", "start"),
            ("I", "spell_list"),
            ("a", "spell_describe"),
            (["\x1b", "\x1b", "M"], "memorise_menu"),
            (["\t", "a"], "memorise_describe"),
            (["\x1b", "\x1b", "z", "a"], "aim_spell"),
            (["\x1b", "i"], "inventory"),
            ("a", "item_describe"),
            (["\x1b", "\x1b", "%"], "char_sheet"),
            (["\x1b", "S", "y"], None),
        ],
    },
    {
        "name": "mi_be_trog",
        "args": ["-seed", "13", "-name", "HuntBe", "-species", "Mi", "-background", "Be",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            ("c", "start"),
            ("^", "religion_main"),
            ("!", "religion_powers"),
            ("!", "religion_wrath"),
            (["\x1b", "a"], "abilities"),
            (["\x1b", "o", "\t", "\t", "\t", "\t", "g"], "combat"),
            ("\x10", "messages"),
            (["\x1b", "S", "y"], None),
        ],
    },
    {
        "name": "gr_re_reaver",
        "args": ["-seed", "14", "-name", "HuntRe", "-species", "Gr", "-background", "Re",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            ("", "start"),
            ("z", "cast_prompt"),
            ("a", "aim_spell"),
            (["\x1b", "i"], "inventory"),
            (["\x1b", "m"], "skills"),
            (["\x1b", "x", "h", "v"], "examine_tile"),
            (["\x1b", "\x1b", "\x10"], "messages"),
            (["\x1b", "S", "y"], None),
        ],
    },
    {
        "name": "tr_sh_shapeshifter",
        "args": ["-seed", "15", "-name", "HuntSh", "-species", "Tr", "-background", "Sh",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            ("", "start"),
            ("i", "inventory"),
            ("a", "item_describe"),
            (["\x1b", "\x1b", "a"], "abilities"),
            (["\x1b", "%"], "char_sheet"),
            (["\x1b", "m"], "skills"),
            (["\x1b", "S", "y"], None),
        ],
    },
    {
        "name": "hu_cj_conjurer",
        "args": ["-seed", "16", "-name", "HuntCj", "-species", "Hu", "-background", "Cj",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            ("", "start"),
            ("M", "memorise_menu"),
            (["\x1b", "z", "a"], "aim_spell"),
            (["\x1b", "q"], "prompt_quaff"),
            (["\x1b", "r"], "prompt_read"),
            (["\x1b", "e"], "prompt_evoke"),
            (["\x1b", "f"], "prompt_fire"),
            (["\x1b", "\x10"], "messages"),
            (["\x1b", "S", "y"], None),
        ],
    },
    {
        "name": "ds_ne_deep",
        "args": ["-seed", "17", "-name", "HuntDs", "-species", "Ds", "-background", "Ne",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            ("", "start"),
            ("A", "mutations"),
            (["\x1b", "%"], "char_sheet"),
            (["\x1b", "\x06"], "stash_search"),
            (["\x1b", "\x0f"], "overview"),
            (["\x1b", "S", "y"], None),
        ],
    },
    {
        "name": "wiz_boss_staff",
        "args": ["-seed", "18", "-name", "HuntWiz", "-species", "Hu", "-background", "Cj",
                 "-extra-opt-last", "language=ru"],
        "steps": [
            (["&", "w", "i", "z", "\r"], None),
            (["&", "o", "s", "t", "a", "f", "f", " ", "o", "f", " ", "f", "i", "r", "e", "\r", "g", "i", "b"], "staff_describe"),
            (["\x1b", "\x1b", "&", "I", "y"], None),
            (["&", "m", "S", "i", "g", "m", "u", "n", "d", "\r", "x", "v"], "boss_examine"),
            (["\x1b", "\x1b", "&", ">", "D", ":", "2", "\r"], "floor_d2"),
            (["S", "y"], None),
        ],
    },
]


def is_untranslated_line(line: str) -> list[str]:
    words = []
    for m in LATIN_WORD_RE.finditer(line):
        w = m.group(0)
        wl = w.lower()
        if wl in ALLOWED_WORDS:
            continue
        if w.isupper() and len(w) >= 4:
            continue
        words.append(w)
    return words


def run_dynamic_hunt(crawl_bin: pathlib.Path):
    total_lines = 0
    latin_lines = 0
    findings = collections.defaultdict(lambda: {"count": 0, "screens": set(), "words": []})
    screen_stats = collections.defaultdict(lambda: {"total": 0, "latin": 0})

    for sc in HUNT_SCENARIOS:
        try:
            raw_out = golden.run_scenario(str(crawl_bin.resolve()), sc)
        except Exception as exc:
            print(f"[warn] scenario {sc['name']} failed: {exc}", file=sys.stderr)
            continue
        snaps = []
        cur_label = "screen"
        cur_buf = []
        for ln in raw_out.splitlines():
            m = re.match(r"^===\s+(.+?)\s+===$", ln)
            if m:
                if cur_buf:
                    snaps.append((cur_label, "\n".join(cur_buf)))
                cur_label = m.group(1)
                cur_buf = []
            else:
                cur_buf.append(ln)
        if cur_buf:
            snaps.append((cur_label, "\n".join(cur_buf)))
        for label, screen_text in snaps:
            if label == "exit":
                continue
            screen_key = f"{sc['name']}:{label}"
            for raw_line in screen_text.splitlines():
                line = raw_line.strip()
                if not line:
                    continue
                if not re.search(r"[A-Za-zА-Яа-яЁё]", line):
                    continue
                total_lines += 1
                screen_stats[label]["total"] += 1
                bad = is_untranslated_line(line)
                if bad:
                    latin_lines += 1
                    screen_stats[label]["latin"] += 1
                    norm = re.sub(r"\s+", " ", line)
                    entry = findings[norm]
                    entry["count"] += 1
                    entry["screens"].add(screen_key)
                    if not entry["words"]:
                        entry["words"] = bad

    return {
        "total_lines": total_lines,
        "latin_lines": latin_lines,
        "unique_lines": len(findings),
        "findings": findings,
        "screen_stats": screen_stats,
    }


CALL_RE = re.compile(
    r"\b(mpr|mprf|mprf_nocap|simple_monster_message|prompt_invent_item|yesno|"
    r"cprintf|wrapcprintf|make_stringf|set_title|update_tip_text|"
    r"formatted_string::parse_string)\s*\("
)
STR_LIT_RE = re.compile(r'"((?:[^"\\]|\\.)*)"')


def load_catalog_keys(src_dir: pathlib.Path):
    exact = set()
    templates = []
    strings_dir = src_dir / "strings"
    for txt in sorted(strings_dir.glob("*.txt")):
        if txt.name == "index.txt":
            continue
        content = txt.read_text(encoding="utf-8", errors="replace")
        for block in content.split("%%%%"):
            lines = [l for l in block.splitlines() if l.strip() and not l.strip().startswith("#")]
            if not lines:
                continue
            key = lines[0].strip()
            exact.add(key.lower())
            exact.add(TAG_RE.sub("", key).strip().lower())
            if "{" in key and "}" in key:
                pat = re.escape(TAG_RE.sub("", key).strip().lower())
                pat = re.sub(r"\\\{[0-9]+(?::[^}]+)?\\\}", ".*?", pat)
                try:
                    templates.append(re.compile("^" + pat + "$"))
                except re.error:
                    pass
    return exact, templates


def normalize_c_literal(raw: str) -> str:
    s = raw.replace("\\n", "\n").replace("\\t", "\t").replace('\\"', '"')
    s = TAG_RE.sub("", s).strip()
    return s


def is_translatable_literal(s: str) -> bool:
    if len(s) < 4:
        return False
    if not re.search(r"[A-Za-z]{3,}", s):
        return False
    if re.fullmatch(r"[%0-9.+\-\s:;,/()\[\]{}_|<>#*]+", s):
        return False
    if s.startswith(("dat/", "http", "Crawl", "ERROR", "BUG:", "ASSERT")):
        return False
    if " " not in s and not re.match(r"^[A-Z][a-z]{3,}$", s):
        return False
    return True


def is_covered(s: str, exact: set[str], templates: list) -> bool:
    low = s.lower().strip()
    if low in exact:
        return True
    probe = re.sub(r"%[+#0\- ]*[0-9*]*\.?[0-9*]*(?:ll|l|h|z)?[diuoxXfFeEgGaAcsp]", "X", low)
    if probe in exact:
        return True
    for rx in templates:
        if rx.match(probe):
            return True
    return False


def run_static_hunt(upstream_dir: pathlib.Path, src_dir: pathlib.Path):
    exact, templates = load_catalog_keys(src_dir)
    source_dir = upstream_dir / "crawl-ref" / "source"
    file_stats = {}
    missing_counter = collections.Counter()
    missing_files = collections.defaultdict(set)

    cc_files = sorted(
        p for p in source_dir.glob("*.cc")
        if not p.name.startswith(("wiz-", "dbg-", "test", "ng-restr"))
    )

    total_str = 0
    covered_str = 0
    for cc in cc_files:
        text = cc.read_text(encoding="utf-8", errors="replace")
        f_tot = 0
        f_cov = 0
        for m in CALL_RE.finditer(text):
            chunk = text[m.end():m.end() + 300]
            semi = chunk.find(";")
            if semi != -1:
                chunk = chunk[:semi]
            lits = STR_LIT_RE.findall(chunk)
            if not lits:
                continue
            for raw in lits:
                s = normalize_c_literal(raw)
                for line in s.splitlines():
                    line = line.strip()
                    if not is_translatable_literal(line):
                        continue
                    f_tot += 1
                    total_str += 1
                    if is_covered(line, exact, templates):
                        f_cov += 1
                        covered_str += 1
                    else:
                        missing_counter[line] += 1
                        missing_files[line].add(cc.name)
        if f_tot > 0:
            file_stats[cc.name] = (f_cov, f_tot)

    desc_dir = source_dir / "dat" / "descript"
    ru_up = desc_dir / "ru"
    ru_ov = src_dir / "descript"
    desc_stats = {}

    def db_keys(p: pathlib.Path):
        if not p.exists():
            return set()
        ks = set()
        for blk in p.read_text(encoding="utf-8", errors="replace").split("%%%%"):
            ls = [l.strip() for l in blk.splitlines() if l.strip() and not l.strip().startswith("#")]
            if ls:
                ks.add(ls[0].lower())
        return ks

    desc_tot = 0
    desc_cov = 0
    for f in sorted(desc_dir.glob("*.txt")):
        en = db_keys(f)
        ru = db_keys(ru_up / f.name) | db_keys(ru_ov / f.name)
        cov = len(en & ru)
        desc_stats[f.name] = (cov, len(en))
        desc_tot += len(en)
        desc_cov += cov

    return {
        "total_str": total_str,
        "covered_str": covered_str,
        "file_stats": file_stats,
        "missing_counter": missing_counter,
        "missing_files": missing_files,
        "desc_stats": desc_stats,
        "desc_tot": desc_tot,
        "desc_cov": desc_cov,
    }


def write_report(out_path: pathlib.Path, dyn, sta, label: str):
    bt = "`"
    lines = [f"# Отчёт о покрытии перевода DCSS ({label})", ""]

    if dyn:
        cov_pct = 100.0 * (dyn["total_lines"] - dyn["latin_lines"]) / max(1, dyn["total_lines"])
        lines += [
            "## 1. Динамический обход (console, 6 персонажей)",
            "",
            f"- Всего текстовых строк на экранах: **{dyn['total_lines']}**",
            f"- Строк с непереведённой латиницей: **{dyn['latin_lines']}**",
            f"- Покрытие экранов: **{cov_pct:.1f}%**",
            f"- Уникальных непереведённых строк: **{dyn['unique_lines']}**",
            "",
            "### По экранам",
            "| Экран | Всего строк | С латиницей | Покрытие |",
            "|---|---:|---:|---:|",
        ]
        for scr, st in sorted(dyn["screen_stats"].items(), key=lambda kv: -kv[1]["latin"]):
            pct = 100.0 * (st["total"] - st["latin"]) / max(1, st["total"])
            lines.append(f"| {bt}{scr}{bt} | {st['total']} | {st['latin']} | {pct:.1f}% |")
        lines += [
            "",
            "### Уникальные непереведённые строки (топ-80 по частоте)",
            "| Раз | Экраны | Строка |",
            "|---:|---|---|",
        ]
        top_dyn = sorted(dyn["findings"].items(), key=lambda kv: (-kv[1]["count"], kv[0]))[:80]
        for text, info in top_dyn:
            scrs = ", ".join(sorted(info["screens"])[:3])
            safe = text.replace("|", "\\|")
            lines.append(f"| {info['count']} | {bt}{scrs}{bt} | {bt}{safe}{bt} |")
        lines.append("")

    if sta:
        spct = 100.0 * sta["covered_str"] / max(1, sta["total_str"])
        dpct = 100.0 * sta["desc_cov"] / max(1, sta["desc_tot"])
        lines += [
            "## 2. Статический анализ исходников upstream",
            "",
            f"- Строковых литералов в вызовах вывода: **{sta['total_str']}**",
            f"- Покрыто каталогами ({bt}strings/*.txt{bt}): **{sta['covered_str']}** (**{spct:.1f}%**)",
            f"- Описания ({bt}dat/descript/*.txt{bt}): **{sta['desc_cov']} / {sta['desc_tot']}** (**{dpct:.1f}%**)",
            "",
            "### Покрытие dat/descript/*.txt",
            "| Файл | Переведено | Всего | Покрытие |",
            "|---|---:|---:|---:|",
        ]
        for fname, (c, t) in sorted(sta["desc_stats"].items()):
            lines.append(f"| {bt}{fname}{bt} | {c} | {t} | {100.0*c/max(1,t):.1f}% |")

        lines += [
            "",
            "### Топ-25 файлов C++ по числу непереведённых строк",
            "| Файл | Покрыто | Всего | Не переведено | Покрытие |",
            "|---|---:|---:|---:|---:|",
        ]
        worst_files = sorted(sta["file_stats"].items(), key=lambda kv: -(kv[1][1] - kv[1][0]))[:25]
        for fname, (c, t) in worst_files:
            lines.append(f"| {bt}{fname}{bt} | {c} | {t} | {t - c} | {100.0*c/max(1,t):.1f}% |")

        lines += [
            "",
            "### Топ-100 непереведённых литералов в C++ по частоте",
            "| Раз | Файлы | Строка |",
            "|---:|---|---|",
        ]
        for text, cnt in sta["missing_counter"].most_common(100):
            fls = ", ".join(sorted(sta["missing_files"][text])[:3])
            safe = text.replace("|", "\\|")
            lines.append(f"| {cnt} | {bt}{fls}{bt} | {bt}{safe}{bt} |")
        lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--crawl", type=pathlib.Path, help="путь к console-бинарнику crawl")
    ap.add_argument("--src", type=pathlib.Path, default=pathlib.Path("translations/ru"))
    ap.add_argument("--upstream", type=pathlib.Path, default=pathlib.Path("upstream"))
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--label", default="ru")
    args = ap.parse_args()

    dyn = run_dynamic_hunt(args.crawl) if args.crawl else None
    sta = run_static_hunt(args.upstream, args.src) if args.upstream.exists() else None
    write_report(args.out, dyn, sta, args.label)

    if dyn:
        cov_pct = 100.0 * (dyn["total_lines"] - dyn["latin_lines"]) / max(1, dyn["total_lines"])
        print(f"DYNAMIC ({args.label}): {dyn['total_lines'] - dyn['latin_lines']}/{dyn['total_lines']} lines ({cov_pct:.1f}%), unique_latin={dyn['unique_lines']}")
        for text, info in sorted(dyn["findings"].items(), key=lambda kv: (-kv[1]["count"], kv[0]))[:30]:
            print(f"  [{info['count']:2d}] {sorted(info['screens'])[0]:30s} | {text}")
    if sta:
        spct = 100.0 * sta["covered_str"] / max(1, sta["total_str"])
        dpct = 100.0 * sta["desc_cov"] / max(1, sta["desc_tot"])
        print(f"STATIC  ({args.label}): C++ {sta['covered_str']}/{sta['total_str']} ({spct:.1f}%), descript {sta['desc_cov']}/{sta['desc_tot']} ({dpct:.1f}%)")


if __name__ == "__main__":
    main()
