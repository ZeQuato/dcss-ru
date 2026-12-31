# SPDX-License-Identifier: GPL-2.0-or-later
"""TextDB crawl (%%%%): описания игры и runtime-каталоги движка."""


def escape(s):
    return s.replace("\\", "\\\\").replace("\n", "\\n")


def unescape(s):
    out, i = [], 0
    while i < len(s):
        if s[i] == "\\" and s[i + 1:i + 2] in ("n", "\\"):
            out.append("\n" if s[i + 1] == "n" else "\\")
            i += 2
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def parse(text):
    """Список (ключ, тело) без раскрытия экранирования."""
    out, key, body, started = [], None, [], False
    for line in text.split("\n"):
        line = line.rstrip("\r")
        if line.startswith("#"):
            continue
        if line.startswith("%%%%"):
            if key is not None:
                out.append((key, "\n".join(body).strip("\n")))
            key, body, started = None, [], True
        elif started and key is None:
            if line:
                key = line
        elif started:
            body.append(line)
    if key is not None:
        out.append((key, "\n".join(body).strip("\n")))
    return out


def dump(entries, header=()):
    out = [f"# {h}" for h in header]
    for key, value in entries:
        out += ["%%%%", key, "", value]
    out.append("%%%%")
    return "\n".join(out) + "\n"


def dump_strings(entries, header=()):
    """Каталог движка: ключ и значение экранируются в одну строку."""
    for key, value in entries:
        for s in (key, value):
            if s.startswith("#") or s.startswith("%%%%") or s != s.strip("\n"):
                raise ValueError(f"строка не представима в TextDB: {s!r}")
    return dump([(escape(k), escape(v)) for k, v in entries], header)
