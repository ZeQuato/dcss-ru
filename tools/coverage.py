#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Отчёт покрытия.

  coverage.py --src translations/ru --upstream upstream --out reports/coverage.md

Строка кода считается покрытой, если есть перевод с тем же ключом либо
шаблон, у которого в "#. src:" указан этот литерал.
"""
import argparse
import pathlib
import sys

import extract
import po
import textdb


def anchor(entry):
    """Исходный литерал из '#. src:', None для manual и misslog."""
    for c in entry.extracted:
        if c.startswith("src: "):
            s = c[5:]
            return None if s in ("manual", "misslog") else textdb.unescape(s)
    return None


def string_coverage(entries, records):
    """{домен: (покрыто, всего)}"""
    done, anchors = set(), set()
    for e in entries:
        if e.translated:
            d = e.msgctxt.partition("/")[0]
            done.add((d, e.msgid))
            # Комментарии PO не хранят пробелы по краям.
            anchors.add((d, (anchor(e) or "").strip()))
    out = {}
    for d in ("messages", "ui"):
        keys = {(k, raw.strip()) for dom, raw, k, _ in records if dom == d}
        hit = sum((d, k) in done or (d, raw) in anchors for k, raw in keys)
        out[d] = (hit, len(keys))
    return out


def textdb_coverage(src, upstream):
    """{файл: (переведено, всего)}: наш оверлей поверх upstream ru."""
    dat, out = upstream / "crawl-ref" / "source" / "dat", {}
    for name, english in extract.textdb_keys(upstream).items():
        sub, _, fname = name.partition("/")
        ours, theirs = src / sub / fname, dat / sub / "ru" / fname
        path = ours if ours.exists() else theirs
        have = ({k.lower() for k, _ in textdb.parse(path.read_text(encoding="utf-8"))}
                if path.exists() else set())
        out[name] = (len(have & set(english)), len(english))
    return out


def ratio(pairs):
    hit, total = (sum(x) for x in zip(*pairs)) if pairs else (0, 0)
    return round(hit / total, 4) if total else 0.0


def report(strings, db):
    lines = ["# Покрытие перевода", "", "| Раздел | Переведено | Всего | % |", "|---|---|---|---|"]
    for name, (hit, total) in list(strings.items()) + list(db.items()):
        lines.append(f"| {name} | {hit} | {total} | {100 * hit / total if total else 0:.1f} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", type=pathlib.Path, required=True)
    ap.add_argument("--upstream", type=pathlib.Path, required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    a = ap.parse_args(argv)
    entries = [e for f in sorted((a.src / "po").glob("*.po")) for e in po.load(f)]
    strings = string_coverage(entries, extract.extract_tree(a.upstream))
    db = textdb_coverage(a.src, a.upstream)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(report(strings, db), encoding="utf-8")
    desc = ratio([v for k, v in db.items() if k.startswith("descript/")])
    print(f"messages {ratio([strings['messages']])}, ui {ratio([strings['ui']])}, descript {desc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
