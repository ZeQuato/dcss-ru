# SPDX-License-Identifier: GPL-2.0-or-later
"""Склонение по краткой записи из nouns.tsv и parts.tsv.

Запись (колонка decl), описание в docs/INTERFACES.md, раздел 4:
  =12 форм через |           явные формы
  длинный:a меч:m!           слова с классами, слово без класса не склоняется
Классы: m, f, f3, n (существительные), a (прилагательное), p (орочий).
"!" = ударное окончание (мечом, а не мечем). "/": у m основа косвенных
падежей (свиток/свитк:m), у f и n форма родительного множественного.
"""

VELAR = "гкх"
SIBILANT = "жшчщ"
CASES = ("nom", "gen", "dat", "acc", "ins", "loc")


class DeclError(ValueError):
    pass


def _i(stem):
    return "и" if stem[-1] in VELAR + SIBILANT else "ы"


def adjective(lemma):
    """4 строки (m, f, n, pl) по 6 форм; '*' = зависит от одушевлённости."""
    stem, end = lemma[:-2], lemma[-2:]
    if end not in ("ый", "ий", "ой") or len(stem) < 2:
        raise DeclError(f"не похоже на прилагательное: {lemma}")
    if end == "ий" and stem[-1] == "н":  # синий
        o, a, y, u, e = "е", "я", "и", "ю", "е"
    else:
        a, u = "а", "у"
        y = "и" if stem[-1] in VELAR + SIBILANT else "ы"
        o = "е" if stem[-1] in SIBILANT + "ц" and end != "ой" else "о"
        e = o
    m = [lemma, stem + o + "го", stem + o + "му", "*", stem + y + "м", stem + o + "м"]
    aya = "яя" if a == "я" else "ая"
    uyu = "юю" if u == "ю" else "ую"
    f = [stem + aya, stem + o + "й", stem + o + "й", stem + uyu, stem + o + "й", stem + o + "й"]
    n = [stem + e + "е", m[1], m[2], stem + e + "е", m[4], m[5]]
    p = [stem + y + "е", stem + y + "х", stem + y + "м", "*", stem + y + "ми", stem + y + "х"]
    return [m, f, n, p]


def possessive_adjective(lemma):
    """орочий, рыбий."""
    if not lemma.endswith("ий"):
        raise DeclError(f"класс p требует -ий: {lemma}")
    s = lemma[:-2] + "ь"
    m = [lemma, s + "его", s + "ему", "*", s + "им", s + "ем"]
    f = [s + "я", s + "ей", s + "ей", s + "ю", s + "ей", s + "ей"]
    n = [s + "е", m[1], m[2], s + "е", m[4], m[5]]
    p = [s + "и", s + "их", s + "им", "*", s + "ими", s + "их"]
    return [m, f, n, p]


def _masculine(word, aux, stressed):
    last = word[-1]
    if last in "ьй":
        s = aux or word[:-1]
        genpl = s + ("ей" if last == "ь" else "ев")
        ins = "ём" if stressed else "ем"
        return ([word, s + "я", s + "ю", None, s + ins, s + "е"],
                [s + "и", genpl, s + "ям", None, s + "ями", s + "ях"])
    s = aux or word
    ins = "ом" if stressed or s[-1] not in SIBILANT + "ц" else "ем"
    if s[-1] in SIBILANT:
        genpl = s + "ей"
    elif s[-1] == "ц" and not stressed:
        genpl = s + "ев"
    else:
        genpl = s + "ов"
    return ([word, s + "а", s + "у", None, s + ins, s + "е"],
            [s + _i(s), genpl, s + "ам", None, s + "ами", s + "ах"])


def _feminine(word, aux, stressed):
    s, last = word[:-1], word[-1]
    if last == "а":
        ins = "ой" if stressed or s[-1] not in SIBILANT + "ц" else "ей"
        return ([word, s + _i(s), s + "е", s + "у", s + ins, s + "е"],
                [s + _i(s), aux or s, s + "ам", None, s + "ами", s + "ах"])
    if last == "я":
        ie = "и" if s[-1] == "и" else "е"
        genpl = aux or (s[:-1] + "ий" if s[-1] == "и" else s + "ь")
        return ([word, s + "и", s + ie, s + "ю", s + ("ёй" if stressed else "ей"), s + ie],
                [s + "и", genpl, s + "ям", None, s + "ями", s + "ях"])
    raise DeclError(f"класс f требует -а/-я: {word}")


def _feminine3(word):
    if not word.endswith("ь"):
        raise DeclError(f"класс f3 требует -ь: {word}")
    s = word[:-1]
    a = "а" if s[-1] in SIBILANT else "я"
    return ([word, s + "и", s + "и", word, word + "ю", s + "и"],
            [s + "и", s + "ей", s + a + "м", None, s + a + "ми", s + a + "х"])


def _neuter(word, aux, stressed):
    s, last = word[:-1], word[-1]
    if last == "о" or (last in "её" and s[-1] in SIBILANT + "ц"):
        ins = "ом" if last == "о" else "ем"
        return ([word, s + "а", s + "у", word, s + ins, s + "е"],
                [s + "а", aux or s, s + "ам", None, s + "ами", s + "ах"])
    if last in "её":
        loc = "и" if s[-1] == "и" else "е"
        genpl = aux or (s[:-1] + "ий" if s[-1] in "иь" else s + "ей")
        return ([word, s + "я", s + "ю", word, word + "м", s + loc],
                [s + "я", genpl, s + "ям", None, s + "ями", s + "ях"])
    raise DeclError(f"класс n требует -о/-е: {word}")


def _pick_acc(row, animate):
    row = list(row)
    if row[3] in (None, "*"):
        row[3] = row[1] if animate else row[0]
    return row


def _noun(word, cls, animate):
    word, _, aux = word.partition("/")
    stressed = cls.endswith("!")
    cls = cls.rstrip("!")
    if cls == "m":
        sg, pl = _masculine(word, aux, stressed)
    elif cls == "f":
        sg, pl = _feminine(word, aux, stressed)
    elif cls == "f3":
        sg, pl = _feminine3(word)
    elif cls == "n":
        sg, pl = _neuter(word, aux, stressed)
    else:
        raise DeclError(f"неизвестный класс: {cls}")
    return _pick_acc(sg, animate), _pick_acc(pl, animate)


def decline(decl, gender, animate):
    """12 форм (6 единственного, 6 множественного). '' = формы нет."""
    decl = decl.strip()
    if decl.startswith("="):
        forms = [("" if x.strip() == "-" else x.strip()) for x in decl[1:].split("|")]
        if len(forms) != 12:
            raise DeclError(f"нужно 12 форм, дано {len(forms)}")
        return forms
    if gender not in ("m", "f", "n"):
        raise DeclError("для pl и you нужны явные формы через '='")
    sg = [""] * 6
    pl = [""] * 6
    heads = 0
    for i, token in enumerate(decl.split()):
        word, _, cls = token.partition(":")
        if not cls:
            a = b = [word] * 6
        elif cls in ("a", "p"):
            rows = adjective(word) if cls == "a" else possessive_adjective(word)
            a = _pick_acc(rows["mfn".index(gender)], animate)
            b = _pick_acc(rows[3], animate)
        else:
            heads += 1
            a, b = _noun(word, cls, animate)
        sep = " " if i else ""
        sg = [x + sep + y for x, y in zip(sg, a)]
        pl = [x + sep + y for x, y in zip(pl, b)]
    if heads != 1:
        raise DeclError(f"нужно ровно одно главное слово с классом: {decl}")
    return sg + pl


def english_plural(name):
    """Правила pluralise() упрощённо; исключения пишутся в колонке en_plural."""
    head, of, rest = name.partition(" of ")
    if head.endswith(("s", "x", "ch", "sh")):
        head += "es"
    elif head.endswith("y") and head[-2:-1] not in "aeiou":
        head = head[:-1] + "ies"
    else:
        head += "s"
    return head + of + rest
