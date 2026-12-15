"""Offline tests for knotinfo.py on a small fake release. Run: python -m unittest discover -s skills/knotinfo-query/scripts -p 'test_*.py'"""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

spec = importlib.util.spec_from_file_location("knotinfo", Path(__file__).resolve().with_name("knotinfo.py"))
knotinfo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(knotinfo)

KNOTS = """name|name_anon|crossing_number|crossing_number_anon|alternating|alternating_anon|signature|signature_anon|jones_polynomial|jones_polynomial_anon|unknotting_number|unknotting_number_anon
Name||Crossing Number||Alternating||Signature||Jones||Unknotting Number|
3_1|diagram_display.php?3_1|3||Y||-2||t+ t^3-t^4||1|
4_1|diagram_display.php?4_1|4||Y||0||t^(-2)-t^(-1)+ 1-t+ t^2||1|
8_19|diagram_display.php?8_19|8||N||-6||t^3+ t^5-t^8||3|
11n_34|x|11||N||0||-t^(-3)+ 2*t^(-2)||[1,2]|
"""
LINKS = """name|name_anon|components|components_anon|jones_polynomial|jones_polynomial_anon
Name||Components||Jones Polynomial|
L2a1{1}||2||-x-x^5|
"""


def wheel(path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("database_knotinfo/csv_data/knotinfo_data_complete.csv", KNOTS)
        z.writestr("database_knotinfo/csv_data/linkinfo_data_complete.csv", LINKS)
    return path.read_bytes()


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        knotinfo.main(list(argv))
    return out.getvalue()


class Offline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.saved = knotinfo.CACHE, knotinfo.get
        knotinfo.CACHE = root / "cache"
        data = wheel(root / "w.whl")
        self.meta = {"info": {"version": "2026.1.1"}, "urls": [{"filename": "database_knotinfo-2026.1.1-py3-none-any.whl",
                     "url": "https://files.pythonhosted.org/w.whl", "digests": {"sha256": hashlib.sha256(data).hexdigest()}}]}
        self.data = data
        knotinfo.get = lambda url: json.dumps(self.meta).encode() if "pypi.org" in url else self.data

    def tearDown(self):
        knotinfo.CACHE, knotinfo.get = self.saved
        self.tmp.cleanup()

    def test_show_knot_and_names(self):
        out = run("show", "K11n34", "signature", "unknotting_number")
        self.assertIn("KnotInfo 11n_34", out)
        self.assertIn("[1,2]", out)
        self.assertIn("singleknot=11n_34", out)
        with self.assertRaises(knotinfo.Fail):
            run("show", "8_91")

    def test_show_link_page_is_encoded(self):
        out = run("show", "L2a1{1}")
        self.assertIn("LinkInfo L2a1{1}", out)
        self.assertIn("singleknot=L2a1%7B1%7D", out)
        self.assertIn("1 of 1 oriented link rows match", run("find", "--links", "components=2"))

    def test_find_filters(self):
        out = run("find", "alternating=n", "signature<=-2", "--columns", "jones_polynomial")
        self.assertIn("8_19", out)
        self.assertIn("jones_polynomial=t^3+t^5-t^8", out)
        self.assertNotIn("3_1 ", out)
        self.assertIn("(1 of 4 knot rows match)", out)
        out = run("find", "unknotting_number>=1")
        self.assertIn("1 left out: no numeric value", out)   # the range [1,2]
        self.assertNotIn("left out", run("find", "unknotting_number>=1", "crossing_number=8"))
        self.assertIn("jones", run("find", "jones_polynomial~t^5", "--columns", "jones_polynomial"))

    def test_bad_filters_and_columns(self):
        for args in (["find", "signture=0"], ["find", "signature<abc"], ["find", "signature<NaN"],
                     ["find", "nonsense"], ["find"]):
            with self.assertRaises(knotinfo.Fail):
                run(*args)
        try:
            run("find", "signture=0")
        except knotinfo.Fail as e:
            self.assertIn("did you mean signature", str(e))

    def test_stats(self):
        out = run("stats", "alternating")
        self.assertIn("2  N", out)
        self.assertIn("(4 rows, 2 distinct values)", out)

    def test_a_wheel_that_does_not_match_is_never_cached(self):
        self.meta["urls"][0]["digests"]["sha256"] = "0" * 64
        with self.assertRaises(knotinfo.Fail):
            run("version")
        self.assertFalse(any(knotinfo.CACHE.glob("*.whl")))

    def test_offline_uses_the_cached_release(self):
        run("version")
        state = json.loads((knotinfo.CACHE / "state.json").read_text())
        state["checked"] = 0
        (knotinfo.CACHE / "state.json").write_text(json.dumps(state))

        def down(url):
            raise knotinfo.Fail("cannot reach %s" % url)
        knotinfo.get = down
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertIn("8_19", run("find", "crossing_number=8"))
        self.assertIn("using the cached release 2026.1.1", err.getvalue())

    def test_refresh_preserves_the_wheel_of_an_existing_reader(self):
        old, _ = knotinfo.wheel_path()
        state = knotinfo.CACHE / "state.json"
        state.write_text(json.dumps(dict(json.loads(state.read_text()), checked=0)))
        self.meta["info"]["version"] = "2026.1.2"
        self.meta["urls"][0]["filename"] = "database_knotinfo-2026.1.2-py3-none-any.whl"
        new, version = knotinfo.wheel_path()
        self.assertEqual(version, "2026.1.2")
        self.assertNotEqual(old, new)
        self.assertEqual(knotinfo.table(wheel=old)[0][0]["name"], "3_1")

    def test_verified_refresh_requires_both_tables(self):
        old, _ = knotinfo.wheel_path()
        state = knotinfo.CACHE / "state.json"
        state.write_text(json.dumps(dict(json.loads(state.read_text()), checked=0)))
        new_name = "database_knotinfo-2026.1.2-py3-none-any.whl"
        self.meta["info"]["version"] = "2026.1.2"
        self.meta["urls"][0]["filename"] = new_name
        incomplete = io.BytesIO()
        with zipfile.ZipFile(incomplete, "w") as z:
            z.writestr("database_knotinfo/csv_data/knotinfo_data_complete.csv", KNOTS)
        self.data = incomplete.getvalue()
        self.meta["urls"][0]["digests"]["sha256"] = hashlib.sha256(self.data).hexdigest()
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(knotinfo.wheel_path(), (old, "2026.1.1"))
        self.assertIn("using the cached release 2026.1.1", err.getvalue())
        self.assertEqual(json.loads(state.read_text())["file"], old.name)
        self.assertFalse((knotinfo.CACHE / new_name).exists())


if __name__ == "__main__":
    unittest.main()
