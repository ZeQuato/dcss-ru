#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""e2e_launcher.py <dcss-ru-cli> <dist/release> [--official]

Раздаёт релиз с 127.0.0.1, ставит консольную версию лаунчером и прогоняет на
ней smoke.py. С --official дополнительно скачивает настоящий официальный пакет
и ставит режим "только описания" (нужна сеть). Только Linux.
"""
import functools
import http.server
import json
import pathlib
import subprocess
import sys
import tempfile
import threading

HERE = pathlib.Path(__file__).resolve().parent


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    args = [a for a in sys.argv[1:] if a != "--official"]
    if len(args) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    cli, release = (pathlib.Path(a).resolve() for a in args)
    srv = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Quiet, directory=str(release)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    man = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    for v in man["versions"]:
        for a in [*v["ru_full"].values(), v["ru_data"], v["source"]]:
            a["url"] = f"http://127.0.0.1:{srv.server_port}/" + a["url"].rsplit("/", 1)[1]
    version = man["versions"][0]["upstream"]
    with tempfile.TemporaryDirectory() as d:
        root = pathlib.Path(d)
        (root / "m.json").write_text(json.dumps(man), encoding="utf-8")

        def run(*a):
            cmd = [str(cli), "--root", str(root / "r"), "--manifest", str(root / "m.json"), *a]
            print("$ dcss-ru", *a, flush=True)
            subprocess.run(cmd, check=True)

        games = root / "r" / "games" / version / "console"
        run("install", version, "--mode", "console")
        run("list")
        subprocess.run([sys.executable, str(HERE / "smoke.py"),
                        str(next(games.glob("ru*/*/crawl")))], check=True)
        if "--official" in sys.argv:
            run("install", version, "--mode", "console", "--data-only")
            app = next(games.glob("data*/squashfs-root"))
            out = subprocess.run([str(app / "AppRun"), "-version"], capture_output=True, text=True)
            print(out.stdout.splitlines()[0])
            run("rollback", version, "--mode", "console")
        run("uninstall", version, "--mode", "console")
        assert not games.exists()
    print("e2e: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
