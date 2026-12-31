#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Сборка runtime-каталогов и оверлея данных.

  build_catalogs.py --src translations/ru --write      обновить translations/ru/strings
  build_catalogs.py --src translations/ru --check      упасть, если strings устарели
  build_catalogs.py --src translations/ru --out DAT    разложить в dat/ подготовленного дерева
"""
import argparse
import csv
import pathlib
import shutil
import sys

import po
import po_convert
import ru_decline
import textdb

NOUN_COLUMNS = ["en", "en_plural", "gender", "animacy", "decl", "category", "note"]
PART_COLUMNS = ["kind", "en", "ru", "note"]


def read_tsv(path, columns):
    with path.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
                if r and not r[0].startswith("#")]
    if not rows or rows[0] != columns:
        raise ValueError(f"{path}: заголовок должен быть {columns}")
    out = []
    for i, r in enumerate(rows[1:], 2):
        if len(r) > len(columns):
            raise ValueError(f"{path}: лишние колонки в записи {i}: {r}")
        out.append(dict(zip(columns, r + [""] * (len(columns) - len(r)))))
    return out


def expand_base_ref(decl, rows_by_key, gender):
    """@base::, хвост: формы базовой записи плюс хвост.

    Смена базового термина (например demonspawn) делается одной правкой
    базовой строки: производные записи подставляют её формы при сборке.
    Хвост склоняется по классу своего главного слова, не по роду базы.
    """
    body = decl[1:]
    base_key, sep, tail = body.partition("::")
    base_key = base_key.strip().lower()
    if not base_key or base_key not in rows_by_key:
        raise ru_decline.DeclError(f"нет базовой записи {base_key!r} для {decl!r}")
    base = rows_by_key[base_key]
    if base["decl"].startswith("@"):
        raise ru_decline.DeclError("ссылка на ссылку не поддерживается")
    if base["gender"] != gender:
        raise ru_decline.DeclError(
            f"род {gender!r} не совпадает с родом базы {base_key!r} ({base['gender']!r})")
    forms = ru_decline.decline(base["decl"], base["gender"], base["animacy"] == "anim")
    if not sep or not tail.strip():
        return forms
    tail = tail.strip()
    prefix = ""
    while tail and tail[0] in ",- ":
        prefix += tail[0]
        tail = tail[1:]
    tail = tail.strip()
    # род хвоста берём из класса главного слова
    tail_gender = "m"
    for tok in tail.split():
        word, _, cls = tok.partition(":")
        cls = cls.rstrip("!")
        if cls in ("m", "f", "f3", "n"):
            tail_gender = "f" if cls == "f3" else cls
    tail_forms = ru_decline.decline(tail, tail_gender, True)
    joined = []
    for a, b in zip(forms, tail_forms):
        if not a or a == "-" or not b or b == "-":
            joined.append(a or "-")
        else:
            joined.append(a + prefix + b)
    return joined


def noun_entries(rows):
    out, seen = [], set()
    rows_by_key = {r["en"].lower(): r for r in rows}
    for r in rows:
        key = r["en"].lower()
        if key in seen:
            raise ValueError(f"nouns.tsv: дубль {r['en']!r}")
        seen.add(key)
        if r["gender"] not in ("m", "f", "n", "pl", "you"):
            raise ValueError(f"nouns.tsv: род {r['gender']!r} у {r['en']!r}")
        if r["animacy"] not in ("anim", "inan"):
            raise ValueError(f"nouns.tsv: одушевлённость {r['animacy']!r} у {r['en']!r}")
        try:
            if r["decl"].startswith("@"):
                forms = expand_base_ref(r["decl"], rows_by_key, r["gender"])
            else:
                forms = ru_decline.decline(r["decl"], r["gender"], r["animacy"] == "anim")
        except ru_decline.DeclError as e:
            raise ValueError(f"nouns.tsv: {r['en']!r}: {e}") from e
        forms = [f or "-" for f in forms]
        lines = [f"{r['gender']} {r['animacy']}", "|".join(forms[:6]), "|".join(forms[6:])]
        plural = r["en_plural"] or ru_decline.english_plural(r["en"])
        if plural != "-":
            lines.append(f"plural: {plural}")
        out.append((r["en"], "\n".join(lines)))
    return out


def part_entries(rows):
    out = {"adj": [], "suffix": [], "note": []}
    for r in rows:
        kind, ru = r["kind"], r["ru"]
        if kind == "adj":
            word, _, cls = ru.partition(":")
            if ru.startswith("="):
                table = [row.split("|") for row in ru[1:].split(";")]
                if len(table) != 4 or any(len(x) != 6 for x in table):
                    raise ValueError(f"parts.tsv: {r['en']!r}: нужно 4 строки по 6 форм")
            elif cls == "a":
                table = ru_decline.adjective(word)
            elif cls == "p":
                table = ru_decline.possessive_adjective(word)
            elif cls == "0":
                table = [[word] * 6] * 4
            else:
                raise ValueError(f"parts.tsv: {r['en']!r}: класс прилагательного {cls!r}")
            out["adj"].append((r["en"], "\n".join("|".join(x) for x in table)))
        elif kind in ("suffix", "note"):
            out[kind].append((r["en"], ru))
        else:
            raise ValueError(f"parts.tsv: вид {kind!r}")
    return out


def build_strings(src):
    """{имя файла: содержимое} для dat/strings/ru."""
    gram = src / "grammar"
    note = ["Создано tools/build_catalogs.py, не править: источник в translations/ru/grammar"]
    files, index = {}, ["format 1"]
    entries = [e for p in sorted((src / "po").glob("*.po")) for e in po.load(p)]
    for name, text in po_convert.po_to_catalogs(entries).items():
        files[name] = text
        index.append(f"{name.split('-')[0]} {name}")
    files["nouns.txt"] = textdb.dump(noun_entries(read_tsv(gram / "nouns.tsv", NOUN_COLUMNS)), note)
    parts = part_entries(read_tsv(gram / "parts.tsv", PART_COLUMNS))
    files["adjectives.txt"] = textdb.dump(parts["adj"], note)
    files["suffixes.txt"] = textdb.dump(parts["suffix"], note)
    files["notes.txt"] = textdb.dump(parts["note"], note)
    index += ["nouns nouns.txt", "adjectives adjectives.txt", "suffixes suffixes.txt",
              "notes notes.txt"]
    files["index.txt"] = "\n".join(index) + "\n"
    return files


def write_dir(files, dst):
    dst.mkdir(parents=True, exist_ok=True)
    for old in dst.glob("*.txt"):
        if old.name not in files:
            old.unlink()
    for name, text in files.items():
        (dst / name).write_text(text, encoding="utf-8", newline="\n")


def apply_descript_replace(src, dat):
    """Точечные замены терминов в upstream ru-описаниях, без копии всего текста."""
    table = src / "descript-replace.tsv"
    if not table.is_file():
        return
    if not (dat / "descript" / "ru" / "species.txt").is_file():
        return
    lines = table.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "file	old	new":
        raise ValueError("descript-replace.tsv: заголовок должен быть file, old, new")
    for n, line in enumerate(lines[1:], 2):
        if not line or line.startswith("#"):
            continue
        parts = line.split("	")
        if len(parts) != 3:
            raise ValueError(f"descript-replace.tsv:{n}: нужно 3 колонки")
        name, old, new = parts
        path = dat / "descript" / "ru" / name
        if not path.is_file():
            raise ValueError(f"descript-replace.tsv:{n}: нет файла {name}")
        text = path.read_text(encoding="utf-8")
        if old not in text:
            raise ValueError(f"descript-replace.tsv:{n}: фрагмент не найден в {name}: {old!r}")
        path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def overlay(src, dat):
    """Описания и базы: наши файлы поверх upstream."""
    for sub in ("descript", "database"):
        for f in sorted((src / sub).glob("*.txt")) if (src / sub).is_dir() else []:
            (dat / sub / "ru").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, dat / sub / "ru" / f.name)
    help_dir = src / "help"
    if help_dir.is_dir():
        (dat / "strings" / "ru").mkdir(parents=True, exist_ok=True)
        for f in sorted(help_dir.glob("*.txt")):
            shutil.copyfile(f, dat / "strings" / "ru" / ("help-" + f.name))
    apply_descript_replace(src, dat)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", type=pathlib.Path, required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    g.add_argument("--out", type=pathlib.Path)
    args = ap.parse_args(argv)
    try:
        files = build_strings(args.src)
    except ValueError as e:
        print(f"ошибка: {e}", file=sys.stderr)
        return 1
    strings = args.src / "strings"
    if args.write:
        write_dir(files, strings)
    elif args.check:
        have = {p.name: p.read_text(encoding="utf-8") for p in strings.glob("*.txt")}
        if have != files:
            print("translations/ru/strings устарел: запустите build_catalogs.py --write",
                  file=sys.stderr)
            return 1
    else:
        write_dir(files, args.out / "strings" / "ru")
        overlay(args.src, args.out)
    print(f"каталогов: {len(files)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
