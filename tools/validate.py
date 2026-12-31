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



def _adj_nom_gender(word):
    """Род прилагательного по окончанию именительного падежа, иначе None."""
    w = word.lower().strip(".,;:!?«»")
    if len(w) < 4:
        return None
    if w.endswith(("ая", "яя")):
        return "f"
    if w.endswith(("ое", "ее")):
        return "n"
    if w.endswith(("ый", "ий", "ой")):
        return "m"
    return None


def check_noun_gender(src):
    """Явные 12 форм: прилагательные в им. ед. согласованы с родом записи.

    Ловит смесь родов вроде «кровавый святая», «теневая демон»,
    «соляная столп», «ходячий ледяная фолиант». Для краткой записи
    сверяет класс главного слова (:m/:f/:f3/:n) с колонкой gender.
    """
    import ru_decline
    errs = []
    try:
        rows = build_catalogs.read_tsv(src / "grammar" / "nouns.tsv",
                                       build_catalogs.NOUN_COLUMNS)
    except (OSError, ValueError) as e:
        return [str(e)]
    by = {r["en"].lower(): r for r in rows}
    for r in rows:
        decl = r["decl"]
        gender = r["gender"]
        if gender not in ("m", "f", "n"):
            continue
        if not decl.startswith("=") and not decl.startswith("@"):
            heads = []
            for tok in decl.split():
                _, _, cls = tok.partition(":")
                cls = cls.rstrip("!")
                if cls and cls not in ("a", "p"):
                    heads.append(cls)
            if len(heads) == 1:
                cls = "f" if heads[0] == "f3" else heads[0]
                if cls != gender:
                    errs.append(
                        f"nouns.tsv: {r['en']!r}: класс главного слова {heads[0]} "
                        f"не совпадает с родом {gender}")
            continue
        try:
            if decl.startswith("@"):
                forms = build_catalogs.expand_base_ref(decl, by, gender)
            else:
                forms = ru_decline.decline(decl, gender, r["animacy"] == "anim")
        except ru_decline.DeclError:
            continue
        nom = forms[0]
        if not nom or nom == "-":
            continue
        # приложение после запятой согласуется само с собой, не с родом базы
        chunks = [c.strip() for c in nom.split(",")]
        for ci, chunk in enumerate(chunks):
            words = [w for w in chunk.split() if w]
            if len(words) < 2:
                continue
            adjs = []
            for i, w in enumerate(words):
                g = _adj_nom_gender(w)
                if not g:
                    continue
                if i == len(words) - 1 and not adjs:
                    continue
                adjs.append((w, g))
            expect = gender if ci == 0 else None
            for w, g in adjs:
                if expect and g != expect:
                    errs.append(
                        f"nouns.tsv: {r['en']!r}: прилагательное {w!r} ({g}) "
                        f"не согласовано с родом {expect} в форме {nom!r}")
            genders = {g for _, g in adjs}
            if len(genders) > 1:
                errs.append(
                    f"nouns.tsv: {r['en']!r}: смесь родов прилагательных в форме {nom!r}")
            if ci > 0 and adjs:
                head = words[-1]
                hg = _adj_nom_gender(head)
                if hg is None and head.lower().endswith(("а", "я")):
                    hg = "f"
                elif hg is None and head.lower().endswith(("о", "е")):
                    hg = "n"
                if hg:
                    for w, g in adjs:
                        if g != hg:
                            errs.append(
                                f"nouns.tsv: {r['en']!r}: прилагательное {w!r} ({g}) "
                                f"не согласовано с {head!r} ({hg}) в форме {nom!r}")
        # Проверка винительного падежа против рода и одушевлённости
        anim = r["animacy"]
        note = r.get("note", "")
        if anim == "inan":
            if gender in ("m", "n") and forms[3] and forms[0] and forms[3] != forms[0]:
                errs.append(
                    f"nouns.tsv: {r['en']!r}: вин. ед. неодуш. {forms[3]!r} != им. {forms[0]!r}")
            if forms[9] and forms[6] and forms[9] != forms[6] and "вин. мн. одушевлённый" not in note:
                errs.append(
                    f"nouns.tsv: {r['en']!r}: вин. мн. неодуш. {forms[9]!r} != им. мн. {forms[6]!r}")
        else:
            if gender == "m" and forms[3] and forms[1] and forms[3] != forms[1]:
                last = nom.split(",")[0].split()[-1].lower()
                if not last.endswith(("а", "я")):
                    errs.append(
                        f"nouns.tsv: {r['en']!r}: вин. ед. одуш. м.р. {forms[3]!r} != род. {forms[1]!r}")
            if forms[9] and forms[7] and forms[9] != forms[7]:
                errs.append(
                    f"nouns.tsv: {r['en']!r}: вин. мн. одуш. {forms[9]!r} != род. мн. {forms[7]!r}")

        # Согласование мн. ч.: прилагательные в им. мн. не в ед. ч. и главное слово просклонялось
        nom_pl = forms[6]
        if nom_pl and nom_pl != "-":
            sg_head = nom.split(",")[0].split()
            pl_head = nom_pl.split(",")[0].split()
            if len(pl_head) >= 2:
                for w in pl_head[:-1]:
                    if _adj_nom_gender(w):
                        errs.append(
                            f"nouns.tsv: {r['en']!r}: прилагательное в ед. ч. {w!r} в им. мн. {nom_pl!r}")
                if (len(sg_head) == len(pl_head) == 2
                        and pl_head[0].lower().endswith(("ые", "ие"))
                        and pl_head[-1] == sg_head[-1]
                        and pl_head[-1][-1].lower() not in "аяеёиоуыэюяь"):
                    errs.append(
                        f"nouns.tsv: {r['en']!r}: существительное не просклонялось в им. мн. {nom_pl!r}")
    return errs


def check_newgame(src, upstream=None):
    """Полнота перевода создания персонажа и формат разделов справки."""
    errs = []
    header = pathlib.Path(__file__).resolve().parent.parent / "engine" / "ru_newgame.h"
    if not (src / "help").is_dir() or not header.is_file():
        return errs
    text = header.read_text(encoding="utf-8")
    groups = {}
    for table, folder, desc in (("NG_SPECIES", "species", "species.txt"),
                                ("NG_JOBS", "jobs", "backgrounds.txt")):
        m = re.search(r"const NewgameTerm " + table + r"\[\] = \{(.*?)\n\};", text, re.S)
        terms = re.findall(r'\{"([^"]+)",\s*"([^"]+)",\s*.([mf]).\}', m.group(1)) if m else []
        groups[folder] = {en.lower(): (en, ru, gender) for en, ru, gender in terms}
        if not terms:
            errs.append(f"ru_newgame.h: пустая таблица {table}")
        dpath = src / "descript" / desc
        descriptions = {k.lower(): v for k, v in textdb.parse(
            dpath.read_text(encoding="utf-8"))} if dpath.exists() else {}
        ui = {}
        for f in sorted((src / "po").glob("*.po")):
            for e in po.load(f):
                if not e.obsolete and e.msgctxt.startswith("ui/") and e.translated:
                    ui[e.msgid] = e.msgstr
        if upstream:
            for f in sorted((upstream / "crawl-ref" / "source" / "dat" / folder).glob("*.yaml")):
                if f.name.startswith("deprecated-"):
                    continue
                name = re.search(r"^name:\s*(.+?)\s*$", f.read_text(encoding="utf-8"), re.M)
                if name:
                    value = name.group(1).strip("\"'")
                    if value.lower() not in groups[folder]:
                        errs.append(f"ru_newgame.h: нет перевода {folder}: {value}")
        for key, (en, ru, gender) in groups[folder].items():
            if en in ui and ui[en].lower() != ru.lower():
                errs.append(f"ru_newgame.h: {en}: {ru!r}, а в интерфейсе {ui[en]!r}")
            noun = ru.split()[-1].lower()
            actual = "f" if noun.endswith(("а", "я")) else "m"
            if folder == "species" and actual != gender:
                errs.append(f"ru_newgame.h: {en}: неверный род для {ru!r}")
            if folder == "species" and en.endswith(" Draconian"):
                continue  # цветные дракониды недоступны в начале игры
            body = descriptions.get(key, "")
            if not re.search("[А-Яа-яЁё]", body):
                errs.append(f"descript/{desc}: нет русского описания для {en}")

    for name, key in (("manual-b.txt", "B"), ("manual-1.txt", "1"),
                      ("manual-2.txt", "2"), ("aptitudes.txt", None)):
        f = src / "help" / name
        if not f.is_file():
            errs.append(f"help/{name}: файл отсутствует")
            continue
        content = f.read_text(encoding="utf-8")
        lines = content.splitlines()
        if key:
            if (len(lines) < 3 or lines[0] != "-" * 72 or lines[2] != "-" * 72
                    or not lines[1].startswith(key + ".") or not content.endswith("\n")):
                errs.append(f"help/{name}: неверный заголовок раздела {key}")
        for n, line in enumerate(lines, 1):
            if len(line) > 80:
                errs.append(f"help/{name}:{n}: строка длиннее 80 символов")
            if "\t" in line or "<" in line or ">" in line:
                errs.append(f"help/{name}:{n}: табуляция или угловые скобки")
            if "—" in line or "–" in line:
                errs.append(f"help/{name}:{n}: длинное тире")
            if FORMAL.search(line):
                errs.append(f"help/{name}:{n}: обращение на вы, нужно на ты")
        if not key:
            for en, ru, gender in groups["species"].values():
                if en.endswith(" Draconian"):
                    continue
                count = sum(line.startswith(ru + " ") for line in lines)
                if count != 3:
                    errs.append(f"help/{name}: {ru}: найдено строк {count}, нужно 3")
    return errs



def check_msgid_sources(src, upstream):
    """Каждый msgid должен встречаться в исходниках 0.35.0 или быть в списке сборных строк."""
    if upstream is None:
        return []
    root = upstream / "crawl-ref" / "source"
    parts = []
    for f in root.rglob("*"):
        if f.is_file() and "contrib" not in f.parts and f.suffix in (".cc", ".h", ".lua", ".des", ".txt"):
            parts.append(f.read_text(errors="replace"))
    blob = "\n".join(parts)
    blob = blob.replace('\\"', '"').replace("\\n", "\n").replace("\\'", "'")
    blob = re.sub(r'"\s*(?:\.\.\s*)?\n?\s*"', "", blob)
    blob = re.sub(r"'\s*\.\.\s*\n?\s*'", "", blob)

    def norm(s):
        s = re.sub(r"<[^>]+>", "", s)
        s = re.sub(r"\{\d+(?::[^}]*)?\}", "{*}", s)
        s = re.sub(r"%[-+ #0]*\d*(?:\.\d+)?(?:l|z)?[sdifux]", "{*}", s)
        s = re.sub(r"@[A-Za-z0-9_ '\-]+@", "{*}", s)
        return s

    blob = blob.replace(" @to_foe@", "").replace(" @at_foe@", "").replace("@player_only@", "")
    blobn = norm(blob)
    allow = set()
    ap = pathlib.Path(__file__).with_name("msgid_sources_allowlist.txt")
    if ap.exists():
        for line in ap.read_text(encoding="utf-8").splitlines():
            if not line or line.startswith("#") or "\t" not in line:
                continue
            fn, mid = line.split("\t", 1)
            allow.add((fn, mid.replace("\\n", "\n")))

    def live(k):
        pat = norm(k).strip()
        if not pat:
            return True
        if "{*}" not in pat:
            return pat in blobn or pat in blob
        pos = 0
        start = None
        for c in pat.split("{*}"):
            if not c:
                continue
            at = blobn.find(c, pos)
            if at < 0:
                return False
            if start is None:
                start = at
            pos = at + len(c)
            if start is not None and pos - start > 400:
                return False
        return True

    errs = []
    for f in sorted((src / "po").glob("*.po")):
        for e in po.load(f):
            if not e.msgid or e.obsolete:
                continue
            if (f.stem, e.msgid) in allow:
                continue
            if not live(e.msgid):
                errs.append(f"{f.name}: msgid не найден в исходниках 0.35.0: {e.msgid!r}")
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
    errs += check_noun_gender(src)
    errs += check_msgid_sources(src, upstream)
    errs += check_newgame(src, upstream)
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
