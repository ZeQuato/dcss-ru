#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Извлечь английские строки из исходников crawl.

  extract.py --upstream upstream --out reference/en

Пишет strings.pot (литералы C++) и textdb.json (ключи и хэши описаний).
Эвристика, а не разбор C++: строки, собранные из кусков, дают ключи, которые
в игре не встретятся. Для них шаблоны пишутся вручную по логу DCSS_RU_LOG.
"""
import argparse
import hashlib
import json
import pathlib
import re
import sys

import po
import textdb

# функция -> (домен, printf-формат ли это, префикс)
CALLS = {
    "mpr": ("messages", False, ""), "mprf": ("messages", True, ""),
    "mpr_nojoin": ("messages", False, ""), "mprf_nojoin": ("messages", True, ""),
    "simple_monster_message": ("messages", False, "%s"),
    "simple_god_message": ("messages", False, "%s"),
    "cprintf": ("ui", True, ""), "CPRINTF": ("ui", True, ""),
    "set_text": ("ui", False, ""), "add_text": ("ui", False, ""),
    "set_title": ("ui", False, ""), "set_more": ("ui", False, ""),
    "parse_string": ("ui", False, ""), "hook_caption": ("ui", False, ""),
    "MenuEntry": ("ui", False, ""),
}
CALL_RE = re.compile(r"\b(" + "|".join(CALLS) + r")\s*\(")
LITERAL = re.compile(r'"((?:[^"\\]|\\.)*)"')
FORMAT = re.compile(r"%(?:%|[-+ #0]*(?:\*|\d+)?(?:\.(?:\*|\d+))?(?:hh|h|ll|l|z)?([a-zA-Z]))")
SKIP = re.compile(r"^(dbg-|wiz-|test/|catch2|contrib/|rltiles/|util/|android-project/)")


def strip_comments(text):
    """Комментарии -> пробелы, переводы строк на месте."""
    pat = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|//[^\n]*|/\*.*?\*/', re.S)
    return pat.sub(lambda m: m[0] if m[0][0] in "\"'" else re.sub(r"[^\n]", " ", m[0]), text)


def split_args(text, start):
    """Аргументы вызова от позиции после '('. None, если скобки не закрыты."""
    args, depth, cur, i = [], 0, start, start
    while i < len(text):
        c = text[i]
        if c in "\"'":
            m = re.compile(r'%s(?:[^%s\\]|\\.)*%s' % (c, c, c), re.S).match(text, i)
            if not m:
                return None
            i = m.end()
            continue
        if c in "([{":
            depth += 1
        elif c in ")]}":
            if depth == 0:
                return args + [text[cur:i]]
            depth -= 1
        elif c == "," and depth == 0:
            args.append(text[cur:i])
            cur = i + 1
        i += 1
    return None


C_ESC = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "'": "'", "?": "?"}


def literals(arg):
    """Группы соседних литералов: "a" "b" -> ab; "a" : "b" -> a, b."""
    out, last_end = [], None
    for m in LITERAL.finditer(arg):
        s = re.sub(r"\\(.)", lambda e: C_ESC.get(e[1], e[0]), m[1], flags=re.S)
        if out and not arg[last_end:m.start()].strip():
            out[-1] += s
        else:
            out.append(s)
        last_end = m.end()
    return out


def format_to_key(fmt, is_printf=True):
    """'You hit %s for %d%%' -> 'You hit {0} for {1:num}%'."""
    out, pos, n = [], 0, 0
    brace = lambda s: s.replace("{", "{{").replace("}", "}}")
    if not is_printf:
        return brace(fmt)
    for m in FORMAT.finditer(fmt):
        out.append(brace(fmt[pos:m.start()]))
        if m[0].endswith("%"):
            out.append("%")
        else:
            out.append("{%d%s}" % (n, ":num" if m[1] in "diu" else ""))
            n += 1
        pos = m.end()
    out.append(brace(fmt[pos:]))
    return "".join(out)


def peel_tags(key):
    """Движок отрезает крайние теги сам, поэтому в ключах их быть не должно."""
    return re.sub(r"^(?:</?[A-Za-z][\w:-]*>)+|(?<!<)(?:</?[A-Za-z][\w:-]*>)+$", "", key).strip()


def usable_key(key):
    captures = re.findall(r"\{\d[^}]*\}", key.replace("{{", "").replace("}}", ""))
    return (re.search(r"[A-Za-z]{2}", re.sub(r"\{\d[^}]*\}|<[^>]*>", "", key)) is not None
            and "}{" not in key and len(captures) <= 10)


def extract_source(text, name):
    """[(домен, исходный литерал, ключ, 'путь:строка')]"""
    text = strip_comments(text)
    out = []
    for m in CALL_RE.finditer(text):
        domain, is_printf, prefix = CALLS[m[1]]
        args = split_args(text, m.end())
        for arg in args or []:
            found = literals(arg)
            if not found:
                continue
            line = text.count("\n", 0, m.start()) + 1
            for raw in found:
                key = format_to_key(prefix + (raw if is_printf else raw.replace("%", "%%"))
                                    if prefix else raw, is_printf or bool(prefix))
                key = peel_tags(key.strip())
                if usable_key(key):
                    out.append((domain, raw, key, f"crawl-ref/source/{name}:{line}"))
            break  # только первый аргумент с литералом
    return out


def extract_tree(upstream):
    src = upstream / "crawl-ref" / "source"
    out = []
    for f in sorted(src.glob("*.cc")):
        if not SKIP.match(f.name):
            out += extract_source(f.read_text(encoding="utf-8", errors="replace"), f.name)
    return out


def textdb_keys(upstream):
    """{'descript/items.txt': {ключ: хэш тела}} для английских баз."""
    dat, out = upstream / "crawl-ref" / "source" / "dat", {}
    for sub in ("descript", "database"):
        for f in sorted((dat / sub).glob("*.txt")):
            out[f"{sub}/{f.name}"] = {
                k.lower(): hashlib.sha1(v.encode()).hexdigest()[:12]
                for k, v in textdb.parse(f.read_text(encoding="utf-8"))}
    return out


def to_pot(records):
    merged = {}
    for domain, raw, key, ref in records:
        e = merged.setdefault((domain, key), po.PoEntry(
            msgid=key, msgctxt=f"{domain}/inbox", extracted=["src: " + textdb.escape(raw)]))
        if ref not in e.references:
            e.references.append(ref)
    return [merged[k] for k in sorted(merged)]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--upstream", type=pathlib.Path, required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    a = ap.parse_args(argv)
    if not (a.upstream / "crawl-ref" / "source").is_dir():
        print("ошибка: нет crawl-ref/source, запустите scripts/fetch-upstream.sh", file=sys.stderr)
        return 1
    pot = to_pot(extract_tree(a.upstream))
    po.save(a.out / "strings.pot", pot)
    keys = textdb_keys(a.upstream)
    (a.out / "textdb.json").write_text(json.dumps(keys, indent=1, sort_keys=True) + "\n",
                                       encoding="utf-8")
    for d in ("messages", "ui"):
        print(f"{d}: {sum(e.msgctxt.startswith(d) for e in pot)} ключей")
    print(f"textdb: {sum(map(len, keys.values()))} ключей")
    return 0


if __name__ == "__main__":
    sys.exit(main())
