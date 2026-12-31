#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""mkzip.py --base DIR out.zip path...: воспроизводимый zip с правами на запуск.

Нужен вместо программы zip, которой может не быть на сборочной машине.
"""
import argparse
import os
import pathlib
import sys
import zipfile

STAMP = (2020, 1, 1, 0, 0, 0)


def make_zip(out, base, names):
    files = []
    for name in names:
        p = base / name
        files += [q for q in p.rglob("*") if q.is_file()] if p.is_dir() else [p]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(files):
            info = zipfile.ZipInfo(f.relative_to(base).as_posix(), STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100755 if os.access(f, os.X_OK) else 0o100644) << 16
            z.writestr(info, f.read_bytes())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", type=pathlib.Path, default=pathlib.Path("."))
    ap.add_argument("out", type=pathlib.Path)
    ap.add_argument("names", nargs="+")
    args = ap.parse_args(argv)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    make_zip(args.out, args.base, args.names)
    return 0


if __name__ == "__main__":
    sys.exit(main())
