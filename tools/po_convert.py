#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Конвертация PO <-> TextDB и приём лога непереведённых строк.

  po_convert.py po2textdb messages.po --out-dir DIR
  po_convert.py textdb2po messages-combat.txt --context messages/combat -o x.po
  po_convert.py misslog2po miss.log --po-dir translations/ru/po
"""
import argparse
import pathlib
import sys

import po
import textdb

GENERATED = "Создано tools/build_catalogs.py, не править: источник в translations/ru/po"


def catalog_name(context):
    """messages/combat -> messages-combat.txt"""
    domain, _, part = context.partition("/")
    if domain not in ("messages", "ui") or not part:
        raise ValueError(f"msgctxt должен быть messages/<часть> или ui/<часть>: {context!r}")
    return f"{domain}-{part}.txt"


def po_to_catalogs(entries):
    """{имя файла: текст}. Fuzzy, пустые и устаревшие записи не попадают."""
    groups = {}
    for e in entries:
        name = catalog_name(e.msgctxt)
        groups.setdefault(name, [])
        if e.translated:
            groups[name].append((e.msgid, e.msgstr))
    return {n: textdb.dump_strings(v, [GENERATED]) for n, v in sorted(groups.items())}


def catalog_to_po(text, context):
    return [po.PoEntry(msgid=textdb.unescape(k), msgstr=textdb.unescape(v), msgctxt=context)
            for k, v in textdb.parse(text)]


def merge_misslog(text, existing):
    """Новые записи PO из лога DCSS_RU_LOG: {домен: [PoEntry]}."""
    known = {(e.msgctxt.partition("/")[0], e.msgid) for e in existing}
    new = {"messages": [], "ui": []}
    for line in text.splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3 or parts[0] not in ("message", "ui"):
            continue
        domain = "messages" if parts[0] == "message" else "ui"
        if parts[1] != "nokey":
            continue  # ключ уже есть: чинить надо словарь форм или ширину
        key = textdb.unescape(parts[2]).replace("{", "{{").replace("}", "}}")
        if (domain, key) in known:
            continue
        known.add((domain, key))
        new[domain].append(po.PoEntry(msgid=key, msgctxt=f"{domain}/inbox",
                                      extracted=["src: misslog"]))
    return new


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("po2textdb")
    a.add_argument("po", type=pathlib.Path, nargs="+")
    a.add_argument("--out-dir", type=pathlib.Path, required=True)
    b = sub.add_parser("textdb2po")
    b.add_argument("textdb", type=pathlib.Path)
    b.add_argument("--context", required=True)
    b.add_argument("-o", type=pathlib.Path, required=True)
    c = sub.add_parser("misslog2po")
    c.add_argument("log", type=pathlib.Path)
    c.add_argument("--po-dir", type=pathlib.Path, required=True)
    args = ap.parse_args(argv)

    if args.cmd == "po2textdb":
        entries = [e for p in args.po for e in po.load(p)]
        args.out_dir.mkdir(parents=True, exist_ok=True)
        for name, text in po_to_catalogs(entries).items():
            (args.out_dir / name).write_text(text, encoding="utf-8", newline="\n")
    elif args.cmd == "textdb2po":
        po.save(args.o, catalog_to_po(args.textdb.read_text(encoding="utf-8"), args.context))
    else:
        files = {d: args.po_dir / f"{d}.po" for d in ("messages", "ui")}
        old = {d: po.load(p) if p.exists() else [] for d, p in files.items()}
        new = merge_misslog(args.log.read_text(encoding="utf-8"), old["messages"] + old["ui"])
        for d, p in files.items():
            if new[d]:
                po.save(p, old[d] + new[d])
            print(f"{d}: добавлено {len(new[d])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
