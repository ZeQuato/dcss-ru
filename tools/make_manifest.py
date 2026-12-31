#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Собрать manifest.json (схема 1, docs/INTERFACES.md, раздел 7)."""
import argparse
import datetime
import hashlib
import json
import pathlib
import sys

REPO = "https://github.com/ZeQuato/dcss-ru"
PLATFORMS = [f"{p}-{m}" for p in ("linux", "windows", "macos") for m in ("tiles", "console")]


def read_lock(path):
    return dict(l.split("=", 1) for l in path.read_text(encoding="utf-8").splitlines()
                if "=" in l and not l.startswith("#"))


def asset(path, tag):
    return {"url": f"{REPO}/releases/download/{tag}/{path.name}",
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "size": path.stat().st_size}


def build(lock, release_dir, official, previous=None, coverage=None):
    version, rev = lock["version"], int(lock["ru_revision"])
    base = f"dcss-{version}-ru{rev}"
    tag = f"v{version}-ru{rev}"
    source = release_dir / f"{base}-source.tar.xz"
    if not source.is_file():
        raise ValueError(f"нет архива исходников {source.name}: релиз без него нарушает GPL")
    entry = {"upstream": version, "ru_revision": rev, "channel": "stable",
             "official": official.get(version, {}), "ru_full": {},
             "source": asset(source, tag), "coverage": coverage or {}}
    for p in PLATFORMS:
        f = release_dir / f"{base}-{p}.zip"
        if f.is_file():
            entry["ru_full"][p] = asset(f, tag)
    data = release_dir / f"{base}-data.zip"
    if data.is_file():
        entry["ru_data"] = asset(data, tag)
    old = [v for v in (previous or {}).get("versions", [])
           if (v["upstream"], v["ru_revision"]) != (version, rev)]
    return {"schema": 1,
            "generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "versions": [entry] + old}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--lock", type=pathlib.Path, required=True)
    ap.add_argument("--release-dir", type=pathlib.Path, required=True)
    ap.add_argument("--official", type=pathlib.Path, required=True)
    ap.add_argument("--previous", type=pathlib.Path, help="прошлый manifest.json, чтобы сохранить историю")
    ap.add_argument("--out", type=pathlib.Path, required=True)
    a = ap.parse_args(argv)
    load = lambda p: json.loads(p.read_text(encoding="utf-8"))
    try:
        m = build(read_lock(a.lock), a.release_dir, load(a.official),
                  load(a.previous) if a.previous else None)
    except ValueError as e:
        print(f"ошибка: {e}", file=sys.stderr)
        return 1
    a.out.write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
