#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Перенос на новую стабильную версию DCSS.

  upgrade.py --from 0.35.0 --to X.Y.Z --from-dir OLD --to-dir NEW \\
             --src translations/ru --patches patches --out reports/upgrade-X.Y.Z.md [--write]

OLD и NEW это каталоги с crawl-ref/. Без --write только отчёт. С --write:
обновляет po/, пишет _orphans/, создаёт patches/X.Y.Z/ из перенесённых патчей.
Нужны git и msgmerge. Код выхода 2, если хотя бы один патч не перенёсся.
"""
import argparse
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

import coverage
import extract
import po

STABLE = re.compile(r"\d+\.\d+\.\d+")


def run(cmd, cwd=None, **kw):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, **kw)


def msgmerge(old, pot):
    """Обёртка над msgmerge --previous. msgctxt сводится к домену."""
    if not shutil.which("msgmerge"):
        raise RuntimeError("не найден msgmerge, установите пакет gettext")
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        # Подгруппа прячется в комментарий переводчика: его msgmerge хранит.
        for e in old:
            e.comments = [c for c in e.comments if not c.startswith("ctx=")] + ["ctx=" + e.msgctxt]
        groups = {e.msgid: e.msgctxt for e in old}
        one = lambda es: [po.PoEntry(**{**vars(e), "msgctxt": e.msgctxt.partition("/")[0]})
                          for e in es]
        po.save(d / "old.po", one(old))
        po.save(d / "new.pot", [po.PoEntry(**{**vars(e), "msgstr": "", "flags": [],
                                               "comments": []}) for e in one(pot)])
        r = run(["msgmerge", "--previous", "--quiet", "--no-wrap", "--sort-output",
                 "-o", str(d / "out.po"), str(d / "old.po"), str(d / "new.pot")])
        if r.returncode:
            raise RuntimeError("msgmerge: " + r.stderr)
        out = po.load(d / "out.po")
    for e in out:
        ctx = [c[4:] for c in e.comments if c.startswith("ctx=")]
        e.comments = [c for c in e.comments if not c.startswith("ctx=")]
        e.msgctxt = ctx[0] if ctx else groups.get(e.msgid, e.msgctxt + "/inbox")
    return out


def merge_strings(entries, old_records, new_records):
    """Вернуть (новые записи, устаревшие, статистика) для одного домена."""
    old_keys = {k for _, _, k, _ in old_records}
    # Комментарии PO не хранят пробелы по краям литерала.
    new_raw = {raw.strip() for _, raw, _, _ in new_records}
    fresh = {e.msgid: e for e in extract.to_pot(new_records)}
    active = [e for e in entries if not e.obsolete]
    was_fuzzy = {e.msgid for e in active if e.fuzzy}

    pot, lost = [], []
    for e in active:
        src = coverage.anchor(e)
        if src is not None and src.strip() not in new_raw:
            # Ключ равен самому литералу: строка исчезла или изменилась,
            # этим займётся msgmerge. Ручной шаблон сохраняем и показываем.
            if e.msgid in (extract.peel_tags(extract.format_to_key(src).strip()),
                           extract.peel_tags(extract.format_to_key(src, False).strip())):
                continue
            lost.append(e.msgid)
        if e.msgid in fresh:
            e.references = fresh[e.msgid].references
        pot.append(e)
    have = {e.msgid for e in pot}
    added = [e for k, e in fresh.items() if k not in old_keys and k not in have]
    if not active and not added:
        return [], [], {"new": [], "changed": [], "removed": [], "lost": [], "same": 0}

    merged = msgmerge(active, pot + added)
    orphans = [e for e in merged if e.obsolete]
    merged = [e for e in merged if not e.obsolete]
    changed = [e.msgid for e in merged if e.fuzzy and e.msgid not in was_fuzzy]
    return merged, orphans, {
        "new": [e.msgid for e in merged if not e.msgstr and e.msgid not in {x.msgid for x in active}],
        "changed": changed, "removed": [e.msgid for e in orphans], "lost": lost,
        "same": sum(e.translated for e in merged)}


def compare_textdb(old, new):
    """Списки (файл, ключ): новые, изменённые, удалённые английские записи."""
    out = {"new": [], "changed": [], "removed": []}
    for name in sorted(set(old) | set(new)):
        a, b = old.get(name, {}), new.get(name, {})
        out["new"] += [(name, k) for k in sorted(b.keys() - a.keys())]
        out["removed"] += [(name, k) for k in sorted(a.keys() - b.keys())]
        out["changed"] += [(name, k) for k in sorted(a.keys() & b.keys()) if a[k] != b[k]]
    return out


def port_patches(patches, old_version, old_dir, new_dir):
    """[(имя, 'ok'|'3way'|'FAIL', новый текст патча)]"""
    names = [l.strip() for l in (patches / "series").read_text(encoding="utf-8").splitlines()
             if l.strip() and not l.startswith("#")]
    files = [patches / old_version / n for n in names]
    touched = sorted({t for f in files
                      for t in re.findall(r"^\+\+\+ b/(\S+)", f.read_text(encoding="utf-8"), re.M)})
    results = []
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        git = lambda *a: run(["git", "-c", "user.name=upgrade", "-c", "user.email=upgrade@localhost",
                              "-c", "core.autocrlf=false", *a], cwd=d)

        def fill(src):
            for t in touched:
                dst = d / t
                dst.parent.mkdir(parents=True, exist_ok=True)
                if (src / t).exists():
                    shutil.copyfile(src / t, dst)
                elif dst.exists():
                    dst.unlink()
            git("add", "-A")

        git("init", "-q")
        fill(old_dir)
        git("commit", "-qm", "old")
        # Промежуточные состояния старой серии нужны --3way как общие предки.
        for f in files:
            git("apply", "--index", "--ignore-whitespace", str(f.resolve()))
            git("commit", "-qm", f.name)
        fill(new_dir)
        git("commit", "-qm", "new", "--allow-empty")
        for f in files:
            state = "ok"
            if git("apply", "--index", "--ignore-whitespace", str(f.resolve())).returncode:
                state = "3way"
                r = git("apply", "--3way", str(f.resolve()))
                if r.returncode:
                    git("reset", "-q", "--hard")
                    results.append((f.name, "FAIL", r.stderr.strip()))
                    continue
            head = f.read_text(encoding="utf-8").partition("diff --git")[0]
            raw = subprocess.run(["git", "diff", "--cached", "--no-color"], cwd=d,
                                 capture_output=True).stdout
            results.append((f.name, state, head + raw.replace(b"\r\n", b"\n").decode("utf-8")))
            git("commit", "-qm", f.name)
    return results


def render(old, new, patch_results, stats, db):
    out = [f"# Перенос {old} -> {new}", "", "## Патчи", "", "| Патч | Результат |", "|---|---|"]
    out += [f"| {n} | {s} |" for n, s, _ in patch_results]
    for n, s, text in patch_results:
        if s == "FAIL":
            out += ["", f"### {n}", "", "```", text, "```"]
    titles = {"new": "Новые", "changed": "Изменённые (fuzzy)", "removed": "Удалённые",
              "lost": "Шаблоны с потерянным якорем, проверить вручную"}
    for d, s in stats.items():
        out += ["", f"## Строки: {d}", "", f"Без изменений: {s['same']}"]
        for k, title in titles.items():
            out += ["", f"### {title}: {len(s[k])}", ""] + [f"- `{x}`" for x in s[k]]
    for k, title in (("new", "Новые"), ("changed", "Изменённые"), ("removed", "Удалённые")):
        out += ["", f"## Описания. {title}: {len(db[k])}", ""] + [f"- {f}: `{x}`" for f, x in db[k]]
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="old", required=True)
    ap.add_argument("--to", dest="new", required=True)
    for n in ("--from-dir", "--to-dir", "--src", "--patches", "--out"):
        ap.add_argument(n, type=pathlib.Path, required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    if not STABLE.fullmatch(a.new):
        print(f"ошибка: {a.new} не стабильная версия, trunk не поддерживается", file=sys.stderr)
        return 1

    old_rec, new_rec = extract.extract_tree(a.from_dir), extract.extract_tree(a.to_dir)
    stats, merged = {}, {}
    for d in ("messages", "ui"):
        f = a.src / "po" / f"{d}.po"
        pick = lambda recs: [r for r in recs if r[0] == d]
        merged[d] = merge_strings(po.load(f) if f.exists() else [], pick(old_rec), pick(new_rec))
        stats[d] = merged[d][2]
    db = compare_textdb(extract.textdb_keys(a.from_dir), extract.textdb_keys(a.to_dir))
    results = port_patches(a.patches, a.old, a.from_dir, a.to_dir)

    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(render(a.old, a.new, results, stats, db), encoding="utf-8")
    if a.write:
        for d, (entries, orphans, _) in merged.items():
            po.save(a.src / "po" / f"{d}.po", entries)
            if orphans:
                po.save(a.src / "_orphans" / f"{d}-{a.new}.po", orphans)
        for name, state, text in results:
            if state != "FAIL":
                (a.patches / a.new).mkdir(exist_ok=True)
                (a.patches / a.new / name).write_text(text, encoding="utf-8", newline="\n")
        # TODO(team): переносить исчезнувшие ключи наших descript/ и database/
        # в _orphans/ и подтягивать новые upstream dat/descript/ru.
    print(a.out)
    return 2 if any(s == "FAIL" for _, s, _ in results) else 0


if __name__ == "__main__":
    sys.exit(main())
