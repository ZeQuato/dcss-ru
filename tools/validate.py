#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Проверка переводов. Код выхода 1 при любой ошибке.

  validate.py --src translations/ru [--upstream upstream]
"""
import argparse
import collections
import pathlib
import re
import sys

import build_catalogs
import extract
import po
import textdb

TAG = re.compile(r"(?<!<)</?[A-Za-z][A-Za-z0-9:_-]*>")
FORMS = {"": 0, "raw": 0, "tr": 0, "nom": 0, "gen": 0, "dat": 0, "acc": 0, "ins": 0,
         "loc": 0, "past": 4, "adj": 4, "plur": 3, "verb": 2}
FORMAL = re.compile(r"\b(вы|вас|вам|вами|ваш\w*)\b", re.I)
# "ты убил", "ты выпила": прошедшее время с родом игрока.
GENDERED = re.compile(r"\bты\s+(?:не\s+)?\w+(?:л|ла|ло)(?:ся|сь)?\b", re.I)


class TemplateError(ValueError):
    pass


def parse_template(s):
    """[(номер захвата, модификатор, [формы])]; тот же синтаксис, что в движке."""
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c in "{}" and s[i + 1:i + 2] == c:
            i += 2
        elif c == "}":
            raise TemplateError("лишняя }")
        elif c == "{":
            end = s.find("}", i)
            if end < 0:
                raise TemplateError("не закрыта {")
            index, _, rest = s[i + 1:end].partition(":")
            if not re.fullmatch(r"[0-9]", index):
                raise TemplateError(f"захват должен быть {{0}}..{{9}}: {s[i:end + 1]}")
            mod, colon, forms = rest.partition(":")
            out.append((int(index), mod, forms.split("|") if colon else []))
            i = end + 1
        else:
            i += 1
    return out


def check_entry(e):
    """Ошибки одной записи PO."""
    errs = []
    try:
        key = parse_template(e.msgid)
    except TemplateError as x:
        return [f"ключ: {x}"]
    if any(m not in ("", "num") for _, m, _ in key):
        errs.append("в ключе допустимы только {N} и {N:num}")
    if e.msgid != e.msgid.strip():
        errs.append("пробелы по краям ключа движок отрезает сам")
    if extract.peel_tags(e.msgid) != e.msgid.strip():
        errs.append("крайние теги цвета в ключе движок отрезает сам")
    if "}{" in e.msgid.replace("{{", "").replace("}}", ""):
        errs.append("захваты в ключе стоят вплотную")
    if not e.translated:
        return errs
    try:
        value = parse_template(e.msgstr)
    except TemplateError as x:
        return errs + [f"перевод: {x}"]
    for n, mod, forms in value:
        if mod not in FORMS:
            errs.append(f"неизвестный модификатор {mod!r}")
        elif len(forms) != FORMS[mod]:
            errs.append(f"{mod}: нужно форм {FORMS[mod]}, дано {len(forms)}")
    lost = {n for n, _, _ in key} ^ {n for n, _, _ in value}
    if lost:
        errs.append(f"захваты не совпадают: {sorted(lost)}")
    a, b = (collections.Counter(TAG.findall(s)) for s in (e.msgid, e.msgstr))
    if a != b:
        errs.append(f"теги не совпадают: {dict(a)} и {dict(b)}")
    if FORMAL.search(e.msgstr):
        errs.append("обращение на вы, нужно на ты")
    if GENDERED.search(e.msgstr):
        errs.append("прошедшее время с родом игрока")
    if e.msgctxt == "ui/status" and len(e.msgstr) > len(e.msgid):
        errs.append("подпись панели шире оригинала, движок покажет английский")
    return errs


def check_po(entries, name):
    errs, seen = [], {}
    for e in entries:
        if e.obsolete:
            continue
        where = f"{name}: {e.msgid!r}"
        if not re.fullmatch(r"(messages|ui)/[a-z0-9-]+", e.msgctxt):
            errs.append(f"{where}: неверный msgctxt {e.msgctxt!r}")
        k = (e.msgctxt.partition("/")[0], e.msgid)
        if k in seen:
            errs.append(f"{where}: дубль ключа ({seen[k]} и {e.msgctxt})")
        seen[k] = e.msgctxt
        errs += [f"{where}: {x}" for x in check_entry(e)]
    return errs


def check_encoding(path):
    raw = path.read_bytes()
    errs = []
    if raw.startswith(b"\xef\xbb\xbf"):
        errs.append(f"{path.name}: BOM")
    if b"\r" in raw:
        errs.append(f"{path.name}: переводы строк CRLF")
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as x:
        errs.append(f"{path.name}: не UTF-8: {x}")
    return errs


def check_textdb(name, text, english):
    """Наш файл описаний против английских ключей того же файла (или None)."""
    errs, seen = [], set()
    for key, body in textdb.parse(text):
        k = key.lower()
        if k in seen:
            errs.append(f"{name}: дубль ключа {key!r}")
        seen.add(k)
        if english is not None and k not in english:
            errs.append(f"{name}: ключа {key!r} нет в английской версии")
        if body.count("{{") != body.count("}}"):
            errs.append(f"{name}: {key!r}: не закрыт блок Lua")
        if not body.strip():
            errs.append(f"{name}: {key!r}: пустой перевод")
    return errs


def validate(src, upstream=None):
    errs = []
    for f in sorted(src.rglob("*")):
        if f.suffix in (".txt", ".tsv", ".po"):
            errs += check_encoding(f)
    if errs:
        return errs
    for f in sorted((src / "po").glob("*.po")):
        errs += check_po(po.load(f), f.name)
    try:
        want = build_catalogs.build_strings(src)
        have = {p.name: p.read_text(encoding="utf-8") for p in (src / "strings").glob("*.txt")}
        if want != have:
            errs.append("strings/ устарел: build_catalogs.py --write")
    except ValueError as x:
        errs.append(str(x))
    english = extract.textdb_keys(upstream) if upstream else None
    for sub in ("descript", "database"):
        for f in sorted((src / sub).glob("*.txt")):
            name = f"{sub}/{f.name}"
            errs += check_textdb(name, f.read_text(encoding="utf-8"),
                                 english.get(name, {}) if english is not None else None)
    # TODO(team): теги <w>, <input> и алиасы <key> в описаниях сверять с
    # английским телом; термины сверять с glossary/glossary.tsv.
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", type=pathlib.Path, required=True)
    ap.add_argument("--upstream", type=pathlib.Path)
    a = ap.parse_args(argv)
    errs = validate(a.src, a.upstream)
    for e in errs:
        print("ошибка:", e, file=sys.stderr)
    print(f"ошибок: {len(errs)}")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
