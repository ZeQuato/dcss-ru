# SPDX-License-Identifier: GPL-2.0-or-later
"""Минимальный читатель и писатель PO без внешних зависимостей."""
from dataclasses import dataclass, field

HEADER = ("Project-Id-Version: dcss-ru\n"
          "MIME-Version: 1.0\n"
          "Content-Type: text/plain; charset=UTF-8\n"
          "Content-Transfer-Encoding: 8bit\n"
          "Language: ru\n")


@dataclass
class PoEntry:
    msgid: str = ""
    msgstr: str = ""
    msgctxt: str = ""
    comments: list = field(default_factory=list)    # "# "
    extracted: list = field(default_factory=list)   # "#. "
    references: list = field(default_factory=list)  # "#: "
    flags: list = field(default_factory=list)       # "#, "
    previous: list = field(default_factory=list)    # "#| " как есть
    obsolete: bool = False

    @property
    def fuzzy(self):
        return "fuzzy" in self.flags

    @property
    def translated(self):
        return bool(self.msgstr) and not self.fuzzy and not self.obsolete


_ESC = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}


def _unquote(s, where):
    s = s.strip()
    if len(s) < 2 or s[0] != '"' or s[-1] != '"':
        raise ValueError(f"{where}: ожидалась строка в кавычках: {s!r}")
    out, i, s = [], 0, s[1:-1]
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            out.append(_ESC.get(s[i + 1], "\\" + s[i + 1]))
            i += 2
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def _quote(s):
    for a, b in (("\\", "\\\\"), ('"', '\\"'), ("\n", "\\n"), ("\t", "\\t"), ("\r", "\\r")):
        s = s.replace(a, b)
    return '"' + s + '"'


def parse(text, name="<po>"):
    entries, cur, target = [], PoEntry(), None
    seen = False

    def flush():
        nonlocal cur, target, seen
        if seen:
            entries.append(cur)
        cur, target, seen = PoEntry(), None, False

    for no, raw in enumerate(text.splitlines(), 1):
        line, where = raw.strip(), f"{name}:{no}"
        if not line:
            flush()
            continue
        if line.startswith("#~"):
            cur.obsolete = True
            line = line[2:].strip()
            if line.startswith("|"):
                cur.previous.append(line[1:].strip())
                continue
        if line.startswith("#"):
            if target == "msgstr":
                flush()
            kind, body = line[:2], line[2:].strip()
            if kind == "#.":
                cur.extracted.append(body)
            elif kind == "#:":
                cur.references += body.split()
            elif kind == "#,":
                cur.flags += [f.strip() for f in body.split(",") if f.strip()]
            elif kind == "#|":
                cur.previous.append(body)
            else:
                cur.comments.append(line[1:].strip())
            continue
        if line.startswith('"'):
            if target is None:
                raise ValueError(f"{where}: строка без ключевого слова")
            setattr(cur, target, getattr(cur, target) + _unquote(line, where))
            continue
        word, _, rest = line.partition(" ")
        if word not in ("msgctxt", "msgid", "msgstr"):
            raise ValueError(f"{where}: не поддерживается: {word}")
        if target == "msgstr":
            obsolete = cur.obsolete and raw.strip().startswith("#~")
            flush()
            cur.obsolete = obsolete
        target, seen = word, True
        setattr(cur, word, _unquote(rest, where))
    flush()
    return [e for e in entries if e.msgid or e.msgctxt]


def dump(entries, header=HEADER):
    out = ['msgid ""', 'msgstr ""']
    out += [_quote(l + "\n") for l in header.splitlines()] + [""]
    for e in entries:
        p = "#~ " if e.obsolete else ""
        out += [f"# {c}".rstrip() for c in e.comments]
        out += [f"#. {c}" for c in e.extracted]
        out += [f"#: {c}" for c in e.references]
        if e.flags:
            out.append("#, " + ", ".join(e.flags))
        out += [("#~| " if e.obsolete else "#| ") + c for c in e.previous]
        if e.msgctxt:
            out.append(f"{p}msgctxt {_quote(e.msgctxt)}")
        out += [f"{p}msgid {_quote(e.msgid)}", f"{p}msgstr {_quote(e.msgstr)}", ""]
    return "\n".join(out)


def load(path):
    return parse(path.read_text(encoding="utf-8"), str(path))


def save(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump(entries), encoding="utf-8", newline="\n")
