#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Полный статический инвентарь всех переводимых строк DCSS 0.35.0.

Использование:
  python3 tools/inventory.py --src translations/ru --upstream upstream
  python3 tools/inventory.py --src translations/ru --upstream upstream --out reports/inventory.md
  python3 tools/inventory.py --src translations/ru --upstream upstream --save-baseline tools/inventory_baseline.json
  python3 tools/inventory.py --src translations/ru --upstream upstream --check-baseline tools/inventory_baseline.json
"""
import argparse
import csv
import json
import pathlib
import re
import sys

import extract
import po
import textdb

CYR_RE = re.compile(r"[А-Яа-яЁё]")
LAT_RE = re.compile(r"[A-Za-z]{2,}")

# Строки, намеренно оставляемые на английском (аббревиатуры, технические метки).
INTENTIONAL_UI = {
    "AC", "AC:", "EV", "EV:", "SH", "SH:", "HP", "MP", "XL", "Str", "Int", "Dex",
    "rF", "rC", "rN", "rPois", "rElec", "rCorr", "sInv", "Will", "Stlth",
    "OK", "ID", "URL", "FPS", "SDL", "UTF-8", "ASCII", "Lua", "DCSS",
    "v0.35.0", "0.35.0", "*WIZARD*", "*EXPLORE*", "*WIZ*",
}

# Базы данных, которые несут технические/процедурные/именные генераторы или
# справочники, не обязательные к переводу (но всё равно учитываются отдельно).
LOW_PRIORITY_DB = {
    "database/randname.txt", "database/rand_wpn.txt", "database/rand_arm.txt",
    "database/rand_all.txt", "database/randbook.txt", "database/monname.txt",
    "database/godname.txt", "database/colourname.txt", "database/graffiti.txt",
    "database/gizmo.txt", "database/decorlines.txt", "database/wpnnoise.txt",
    "database/FAQ.txt", "database/help.txt",
}


def load_po_index(src: pathlib.Path):
    """Загружает все переведённые msgid и src-якоря из po/*.po."""
    done = {"messages": set(), "ui": set()}
    anchors = {"messages": set(), "ui": set()}
    all_keys = set()
    for fname in ("messages.po", "ui.po"):
        p = src / "po" / fname
        if not p.exists():
            continue
        dom = "messages" if fname == "messages.po" else "ui"
        for e in po.load(p):
            if e.obsolete or not e.msgid or not e.translated:
                continue
            done[dom].add(e.msgid)
            done[dom].add(e.msgid.lower())
            all_keys.add(e.msgid)
            all_keys.add(e.msgid.lower())
            for c in e.extracted:
                if c.startswith("src: "):
                    s = c[5:]
                    if s not in ("manual", "misslog"):
                        u = textdb.unescape(s).strip()
                        anchors[dom].add(u)
                        anchors[dom].add(u.lower())
    return done, anchors, all_keys


def load_tsv_keys(src: pathlib.Path):
    """Загружает английские ключи из nouns.tsv и parts.tsv."""
    nouns = set()
    parts = set()
    np = src / "grammar" / "nouns.tsv"
    if np.exists():
        with np.open(encoding="utf-8", newline="") as f:
            for row in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                if not row or row[0].startswith("#") or row[0] == "en":
                    continue
                if row[0].strip():
                    nouns.add(row[0].strip().lower())
                if len(row) > 1 and row[1].strip():
                    nouns.add(row[1].strip().lower())
    pp = src / "grammar" / "parts.tsv"
    if pp.exists():
        with pp.open(encoding="utf-8", newline="") as f:
            for row in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                if not row or row[0].startswith("#") or row[0] == "kind":
                    continue
                if len(row) >= 3 and row[1].strip() and row[2].strip():
                    parts.add((row[0].strip(), row[1].strip().lower()))
    return nouns, parts


def scan_textdb(src: pathlib.Path, upstream: pathlib.Path, sub: str):
    """Инвентарь dat/<sub:descript|database>/*.txt."""
    dat = upstream / "crawl-ref" / "source" / "dat" / sub
    out = {}
    for f in sorted(dat.glob("*.txt")):
        en_entries = dict((k.lower(), v) for k, v in textdb.parse(f.read_text(encoding="utf-8", errors="replace")))
        # Игнорируем пустые ключи-заголовки без тела
        en_real = {k: v for k, v in en_entries.items() if v.strip()}
        ours = src / sub / f.name
        theirs = dat / "ru" / f.name
        path = ours if ours.exists() else theirs
        ru_entries = {}
        if path.exists():
            ru_entries = dict((k.lower(), v) for k, v in textdb.parse(path.read_text(encoding="utf-8", errors="replace")))
        hit = 0
        missing = []
        for k, en_v in en_real.items():
            if k in ru_entries and ru_entries[k].strip():
                hit += 1
            else:
                missing.append(k)
        out[f"{sub}/{f.name}"] = {
            "hit": hit,
            "total": len(en_real),
            "source": "overlay" if ours.exists() else ("upstream_ru" if theirs.exists() else "none"),
            "missing_sample": missing[:15],
        }
    return out


def scan_tables(upstream: pathlib.Path, all_po_keys: set, nouns: set, parts: set):
    """Инвентарь таблиц C++: способности, заклинания, мутации, монстры, бренды."""
    src_dir = upstream / "crawl-ref" / "source"
    tables = {}

    # 1. ability.cc: названия способностей
    ab_text = (src_dir / "ability.cc").read_text(encoding="utf-8", errors="replace")
    ab_names = []
    for m in re.finditer(r'\{\s*ABIL_[A-Z0-9_]+\s*,\s*"([^"]+)"', ab_text):
        name = m.group(1).strip()
        if name and name != "No ability":
            ab_names.append(name)
    ab_names = sorted(set(ab_names))
    ab_hit = [n for n in ab_names if n in all_po_keys or n.lower() in all_po_keys or n.lower() in nouns]
    ab_miss = [n for n in ab_names if n not in ab_hit]
    tables["tables/abilities"] = {"hit": len(ab_hit), "total": len(ab_names), "missing_sample": ab_miss[:20]}

    # 2. spl-data.h: названия заклинаний
    sp_text = (src_dir / "spl-data.h").read_text(encoding="utf-8", errors="replace")
    sp_names = sorted(set(re.findall(r'SPELL_[A-Z0-9_]+\s*,\s*"([^"]+)"', sp_text)))
    sp_hit = [n for n in sp_names if n in all_po_keys or n.lower() in all_po_keys or n.lower() in nouns]
    sp_miss = [n for n in sp_names if n not in sp_hit]
    tables["tables/spells"] = {"hit": len(sp_hit), "total": len(sp_names), "missing_sample": sp_miss[:20]}

    # 3. dat/mons/*.yaml: имена монстров
    mon_names = []
    for mf in sorted((src_dir / "dat" / "mons").glob("*.yaml")):
        if mf.name.startswith("TEST"):
            continue
        mt = mf.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'^name:\s*"([^"]+)"', mt, re.M)
        if m:
            n = m.group(1).strip()
            if n and not n.startswith("program bug") and "dummy" not in n.lower() and LAT_RE.search(n):
                mon_names.append(n)
    mon_names = sorted(set(mon_names))
    mon_hit = [n for n in mon_names if n.lower() in nouns or n in all_po_keys or n.lower() in all_po_keys]
    mon_miss = [n for n in mon_names if n not in mon_hit]
    tables["tables/monsters"] = {"hit": len(mon_hit), "total": len(mon_names), "missing_sample": mon_miss[:20]}

    # 4. mutation-data.h: тексты мутаций (описания в экране A)
    mut_text = (src_dir / "mutation-data.h").read_text(encoding="utf-8", errors="replace")
    mut_descs = []
    for m in re.finditer(r'\{\s*"([^"]{8,})"', mut_text):
        s = m.group(1).strip()
        if LAT_RE.search(s) and " " in s:
            mut_descs.append(s)
    mut_descs = sorted(set(mut_descs))
    mut_hit = [n for n in mut_descs if n in all_po_keys or n.lower() in all_po_keys]
    mut_miss = [n for n in mut_descs if n not in mut_hit]
    tables["tables/mutations_ui"] = {"hit": len(mut_hit), "total": len(mut_descs), "missing_sample": mut_miss[:20]}

    # 5. Бренды оружия и брони (ego_type_string / weapon_brand_name)
    in_text = (src_dir / "item-name.cc").read_text(encoding="utf-8", errors="replace")
    brands = set()
    for fn in ("weapon_brand_name", "ego_type_string"):
        idx = in_text.find(fn)
        if idx >= 0:
            chunk = in_text[idx:idx + 6000]
            for s in re.findall(r'return\s+"([^"]+)"', chunk):
                s = s.strip()
                if s and LAT_RE.search(s) and "buggy" not in s:
                    brands.add(s)
    brands = sorted(brands)
    part_vals = {v for _, v in parts}
    br_hit = [b for b in brands if b.lower() in part_vals or b in all_po_keys or b.lower() in all_po_keys or f"({b.lower()})" in part_vals]
    br_miss = [b for b in brands if b not in br_hit]
    tables["tables/brands_egos"] = {"hit": len(br_hit), "total": len(brands), "missing_sample": br_miss[:20]}

    return tables


def scan_cpp_strings(upstream: pathlib.Path, done: dict, anchors: dict):
    """Инвентарь C++ литералов вывода по доменам и файлам."""
    records = extract.extract_tree(upstream)
    by_dom = {"messages": {"hit": 0, "total": 0, "intentional": 0},
              "ui": {"hit": 0, "total": 0, "intentional": 0}}
    by_file = {}
    seen = set()
    for dom, raw, key, ref in records:
        if (dom, key) in seen:
            continue
        seen.add((dom, key))
        fname = ref.split(":")[0].split("/")[-1]
        st = by_file.setdefault(fname, {"hit": 0, "total": 0, "intentional": 0, "miss": []})
        if key in INTENTIONAL_UI:
            by_dom[dom]["intentional"] += 1
            st["intentional"] += 1
            continue
        by_dom[dom]["total"] += 1
        st["total"] += 1
        ok = (key in done[dom] or key.lower() in done[dom]
              or raw.strip() in anchors[dom] or raw.strip().lower() in anchors[dom])
        if ok:
            by_dom[dom]["hit"] += 1
            st["hit"] += 1
        else:
            if len(st["miss"]) < 10:
                st["miss"].append(key)
    return by_dom, by_file


def pct(hit, total):
    return round(100.0 * hit / total, 1) if total else 100.0


def build_report(src: pathlib.Path, upstream: pathlib.Path):
    done, anchors, all_po = load_po_index(src)
    nouns, parts = load_tsv_keys(src)
    descript = scan_textdb(src, upstream, "descript")
    database = scan_textdb(src, upstream, "database")
    tables = scan_tables(upstream, all_po, nouns, parts)
    cpp_dom, cpp_files = scan_cpp_strings(upstream, done, anchors)

    desc_hit = sum(v["hit"] for v in descript.values())
    desc_tot = sum(v["total"] for v in descript.values())
    db_core = {k: v for k, v in database.items() if k not in LOW_PRIORITY_DB}
    db_hit = sum(v["hit"] for v in db_core.values())
    db_tot = sum(v["total"] for v in db_core.values())
    db_all_hit = sum(v["hit"] for v in database.values())
    db_all_tot = sum(v["total"] for v in database.values())

    summary = {
        "descript_all": {"hit": desc_hit, "total": desc_tot, "pct": pct(desc_hit, desc_tot)},
        "database_core": {"hit": db_hit, "total": db_tot, "pct": pct(db_hit, db_tot)},
        "database_all": {"hit": db_all_hit, "total": db_all_tot, "pct": pct(db_all_hit, db_all_tot)},
        "cpp_messages": {**cpp_dom["messages"], "pct": pct(cpp_dom["messages"]["hit"], cpp_dom["messages"]["total"])},
        "cpp_ui": {**cpp_dom["ui"], "pct": pct(cpp_dom["ui"]["hit"], cpp_dom["ui"]["total"])},
    }
    for k, v in tables.items():
        summary[k] = {"hit": v["hit"], "total": v["total"], "pct": pct(v["hit"], v["total"])}

    return {
        "summary": summary,
        "descript": descript,
        "database": database,
        "tables": tables,
        "cpp_files": cpp_files,
    }


def format_markdown(rep):
    lines = ["# Полный инвентарь перевода DCSS 0.35.0", ""]
    lines.append("## Сводка по классам")
    lines.append("")
    lines.append("| Класс | Переведено | Всего | % |")
    lines.append("|---|---:|---:|---:|")
    for k, v in rep["summary"].items():
        lines.append(f"| {k} | {v['hit']} | {v['total']} | {v['pct']}% |")

    lines.append("")
    lines.append("## dat/descript/*.txt")
    lines.append("")
    lines.append("| Файл | Переведено | Всего | % | Источник |")
    lines.append("|---|---:|---:|---:|---|")
    for k, v in sorted(rep["descript"].items(), key=lambda kv: kv[1]["total"] - kv[1]["hit"], reverse=True):
        lines.append(f"| {k} | {v['hit']} | {v['total']} | {pct(v['hit'], v['total'])}% | {v['source']} |")

    lines.append("")
    lines.append("## dat/database/*.txt")
    lines.append("")
    lines.append("| Файл | Переведено | Всего | % | Источник |")
    lines.append("|---|---:|---:|---:|---|")
    for k, v in sorted(rep["database"].items(), key=lambda kv: kv[1]["total"] - kv[1]["hit"], reverse=True):
        lines.append(f"| {k} | {v['hit']} | {v['total']} | {pct(v['hit'], v['total'])}% | {v['source']} |")

    lines.append("")
    lines.append("## Топ-25 файлов C++ по числу непереведённых литералов")
    lines.append("")
    lines.append("| Файл | Переведено | Всего | Осталось | % |")
    lines.append("|---|---:|---:|---:|---:|")
    top_cpp = sorted(rep["cpp_files"].items(), key=lambda kv: kv[1]["total"] - kv[1]["hit"], reverse=True)[:25]
    for fname, v in top_cpp:
        rem = v["total"] - v["hit"]
        lines.append(f"| {fname} | {v['hit']} | {v['total']} | {rem} | {pct(v['hit'], v['total'])}% |")

    return "\n".join(lines) + "\n"


def check_baseline(rep, baseline_path: pathlib.Path):
    base = json.loads(baseline_path.read_text(encoding="utf-8"))
    errs = []
    for k, bv in base.get("summary", {}).items():
        cv = rep["summary"].get(k)
        if cv is None:
            continue
        if cv["hit"] < bv["hit"]:
            errs.append(f"регрессия покрытия {k}: было {bv['hit']}/{bv['total']} ({bv['pct']}%), стало {cv['hit']}/{cv['total']} ({cv['pct']}%)")
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--src", type=pathlib.Path, required=True)
    ap.add_argument("--upstream", type=pathlib.Path, required=True)
    ap.add_argument("--out", type=pathlib.Path)
    ap.add_argument("--save-baseline", type=pathlib.Path)
    ap.add_argument("--check-baseline", type=pathlib.Path)
    a = ap.parse_args(argv)

    rep = build_report(a.src, a.upstream)
    md = format_markdown(rep)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(md, encoding="utf-8")
    else:
        print(md)

    if a.save_baseline:
        slim = {
            "summary": rep["summary"],
            "descript": {k: {"hit": v["hit"], "total": v["total"]} for k, v in rep["descript"].items()},
            "database": {k: {"hit": v["hit"], "total": v["total"]} for k, v in rep["database"].items()},
        }
        a.save_baseline.write_text(json.dumps(slim, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"baseline сохранён: {a.save_baseline}", file=sys.stderr)

    if a.check_baseline:
        errs = check_baseline(rep, a.check_baseline)
        for e in errs:
            print("ОШИБКА:", e, file=sys.stderr)
        if errs:
            return 1
        print("inventory baseline: OK (без регрессий)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
