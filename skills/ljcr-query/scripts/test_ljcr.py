# Modified for Agent Workbench: test release-specific SQLite caches and close test connections.
"""Offline tests for ljcr.py. Run: python -m unittest discover -s skills/ljcr-query/scripts -p 'test_*.py'"""

import contextlib
import gzip
import hashlib
import importlib.util
import io
import json
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location("ljcr", Path(__file__).resolve().with_name("ljcr.py"))
ljcr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ljcr)

# Small examples adapted from D. M. Gordon's La Jolla Combinatorics Repository
# (https://dmgordon.org/ljcr/, CC BY 4.0, https://creativecommons.org/licenses/by/4.0/).
# The releases are pinned in ljcr.py. Some records are shortened, combined or synthetic.
COVERS = {
    "C(7,3,2)": {"size": 7, "low_bd": 7, "imps": [["7", "", "JCD article", "1996-11-14 17:08:00"]]},
    "C(10,5,3)": {"size": 17, "low_bd": 17, "imps": [["17", "Random Greedy Covering", "", "1997-01-31 00:00:00"],
                                                     ["17", "", "JCD article", "1996-11-14 17:08:00"]]},
    "C(14,7,3)": {"size": 15, "low_bd": 15, "imps": [["14", "", "JCD article", "1996-11-14 17:08:00"]]},
    "C(49,6,3)": {"size": 1035, "low_bd": 948, "imps": [
        ["1035", "Tabu Search started from an A. West 1036-block covering", "Moshe Milshtein", "2024-12-29 08:33:32"],
        ["1036", "Local search", "A. West", "2024-11-29 09:59:28"],
        ["1312", "Simple construction: induced from (50,7,4)", "", "2008-11-30 09:34:28"]]},
    "C(47,8,5)": {"size": 52090, "low_bd": 5000, "imps": [
        ["52090", "", "Rade Belic & Dragan Stojiljkovic", "2009-10-16 7:42:47 PM"]]},
}
DS = {
    "DS(7,3,1,[7])": {"status": "All", "comment": "(2,2) Singer", "sets": [[0, 1, 3]]},
    "DS(13,4,1,[13])": {"status": "All", "comment": "a damaged copy", "sets": [[0, 1, 3, 9], [0, 1, 2, 3]]},
    "DS(16,6,2,[16])": {"status": "No", "comment": "Lander, Theorem 4.31"},
    "DS(16,6,2,[2,8])": {"status": "All", "comment": "Hadamard", "sets": [
        [[0, 0], [0, 1], [0, 2], [0, 5], [1, 0], [1, 6]], [[0, 0], [0, 1], [0, 2], [0, 6], [1, 0], [1, 5]]]},
    "DS(16,6,2,[4,4])": {"status": "All", "comment": "Hadamard", "sets": [
        [[0, 0], [1, 0], [0, 1], [2, 1], [1, 2], [2, 2]]]},
    "DS(36,15,6,[3,12])": {"status": "All", "comment": "Hadamard", "G_rep": [4, 3, 3], "sets": [
        [[0, 0, 0], [1, 0, 0], [0, 2, 0], [2, 0, 0], [0, 1, 0], [3, 0, 0], [0, 0, 1], [3, 2, 1], [2, 1, 1],
         [1, 0, 1], [0, 2, 1], [0, 1, 1], [1, 0, 2], [3, 1, 2], [2, 2, 2]]]},
    "DS(243,121,60,[3,9,9])": {"status": "Open", "comment": ""},
    "DS(1103,551,275,[1103])": {"status": "Yes", "comment": "Paley"},
}
RDS = {
    "RDS(7,2,4,1)": {"status": "All", "comment": "Lam (1977)", "sets": [[6, 7, 10, 12]]},
    "RDS(255,3,127,21)": {"status": "Open", "comment": "(7,2) Singer"},
}
SDS = {
    "SDS(5,4,-1,[5])": {"status": "Yes", "comment": "Paley", "sets": [[[1, 4], [2, 3]]]},
    "SDS(18,13,4,[3,6])": {"status": "Yes", "comment": "Orbit Exhaust", "G_rep": "[2, 3, 3]",
                           "sets": [[[[0, 0, 1], [0, 1, 1]], [[1, 0, 0]]]]},
    "SDS(475,241,120,[475])": {"status": "No", "comment": "Orbit exhaust"},
    "SDS(475,241,120,[5,5,19])": {"status": "Yes", "comment": "Prime power pair construction",
                                  "sets": [[[[1, 0, 0], [2, 0, 0]], [[0, 0, 0]]]]},
}
CWM = {
    "CW(13,3)": {"status": "All", "comment": "Hain (1977)", "sets": [
        [[1, 4, 5, 6, 7, 10], [0, 2, 8]], [[0, 2, 6, 7, 8, 10], [1, 4, 5]]]},
    "CW(16,4)": {"status": "No", "comment": "Turyn (1965)"},
    "CW(26,3)": {"status": "All", "comment": "Ang, Arasu, Ma and Strassler", "sets": [
        [[6, 8, 9, 14, 15, 17], [0, 12, 16]]]},
    "CW(39,3)": {"status": "No", "comment": "Ang, Arasu, Ma and Strassler"},
    "CW(112,6)": {"status": "Open", "comment": ""},
}
FIXTURES = {"covers": COVERS, "ds": DS, "rds": RDS, "sds": SDS, "cwm": CWM}


def body_of(name):
    return json.dumps(FIXTURES[name], indent="\t").encode("utf-8")


def pin(name, body):
    """Make the pinned size and checksum of NAME those of BODY."""
    src = ljcr.SOURCES[name]
    src["size"] = len(body)
    if "md5" in src:
        src["md5"] = hashlib.md5(body).hexdigest()
    else:
        src["blob"] = hashlib.sha1(b"blob %d\0" % len(body) + body).hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.saved = json.loads(json.dumps(ljcr.SOURCES))
        self.addCleanup(lambda: ljcr.SOURCES.update(self.saved))
        self.cache = mock.patch.object(ljcr, "CACHE", Path(self.tmp.name) / "cache")
        self.cache.start()
        self.addCleanup(self.cache.stop)
        self.calls = []
        for name in FIXTURES:
            pin(name, body_of(name))

        def fake_fetch(url, size, tries=3):
            self.calls.append(url)
            name = {"coverdata.json": "covers", "ds.json": "ds", "rds.json": "rds", "sds.json": "sds",
                    "cwm.json": "cwm"}[url.split("?")[0].rsplit("/", 1)[-1]]
            return body_of(name)
        self.fetch = mock.patch.object(ljcr, "fetch", side_effect=fake_fetch)
        self.fetch.start()
        self.addCleanup(self.fetch.stop)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ljcr.main(list(argv))
        return code, out.getvalue(), err.getvalue()


class Parsing(unittest.TestCase):
    def test_entries_streams_an_object(self):
        self.assertEqual(list(ljcr.entries('{"a": 1,\n "b": [2, {"c": 3}]}\n')), [("a", 1), ("b", [2, {"c": 3}])])
        self.assertEqual(list(ljcr.entries(" {} ")), [])

    def test_entries_rejects_damaged_text(self):
        for text in ('{"a": 1, "b": [2', '{"a": 1} x', '[1, 2]', '{"a" 1}', '{"a": 1 "b": 2}', ''):
            with self.assertRaises(ljcr.Fail, msg=text):
                list(ljcr.entries(text))

    def test_arithmetic(self):
        self.assertEqual(ljcr.schoenheim(49, 6, 3), 948)
        self.assertEqual(ljcr.schoenheim(10, 5, 3), 14)
        self.assertEqual(ljcr.invariant([4, 3]), [12])
        self.assertEqual(ljcr.invariant([2, 2, 4]), [2, 2, 4])
        self.assertEqual(ljcr.invariant([5, 5, 19]), [5, 95])
        self.assertEqual(ljcr.invariant([2, 1]), [2])
        self.assertEqual([ljcr.abelian_groups(v) for v in (7, 16, 36, 64)], [1, 5, 4, 11])

    def test_numbers_are_ascii_digits(self):
        self.assertEqual(ljcr.number("12", "v"), 12)
        for bad in ("", "1.5", "٣", "x", "0"):
            with self.assertRaises(ljcr.Fail):
                ljcr.number(bad, "v")


class Downloads(unittest.TestCase):
    def response(self, body, encoding=None):
        r = mock.MagicMock()
        r.__enter__.return_value = r
        r.headers = {"Content-Encoding": encoding} if encoding else {}
        r.read.side_effect = lambda n=-1: body[:n] if n >= 0 else body
        return r

    def test_gzip_is_undone_and_truncation_refused(self):
        data = b'{"a": 1}' * 100
        with mock.patch("urllib.request.urlopen", return_value=self.response(gzip.compress(data), "gzip")):
            self.assertEqual(ljcr.fetch("https://example.org/x", len(data)), data)
        cut = gzip.compress(data)[:-12]
        with mock.patch("urllib.request.urlopen", return_value=self.response(cut, "gzip")), \
                mock.patch("time.sleep"):
            with self.assertRaises(ljcr.Fail):
                ljcr.fetch("https://example.org/x", len(data))

    def test_retry_after_is_honoured_or_reported(self):
        busy = urllib.error.HTTPError("https://zenodo.org/x", 429, "Too Many", {"Retry-After": "3600"}, None)
        with mock.patch("urllib.request.urlopen", side_effect=busy), mock.patch("time.sleep") as sleep:
            with self.assertRaisesRegex(ljcr.Fail, "wait 3600 s"):
                ljcr.fetch("https://zenodo.org/x", 10)
            sleep.assert_not_called()
        short = urllib.error.HTTPError("https://zenodo.org/x", 503, "Busy", {"Retry-After": "20"}, None)
        with mock.patch("urllib.request.urlopen", side_effect=[short, self.response(b"0123456789")]), \
                mock.patch("time.sleep") as sleep:
            self.assertEqual(ljcr.fetch("https://zenodo.org/x", 10), b"0123456789")
            sleep.assert_called_once_with(20)

    def test_verified_refuses_wrong_bytes(self):
        saved = dict(ljcr.SOURCES["rds"])
        self.addCleanup(ljcr.SOURCES["rds"].update, saved)
        pin("rds", b"right")
        self.assertEqual(ljcr.verified("rds", b"right"), b"right")
        for wrong in (b"wrong", b"<html>maintenance</html>"):
            with self.assertRaises(ljcr.Fail):
                ljcr.verified("rds", wrong)


class Covers(Base):
    def test_open_case_with_history(self):
        code, out, _ = self.run_main("cover", "49", "6", "3")
        self.assertEqual(code, 0)
        self.assertIn("948 <= C(49,6,3) <= 1035: not known exactly (gap 87)", out)
        self.assertIn("first recorded 2024-12-29, Moshe Milshtein, method: Tabu Search", out)
        self.assertIn("Schoenheim bound, computed here: 948", out)
        self.assertIn("history (3 entries", out)

    def test_exact_case(self):
        _, out, _ = self.run_main("cover", "10", "5", "3")
        self.assertIn("C(10,5,3) = 17: known exactly", out)
        self.assertIn("first recorded 1996-11-14, JCD article", out)
        self.assertIn("newest entry of this size: 1997-01-31, no contributor recorded", out)

    def test_history_below_the_bound_is_flagged(self):
        _, out, _ = self.run_main("cover", "14", "7", "3")
        self.assertIn("no history entry records the size 15", out)
        self.assertIn("errata", out)

    def test_trivial_missing_and_invalid(self):
        self.assertIn("binomial(v,k) = 252", self.run_main("cover", "10", "5", "5")[1])
        self.assertIn("ceiling(v/k) = 2", self.run_main("cover", "10", "5", "1")[1])
        with self.assertRaisesRegex(ljcr.Fail, "not in the database: for k=5, t=3"):
            self.run_main("cover", "8", "5", "3")
        for argv in (("cover", "5", "10", "3"), ("cover", "10", "5"), ("cover", "10", "5", "x"),
                     ("cover", "5000", "5", "3"), ("cover", "10", "5", "3", "--sets")):
            with self.assertRaises(ljcr.Fail, msg=argv):
                self.run_main(*argv)
        self.assertEqual(self.calls, [ljcr.SOURCES["covers"]["url"]])

    def test_find(self):
        _, out, _ = self.run_main("find", "covers", "exact=no")
        self.assertIn("(2 of 5 covering entries (v,k,t) match)", out)
        _, out, _ = self.run_main("find", "covers", "year>=2024", "by~milsh")
        self.assertIn("(1 of 5", out)
        self.assertIn("1 entries whose upper bound has no dated history entry", out)
        for bad in (["v<=10", "v>=20"], ["v=10", "v=11"], ["z=3"], ["by<3"], ["exact=maybe"], ["v="], ["v~3"]):
            with self.assertRaises(ljcr.Fail, msg=bad):
                self.run_main("find", "covers", *bad)

    def test_blocks_are_never_downloaded(self):
        _, out, _ = self.run_main("blocks", "49", "6", "3")
        self.assertIn("4,191,522,340 bytes", out)
        self.assertIn("never downloads", out)
        with self.assertRaisesRegex(ljcr.Fail, "unknown option --file"):
            self.run_main("blocks", "49", "6", "3", "--file", "covers.json")
        self.assertEqual(self.calls, [ljcr.SOURCES["covers"]["url"]])


class Cache(Base):
    def test_built_once_then_reused(self):
        self.run_main("rds", "7", "2", "4", "1")
        self.run_main("rds", "7", "2", "4", "1")
        self.assertEqual(len(self.calls), 1)

    def test_damaged_or_wrong_shape_cache_is_rebuilt(self):
        self.run_main("rds", "7", "2", "4", "1")
        db = ljcr.cache_path("rds")
        db.write_bytes(b"not a database")
        self.assertIn("Lam (1977)", self.run_main("rds", "7", "2", "4", "1")[1])
        db.unlink()
        con = sqlite3.connect(str(db))
        con.execute("CREATE TABLE meta (name TEXT, val TEXT)")
        con.execute("CREATE TABLE data (x INT)")
        con.executemany("INSERT INTO meta VALUES (?, ?)", [("format", ljcr.FORMAT), ("dataset", "rds"), ("rows", "0")])
        con.commit()
        con.close()
        self.assertIn("Lam (1977)", self.run_main("rds", "7", "2", "4", "1")[1])
        self.assertEqual(len(self.calls), 3)

    def test_unverified_download_is_never_cached(self):
        self.fetch.stop()
        with mock.patch.object(ljcr, "fetch", return_value=b"<html>error</html>"):
            with self.assertRaisesRegex(ljcr.Fail, "no usable cached copy"):
                self.run_main("cwm", "13", "9")
        self.fetch.start()
        self.assertFalse((ljcr.cache_path("cwm")).exists())
        self.assertEqual(list(ljcr.CACHE.glob("*.tmp")), [])

    def test_verified_file_of_unexpected_shape_is_not_cached(self):
        for text in (b'{"RDS(7,2,4,1)": {"status": "Maybe"}}', b'{"RDS(7,2,4,1)": {"status": "No"}, '
                     b'"RDS(7,2,4,1)": {"status": "No"}}', b'{"RDS(7,2,4,1)": {"status": "No"}', b'{}',
                     b'{"RDS(7,2,4,1)": {"status": "All", "sets": [[1, 2]]}}'):
            pin("rds", text)
            with mock.patch.object(ljcr, "fetch", return_value=text):
                with self.assertRaises(ljcr.Fail, msg=text):
                    self.run_main("rds", "7", "2", "4", "1")
            self.assertFalse((ljcr.cache_path("rds")).exists())
            self.assertEqual(list(ljcr.CACHE.glob("*.tmp")), [])

    def test_failed_update_keeps_the_previous_copy(self):
        self.run_main("cwm", "13", "9")
        old_blob = ljcr.SOURCES["cwm"]["blob"]
        ljcr.SOURCES["cwm"]["blob"] = "0" * 40   # a newer pin whose download fails
        self.fetch.stop()
        with mock.patch.object(ljcr, "fetch", side_effect=ljcr.Fail("cannot download")):
            with self.assertRaisesRegex(ljcr.Fail, "no usable cached copy for the pinned cwm release"):
                self.run_main("cwm", "13", "9")
            ljcr.SOURCES["cwm"]["blob"] = old_blob
            self.assertIn("Hain (1977)", self.run_main("cwm", "13", "9")[1])

    def test_other_release_builds_its_own_index_after_unlock(self):
        previous = json.loads(body_of("covers"))
        previous["C(49,6,3)"]["size"] = 1036
        previous = json.dumps(previous).encode()

        @contextlib.contextmanager
        def competing_writer(name):
            yield
            with mock.patch.dict(ljcr.SOURCES, covers=dict(ljcr.SOURCES["covers"])):
                pin(name, previous)
                ljcr.build(name, previous)

        with mock.patch.object(ljcr, "lock", competing_writer):
            _, out, _ = self.run_main("cover", "49", "6", "3")
        self.assertIn("948 <= C(49,6,3) <= 1035", out)
        self.assertIn("La Jolla Coverings Repository, 1.2.1,", out)

    def test_two_cold_runs_download_once(self):
        def slow(url, size, tries=3):
            self.calls.append(url)
            time.sleep(0.3)
            return body_of("cwm")
        self.fetch.stop()
        results = []
        with mock.patch.object(ljcr, "fetch", side_effect=slow), contextlib.redirect_stderr(io.StringIO()):
            def count_rows():
                with contextlib.closing(ljcr.dataset("cwm")) as con:
                    results.append(con.execute("SELECT COUNT(*) FROM data").fetchone()[0])

            threads = [threading.Thread(target=count_rows) for _ in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.fetch.start()
        self.assertEqual(results, [5, 5])
        self.assertEqual(len(self.calls), 1)


class DifferenceSets(Base):
    def test_groups_and_complement(self):
        _, out, _ = self.run_main("ds", "16", "6", "2")
        self.assertIn("5 abelian groups of order 16, 3 listed", out)
        self.assertIn("[16]           No: does not exist", out)
        _, out, _ = self.run_main("ds", "7", "4", "2", "--sets")
        self.assertIn("(7,3,1) difference set in the same group", out)
        self.assertIn("0: {0, 1, 3}", out)
        self.assertIn("singleton's complement", self.run_main("ds", "7", "6", "5")[1])
        _, out, _ = self.run_main("ds", "16", "6", "2", "--sets")
        self.assertIn("{(0,0), (1,0)", out)

    def test_g_rep_and_necessary_conditions(self):
        _, out, _ = self.run_main("ds", "36", "15", "6", "--sets")
        self.assertIn("elements written in Z4 x Z3 x Z3", out)
        self.assertIn("checked here: the set shown satisfies the difference equation", out)
        _, out, _ = self.run_main("ds", "13", "4", "1", "--sets")
        self.assertIn("CHECK FAILED here for set 1", out)
        self.assertIn("k(k-1) = 12 differs", self.run_main("ds", "10", "4", "2")[1])
        self.assertIn("Schutzenberger", self.run_main("ds", "22", "7", "2")[1])
        self.assertIn("check Bruck-Ryser-Chowla", self.run_main("ds", "29", "8", "2")[1])

    def test_find(self):
        _, out, _ = self.run_main("find", "ds", "status=Open")
        self.assertIn("[3,9,9]", out)
        _, out, _ = self.run_main("find", "ds", "status=exists", "cyclic=yes")
        self.assertIn("(3 of 8 difference-set rows", out)
        _, out, _ = self.run_main("find", "ds", "group=8,2")
        self.assertIn("(1 of 8", out)
        with self.assertRaises(ljcr.Fail):
            self.run_main("find", "ds", "status=maybe")

    def test_checks(self):
        self.assertTrue(ljcr.satisfies([0, 1, 3], [], [7], 1))
        self.assertFalse(ljcr.satisfies([0, 1, 2], [], [7], 1))
        self.assertFalse(ljcr.satisfies([0, 1, 1], [], [7], 1))
        self.assertTrue(ljcr.satisfies([1, 4], [2, 3], [5], -1))
        self.assertTrue(ljcr.satisfies([1, 4, 5, 6, 7, 10], [0, 2, 8], [13], 0))
        self.assertTrue(ljcr.satisfies([6, 7, 10, 12], [], [14], 1, forbidden=(7, 2)))
        self.assertFalse(ljcr.satisfies([6, 7, 10, 13], [], [14], 1, forbidden=(7, 2)))
        self.assertIsNone(ljcr.satisfies(list(range(3000)), [], [5000], 1))

    def test_relative_signed_and_weighing(self):
        _, out, _ = self.run_main("rds", "7", "2", "4", "1", "--sets")
        self.assertIn("lift a cyclic (7,4,2) difference set", out)
        self.assertIn("0: {6, 7, 10, 12}", out)
        self.assertIn("checked here", out)
        self.assertIn("lambda*n*(m-1)", self.run_main("rds", "7", "2", "4", "2")[1])
        _, out, _ = self.run_main("sds", "5", "4", "-1", "--sets")
        self.assertIn("P = {1, 4}, N = {2, 3}", out)
        _, out, _ = self.run_main("sds", "475", "241", "120", "--sets")
        self.assertIn("[5,95]", out)
        self.assertIn("elements written in Z5 x Z5 x Z19", out)
        self.assertIn("CHECK FAILED", out)   # the fixture keeps only 3 of the 241 elements
        _, out, _ = self.run_main("sds", "18", "13", "4", "--sets")
        self.assertIn("elements written in Z2 x Z3 x Z3", out)
        self.assertIn("not a square", self.run_main("sds", "5", "4", "2")[1])
        _, out, _ = self.run_main("cwm", "39", "9")
        self.assertIn("proper CW(39,9): No", out)
        self.assertIn("exists (as a blow-up of a proper CW(d,9) for d = 13", out)
        self.assertIn("does not exist (no proper", self.run_main("cwm", "16", "16")[1])
        self.assertIn("unknown: the proper case is open", self.run_main("cwm", "112", "36")[1])
        self.assertIn("ljcr.py cwm 13 9", self.run_main("cwm", "13", "3")[1])

    def test_source_needs_no_network(self):
        _, out, _ = self.run_main("source")
        self.assertIn("https://doi.org/10.5281/zenodo.24119701", out)
        self.assertIn("as long as you give attribution and indicate what changes have been made", out)
        self.assertIn("not downloaded yet", out)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
