#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Сверяет имена монстров и базовых предметов DCSS с grammar/nouns.tsv.

Использование:
    python3 tools/import_nouns.py --upstream upstream --src translations/ru [--missing]
"""
import argparse
import glob
import os
import pathlib
import re
import sys

try:
    import yaml
except ImportError:
    yaml = None


def load_nouns(path):
    keys = set()
    for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#") or line.startswith("en\t"):
            continue
        keys.add(line.split("\t")[0].strip().lower())
    return keys


def extract_monsters(upstream):
    mons_dir = pathlib.Path(upstream) / "crawl-ref/source/dat/mons"
    out = []
    for f in sorted(mons_dir.glob("*.yaml")):
        text = f.read_text(encoding="utf-8")
        if yaml is not None:
            d = yaml.safe_load(text) or {}
            name = str(d.get("name", "")).strip()
        else:
            m = re.search(r"^name:\s*(.+)$", text, re.M)
            name = m.group(1).strip().strip('"' + "'") if m else ""
        if not name or name.startswith(("dummy", "test ")) or name in ("player", "program bug"):
            continue
        out.append(name)
    return sorted(set(out), key=str.lower)


def extract_base_items(upstream):
    """Базовые предметы без суффиксов 'of ...' и без артефактов из dat/descript/items.txt."""
    p = pathlib.Path(upstream) / "crawl-ref/source/dat/descript/items.txt"
    out = []
    for b in p.read_text(encoding="utf-8").split("%%%%"):
        lines = [l for l in b.strip().splitlines() if not l.startswith("#")]
        if not lines:
            continue
        key = lines[0].strip()
        if not key or key.startswith("__") or " of " in key:
            continue
        out.append(key)
    return sorted(set(out), key=str.lower)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--upstream", required=True)
    ap.add_argument("--src", required=True)
    ap.add_argument("--missing", action="store_true")
    a = ap.parse_args()

    known = load_nouns(pathlib.Path(a.src) / "grammar/nouns.tsv")
    mons = extract_monsters(a.upstream)
    items = extract_base_items(a.upstream)

    m_hit = [x for x in mons if x.lower() in known]
    i_hit = [x for x in items if x.lower() in known]
    print(f"nouns.tsv: {len(known)} записей")
    print(f"монстры:   {len(m_hit)}/{len(mons)} ({100*len(m_hit)/max(1,len(mons)):.1f}%)")
    print(f"предметы:  {len(i_hit)}/{len(items)} ({100*len(i_hit)/max(1,len(items)):.1f}%)")
    if a.missing:
        print("\n--- Пропущенные базовые предметы ---")
        for x in items:
            if x.lower() not in known:
                print(" ", x)
        print("\n--- Пропущенные монстры (первые 50) ---")
        miss_m = [x for x in mons if x.lower() not in known]
        for x in miss_m[:50]:
            print(" ", x)
    return 0


if __name__ == "__main__":
    sys.exit(main())
