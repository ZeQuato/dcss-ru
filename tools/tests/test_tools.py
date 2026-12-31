# SPDX-License-Identifier: GPL-2.0-or-later
"""python3 -m unittest discover -s tools/tests -v"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import build_catalogs  # noqa: E402
import check_upstream  # noqa: E402
import coverage  # noqa: E402
import extract  # noqa: E402
import make_manifest  # noqa: E402
import mkzip  # noqa: E402
import po  # noqa: E402
import po_convert  # noqa: E402
import ru_decline  # noqa: E402
import textdb  # noqa: E402
import upgrade  # noqa: E402
import validate  # noqa: E402


def entry(k, v="", ctx="messages/x", src="manual", **kw):
    return po.PoEntry(msgid=k, msgstr=v, msgctxt=ctx, extracted=["src: " + src], **kw)


class TmpCase(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = pathlib.Path(d.name)


class Decline(unittest.TestCase):
    def check(self, decl, gender, anim, want):
        self.assertEqual("|".join(ru_decline.decline(decl, gender, anim)), want)

    def test_nouns(self):
        self.check("орк:m", "m", True,
                   "орк|орка|орку|орка|орком|орке|орки|орков|оркам|орков|орками|орках")
        self.check("свиток/свитк:m", "m", False,
                   "свиток|свитка|свитку|свиток|свитком|свитке|"
                   "свитки|свитков|свиткам|свитки|свитками|свитках")
        self.check("длинный:a меч:m!", "m", False,
                   "длинный меч|длинного меча|длинному мечу|длинный меч|длинным мечом|"
                   "длинном мече|длинные мечи|длинных мечей|длинным мечам|длинные мечи|"
                   "длинными мечами|длинных мечах")
        self.check("гарпия:f", "f", True,
                   "гарпия|гарпии|гарпии|гарпию|гарпией|гарпии|"
                   "гарпии|гарпий|гарпиям|гарпий|гарпиями|гарпиях")
        self.check("копьё/копий:n!", "n", False,
                   "копьё|копья|копью|копьё|копьём|копье|"
                   "копья|копий|копьям|копья|копьями|копьях")
        self.check("дверь:f3", "f", False,
                   "дверь|двери|двери|дверь|дверью|двери|"
                   "двери|дверей|дверям|двери|дверями|дверях")

    def test_adjectives(self):
        rows = ru_decline.adjective("эльфийский")
        self.assertEqual(rows[0][1:3], ["эльфийского", "эльфийскому"])
        self.assertEqual(rows[1][3], "эльфийскую")
        self.assertEqual(ru_decline.adjective("синий")[2][0], "синее")
        self.assertEqual(ru_decline.adjective("большой")[2][0], "большое")
        self.assertEqual(ru_decline.possessive_adjective("орочий")[1][0], "орочья")

    def test_errors(self):
        for bad in ("орк", "орк:q", "=а|б", "дверь:f"):
            with self.assertRaises(ru_decline.DeclError):
                ru_decline.decline(bad, "m", True)

    def test_english_plural(self):
        for a, b in (("orc", "orcs"), ("scroll of identify", "scrolls of identify"),
                     ("torch", "torches"), ("ruby", "rubies"), ("key", "keys")):
            self.assertEqual(ru_decline.english_plural(a), b)


class PoAndTextdb(unittest.TestCase):
    NASTY = ["You hit {0}.", "100% {{sure}}", 'say "hi"', "back\\slash \\n literal",
             "two\nlines", "tab\there", "Ты бьёшь {0:acc}."]

    def test_po_roundtrip(self):
        src = [entry(k, k) for k in self.NASTY]
        src[0].flags = ["fuzzy"]
        src[1].references = ["a.cc:1", "b.cc:2"]
        src[2].comments = ["заметка"]
        self.assertEqual(po.parse(po.dump(src)), src)

    def test_po_textdb_po(self):
        src = [entry(k, k + "!") for k in self.NASTY]
        text = po_convert.po_to_catalogs(src)["messages-x.txt"]
        back = po_convert.catalog_to_po(text, "messages/x")
        self.assertEqual([(e.msgid, e.msgstr) for e in back],
                         [(e.msgid, e.msgstr) for e in src])

    def test_only_translated_shipped(self):
        es = [entry("a", "а"), entry("b", "б", flags=["fuzzy"]), entry("c"),
              entry("d", "д", obsolete=True)]
        text = po_convert.po_to_catalogs(es)["messages-x.txt"]
        self.assertEqual([k for k, _ in textdb.parse(text)], ["a"])

    def test_misslog(self):
        log = ("message\tnokey\tNew {odd} text.\nmessage\tnoform\tYou hit the grue.\n"
               "ui\tnokey\tTitle\nmessage\tnokey\tKnown.\nмусор\n")
        new = po_convert.merge_misslog(log, [entry("Known.")])
        self.assertEqual([e.msgid for e in new["messages"]], ["New {{odd}} text."])
        self.assertEqual(new["ui"][0].msgctxt, "ui/inbox")

    def test_textdb_comments_and_crlf(self):
        self.assertEqual(textdb.parse("x\n%%%%\r\n# c\r\nkey\r\n\r\nтело\r\n%%%%\r\n"),
                         [("key", "тело")])


class Extract(unittest.TestCase):
    CODE = '''
    // mpr("commented out");
    mprf(MSGCH_WARN, "You %s the %d%% " /* c */ "thing, %s.", a(b, "x"), 3);
    mpr(ok ? "Yes there." : "No there.");
    simple_monster_message(mons, " looks {odd}.");
    set_text(formatted_string::parse_string("<yellow>Known title</yellow>"));
    mpr("%%"); mpr(variable);
    '''

    def test_calls(self):
        got = [(d, k) for d, _, k, _ in extract.extract_source(self.CODE, "x.cc")]
        self.assertIn(("messages", "You {0} the {1:num}% thing, {2}."), got)
        self.assertIn(("messages", "Yes there."), got)
        self.assertIn(("messages", "No there."), got)
        self.assertIn(("messages", "{0} looks {{odd}}."), got)
        self.assertIn(("ui", "Known title"), got)
        self.assertFalse([k for _, k in got if "commented" in k])

    def test_line_numbers(self):
        refs = {k: r for _, _, k, r in extract.extract_source(self.CODE, "x.cc")}
        self.assertEqual(refs["Yes there."], "crawl-ref/source/x.cc:4")


class Validate(TmpCase):
    def errs(self, k, v, ctx="messages/x"):
        return " ".join(validate.check_entry(entry(k, v, ctx)))

    def test_each_error_class(self):
        self.assertEqual(self.errs("You hit {0}.", "Ты бьёшь {0:acc}."), "")
        self.assertIn("захваты не совпадают", self.errs("You hit {0}.", "Ты бьёшь."))
        self.assertIn("теги", self.errs("a <w>b</w> c", "а б в"))
        self.assertIn("крайние теги", self.errs("<w>b</w>", "<w>б</w>"))
        self.assertIn("модификатор", self.errs("x {0}", "{0:foo}"))
        self.assertIn("нужно форм 4", self.errs("x {0}", "{0:past:а|б}"))
        self.assertIn("не закрыта", self.errs("x {0}", "{0"))
        self.assertIn("на вы", self.errs("You die.", "Вы умираете."))
        self.assertIn("родом игрока", self.errs("You drank it.", "Ты выпил зелье."))
        self.assertEqual(self.errs("Stool.", "Ты видишь стул."), "")
        self.assertIn("шире", self.errs("XL:", "Уровень:", "ui/status"))

    def test_duplicates(self):
        es = [entry("a", "а"), entry("a", "б", "messages/y"), entry("a", "в", "ui/y")]
        self.assertEqual(len(validate.check_po(es, "f")), 1)

    def test_encoding(self):
        f = self.tmp / "a.txt"
        f.write_bytes(b"\xef\xbb\xbfx\r\n")
        self.assertEqual(len(validate.check_encoding(f)), 2)
        f.write_bytes(b"\xff")
        self.assertEqual(len(validate.check_encoding(f)), 1)

    def test_textdb(self):
        text = "%%%%\norc\n\nорк\n%%%%\nOrc\n\nещё\n%%%%\ngone\n\n{{ x\n%%%%\n"
        errs = "\n".join(validate.check_textdb("d", text, {"orc": ""}))
        for part in ("дубль", "нет в английской", "Lua"):
            self.assertIn(part, errs)

    def test_project_data(self):
        self.assertEqual(validate.validate(ROOT / "translations" / "ru"), [])


class Coverage(unittest.TestCase):
    def test_anchor_counts(self):
        records = [("messages", "You %s %s.", "You {0} {1}.", "a:1"),
                   ("messages", "Plain.", "Plain.", "a:2"),
                   ("messages", "Missing.", "Missing.", "a:3")]
        es = [entry("You hit {0}.", "Ты бьёшь {0:acc}.", src="You %s %s."),
              entry("Plain.", "Просто.")]
        self.assertEqual(coverage.string_coverage(es, records)["messages"], (2, 3))


class Packaging(TmpCase):
    def test_zip_keeps_mode(self):
        (self.tmp / "d").mkdir()
        exe = self.tmp / "d" / "crawl"
        exe.write_text("x")
        exe.chmod(0o755)
        (self.tmp / "d" / "a.txt").write_text("y")
        mkzip.make_zip(self.tmp / "o.zip", self.tmp, ["d"])
        with zipfile.ZipFile(self.tmp / "o.zip") as z:
            modes = {i.filename: i.external_attr >> 16 & 0o777 for i in z.infolist()}
        self.assertEqual(modes, {"d/crawl": 0o755, "d/a.txt": 0o644})

    def test_manifest(self):
        lock = {"version": "0.35.0", "ru_revision": "2"}
        with self.assertRaisesRegex(ValueError, "GPL"):
            make_manifest.build(lock, self.tmp, {})
        for n in ("source.tar.xz", "data.zip", "linux-tiles.zip"):
            (self.tmp / f"dcss-0.35.0-ru2-{n}").write_bytes(b"x")
        prev = {"versions": [{"upstream": "0.35.0", "ru_revision": 1},
                             {"upstream": "0.35.0", "ru_revision": 2}]}
        m = make_manifest.build(lock, self.tmp, {}, prev)
        self.assertEqual([v["ru_revision"] for v in m["versions"]], [2, 1])
        self.assertEqual(list(m["versions"][0]["ru_full"]), ["linux-tiles"])
        self.assertTrue(m["versions"][0]["source"]["url"].startswith(
            "https://github.com/ZeQuato/dcss-ru/releases/download/v0.35.0-ru2/"))


class CheckUpstream(unittest.TestCase):
    def test_newest(self):
        def rel(v, **kw):
            return {"tag_name": v, "assets": [{
                "name": f"stone_soup-{v}.tar.xz", "digest": "sha256:" + "a" * 64,
                "browser_download_url": f"https://x/{v}"}], **kw}
        rs = [rel("0.36-a0"), rel("0.37.0", prerelease=True), rel("0.35.1"), rel("0.36.0"),
              rel("0.4.9"), {"tag_name": "0.38.0", "assets": []}]
        self.assertEqual(check_upstream.newest(rs, "0.35.0")[0], "0.36.0")
        self.assertIsNone(check_upstream.newest(rs, "0.36.0"))


def fake_tree(root, message, extra=""):
    src = root / "crawl-ref" / "source"
    (src / "dat" / "descript").mkdir(parents=True)
    pad = "".join(f"int line{i};\n" for i in range(12))
    (src / "message.cc").write_text(f"{pad}void f() {{ {message} }}\n{pad}{extra}")
    return src


@unittest.skipUnless(shutil.which("msgmerge") and shutil.which("git"), "нужны gettext и git")
class Upgrade(TmpCase):
    OLD = ('mpr("Same line here."); mpr("The door creaks open slowly."); '
           'mpr("This one is going away for good."); mprf("You %s %s.", a, b);')
    NEW = ('mpr("Same line here."); mpr("The door creaks open very slowly."); '
           'mpr("Brand new."); mprf("You %s %s%s.", a, b, c);')

    def setUp(self):
        super().setUp()
        self.a, self.b = self.tmp / "old", self.tmp / "new"
        s = fake_tree(self.a, self.OLD)
        (s / "dat/descript/items.txt").write_text("%%%%\nkeep\n\nx\n%%%%\nedit\n\nx\n%%%%\ndrop\n\nx\n")
        s = fake_tree(self.b, self.NEW)
        (s / "dat/descript/items.txt").write_text("%%%%\nkeep\n\nx\n%%%%\nedit\n\ny\n%%%%\nadd\n\nx\n")
        self.src = self.tmp / "ru"
        po.save(self.src / "po" / "messages.po", [
            entry("Same line here.", "То же.", "messages/a", "Same line here."),
            entry("The door creaks open slowly.", "Дверь медленно открывается.",
                  "messages/b", "The door creaks open slowly."),
            entry("This one is going away for good.", "Это уйдёт.", "messages/b",
                  "This one is going away for good."),
            entry("You hit {0}.", "Ты бьёшь {0:acc}.", "messages/combat", "You %s %s."),
            entry("Handmade.", "Ручное.", "messages/combat")])
        self.patches = self.tmp / "patches"
        (self.patches / "0.35.0").mkdir(parents=True)
        (self.patches / "series").write_text("0001-a.patch\n")
        self.make_patch("int line3;", "int line3; // ru")

    def make_patch(self, old, new):
        w = self.tmp / "w"
        shutil.copytree(self.a, w)
        f = w / "crawl-ref/source/message.cc"
        run = lambda *c: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *c],
                                        cwd=w, capture_output=True, text=True, check=True).stdout
        run("init", "-q"), run("add", "-A"), run("commit", "-qm", "x")
        f.write_text(f.read_text().replace(old, new, 1))
        (self.patches / "0.35.0/0001-a.patch").write_text("описание\n\n" + run("diff"))

    def go(self, *extra):
        return upgrade.main(["--from", "0.35.0", "--to", "0.36.0", "--from-dir", str(self.a),
                             "--to-dir", str(self.b), "--src", str(self.src), "--patches",
                             str(self.patches), "--out", str(self.tmp / "r.md"), *extra])

    def test_full(self):
        self.assertEqual(self.go("--write"), 0)
        got = {e.msgid: e for e in po.load(self.src / "po" / "messages.po")}
        self.assertTrue(got["Same line here."].translated)
        self.assertEqual(got["Same line here."].msgctxt, "messages/a")
        self.assertTrue(got["The door creaks open very slowly."].fuzzy)
        self.assertTrue(got["The door creaks open very slowly."].previous)
        self.assertEqual(got["Brand new."].msgstr, "")
        self.assertTrue(got["You hit {0}."].translated)   # ручной шаблон цел
        self.assertTrue(got["Handmade."].translated)
        orphans = po.load(self.src / "_orphans" / "messages-0.36.0.po")
        self.assertIn("This one is going away for good.", [e.msgid for e in orphans])
        rep = (self.tmp / "r.md").read_text()
        for part in ("| 0001-a.patch | ok |", "потерянным якорем, проверить вручную: 1",
                     "items.txt: `add`", "items.txt: `drop`", "items.txt: `edit`"):
            self.assertIn(part, rep)
        self.assertTrue((self.patches / "0.36.0/0001-a.patch").exists())

    def test_conflict(self):
        f = self.b / "crawl-ref/source/message.cc"
        f.write_text(f.read_text().replace("int line3;", "long other3;", 1))
        self.assertEqual(self.go(), 2)
        self.assertIn("| 0001-a.patch | FAIL |", (self.tmp / "r.md").read_text())

    def test_trunk_refused(self):
        self.assertEqual(upgrade.main(["--from", "0.35.0", "--to", "0.36-a0", "--from-dir", "x",
                                       "--to-dir", "x", "--src", "x", "--patches", "x",
                                       "--out", "x"]), 1)


@unittest.skipUnless(shutil.which("git") and os.name == "posix", "нужны git и bash")
class Prepare(TmpCase):
    def setUp(self):
        super().setUp()
        src = fake_tree(self.tmp / "up", 'mpr("Hi there.");')
        # Минимальные исходные описания для точечных замен из настоящего каталога.
        target = src / "dat" / "descript" / "ru"
        target.mkdir(parents=True)
        table = ROOT / "translations" / "ru" / "descript-replace.tsv"
        if table.exists():
            for line in table.read_text(encoding="utf-8").splitlines()[1:]:
                if line and not line.startswith("#"):
                    name, old, _ = line.split("\t")
                    with (target / name).open("a", encoding="utf-8") as f:
                        f.write(old + "\n")
        self.patches = self.tmp / "patches"
        (self.patches / "0.35.0").mkdir(parents=True)

    def go(self, series, body=""):
        (self.patches / "series").write_text(series)
        if body:
            (self.patches / "0.35.0" / "0001-x.patch").write_text(body)
        env = dict(os.environ, DCSS_RU_UPSTREAM=str(self.tmp / "up"),
                   DCSS_RU_PATCHES=str(self.patches))
        return subprocess.run(["bash", str(ROOT / "scripts/prepare.sh"), str(self.tmp / "dst")],
                              env=env, capture_output=True, text=True)

    PATCH = ("--- a/crawl-ref/source/message.cc\n+++ b/crawl-ref/source/message.cc\n"
             "@@ -1,4 +1,4 @@\n int line0;\n-int line1;\n+int {0};\n int line2;\n int line3;\n")

    def test_empty_series(self):
        r = self.go("# пусто\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        src = self.tmp / "dst/crawl-ref/source"
        self.assertTrue((src / "ru_l10n.cc").exists())
        self.assertTrue((src / "dat/strings/ru/index.txt").exists())

    def test_patch_applies(self):
        r = self.go("0001-x.patch\n", self.PATCH.format("patched"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("int patched;",
                      (self.tmp / "dst/crawl-ref/source/message.cc").read_text())

    def test_conflict_leaves_nothing(self):
        r = self.go("0001-x.patch\n", self.PATCH.format("x").replace("line2", "nope"))
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.tmp / "dst").exists())
        self.assertEqual(list(self.tmp.glob(".prepare.*")), [])


if __name__ == "__main__":
    unittest.main()
