#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Есть ли новая стабильная версия DCSS.

  check_upstream.py --lock upstream.lock [--json FILE] [--download DIR]

Печатает новую версию или пустую строку. С --download кладёт исходники в
DIR/crawl-ref (проверив sha256 из GitHub) и новый DIR/upstream.lock.
--json читает ответ API из файла, для тестов.
"""
import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import tarfile
import urllib.request

import make_manifest

API = "https://api.github.com/repos/crawl/crawl/releases?per_page=30"
STABLE = re.compile(r"\d+\.\d+\.\d+")


def version_key(v):
    return tuple(map(int, v.split(".")))


def newest(releases, current):
    """(версия, адрес, sha256) новее current либо None."""
    best = None
    for r in releases:
        v = r.get("tag_name", "")
        if r.get("draft") or r.get("prerelease") or not STABLE.fullmatch(v):
            continue
        if version_key(v) <= version_key(best[0] if best else current):
            continue
        for a in r.get("assets", []):
            if a["name"] == f"stone_soup-{v}.tar.xz" and (a.get("digest") or "").startswith("sha256:"):
                best = (v, a["browser_download_url"], a["digest"][7:])
    return best


def fetch(url):
    req = urllib.request.Request(url)
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def download(found, out):
    version, url, sha = found
    raw = fetch(url)
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("sha256 исходников не совпал")
    out.mkdir(parents=True, exist_ok=True)
    archive = out / "src.tar.xz"
    archive.write_bytes(raw)
    with tarfile.open(archive) as t:
        t.extractall(out, filter="data")
    archive.unlink()
    (out / f"stone_soup-{version}").rename(out / "crawl-ref")
    # TODO(team): commit заполнить из API тега после проверки переноса.
    (out / "upstream.lock").write_text(
        f"version={version}\ntag={version}\ncommit=TODO\ntarball_url={url}\n"
        f"tarball_sha256={sha}\nru_revision=1\n", encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lock", type=pathlib.Path, required=True)
    ap.add_argument("--json", type=pathlib.Path)
    ap.add_argument("--download", type=pathlib.Path)
    a = ap.parse_args(argv)
    raw = a.json.read_bytes() if a.json else fetch(API)
    found = newest(json.loads(raw), make_manifest.read_lock(a.lock)["version"])
    if found and a.download:
        download(found, a.download)
    print(found[0] if found else "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
