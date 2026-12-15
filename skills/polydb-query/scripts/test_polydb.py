"""Offline tests for polydb.py with canned answers. Run: python -m unittest discover -s skills/polydb-query/scripts -p 'test_*.py'"""

import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

spec = importlib.util.spec_from_file_location("polydb", Path(__file__).resolve().with_name("polydb.py"))
polydb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(polydb)

COLLECTIONS = {"Polytopes.Lattice.Reflexive": "Reflexive polytopes in dimension 4.",
               "Polytopes.Lattice.SmoothReflexive": "Smooth reflexive lattice polytopes. More text.",
               "Matroids.Small": "Small matroids."}


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        polydb.main(list(argv))
    return out.getvalue()


class Queries(unittest.TestCase):
    def test_filters_become_mongo(self):
        q = polydb.build_query(["DIM=4", "N_VERTICES>8", "N_VERTICES<=12", "SMOOTH=true", "NAME=abc"], None)
        self.assertEqual(q, {"DIM": 4, "N_VERTICES": {"$gt": 8, "$lte": 12}, "SMOOTH": True, "NAME": "abc"})
        self.assertEqual(polydb.build_query(["DIM=4"], '{"F_VECTOR.0": 6}'), {"F_VECTOR.0": 6, "DIM": 4})

    def test_bad_filters(self):
        for f, q in ((["DIM"], None), (["DIM>x"], None), (["DIM>true"], None), (["DIM=4", "DIM=5"], None),
                     (["DIM=4", "DIM>3"], None), (["DIM>=4", "DIM>=3"], None), (["DIM>=3"], '{"DIM":{"$gte":4}}'),
                     ([], "{bad"), ([], "[1]"), ([], '{"DIM":NaN}'), ([], '{"DIM":4,"DIM":5}')):
            with self.assertRaises(polydb.Fail):
                polydb.build_query(f, q)

    def test_json_error_bodies(self):
        for code, body in ((503, b'[]'), (400, b'{"detail": ["bad filter"]}'), (504, b'<html>timeout</html>')):
            response = HTTPError(polydb.BASE, code, 'simulated', {}, io.BytesIO(body))
            with self.assertRaisesRegex(polydb.Fail, 'HTTP %d' % code), patch.object(polydb.urllib.request, 'urlopen',
                                                                                   side_effect=response):
                polydb.get_json('/find/Test', {'query': '{}'}, tries=1)


class Offline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = polydb.CACHE, polydb.get_json
        polydb.CACHE = Path(self.tmp.name)
        (polydb.CACHE / "collections.json").write_text(json.dumps(COLLECTIONS))
        self.calls = []

        def fake(path, params=None):
            self.calls.append((path, params))
            if path.startswith("/find_one/"):
                return {"_id": "F.4D.0000", "DIM": 4, "N_VERTICES": 11, "F_VECTOR": [11, 27, 24, 8]}
            if path.startswith("/count/"):
                return 124
            if path.startswith("/find/"):   # like the server: at most 10 per request
                objs = [{"_id": "F.4D.%04d" % i, "N_VERTICES": 11} for i in range(25)]
                return objs[params["skip"]:params["skip"] + min(params["limit"], 10)]
            if path.startswith("/distinct/"):
                return [4, 6, 8]
            if path.startswith("/id/"):
                return {"_id": "F.3D.0001", "N_VERTICES": 6, "F_VECTOR": [6, 9, 5]}
            raise polydb.Fail("unexpected call %s" % path)
        polydb.get_json = fake

    def tearDown(self):
        polydb.CACHE, polydb.get_json = self.saved
        self.tmp.cleanup()

    def test_collection_names(self):
        self.assertEqual(polydb.collection("Reflexive"), "Polytopes.Lattice.Reflexive")   # last part, exactly
        self.assertEqual(polydb.collection("smoothreflexive"), "Polytopes.Lattice.SmoothReflexive")
        with self.assertRaises(polydb.Fail):
            polydb.collection("Lattice")   # ambiguous
        with self.assertRaises(polydb.Fail):
            polydb.collection("Nope")

    def test_find_caps_and_reports_total(self):
        out = run("find", "SmoothReflexive", "DIM=4", "--fields", "N_VERTICES", "--limit", "2")
        self.assertIn("F.4D.0000", out)
        self.assertIn("(1-2 of 124 matching objects", out)
        self.assertIn("more with --skip 2", out)
        params = next(prm for path, prm in self.calls if path.startswith("/find/"))
        self.assertEqual(params["limit"], 2)
        self.assertEqual(json.loads(params["query"]), {"DIM": 4})
        self.assertEqual(json.loads(params["projection"]), {"N_VERTICES": 1, "_id": 1})
        for bad in (["--limit", "1000"], ["--limit", "0"], ["--skip", "-1"], ["--limit", "x"]):
            with self.assertRaises(polydb.Fail):
                run("find", "SmoothReflexive", *bad)
        self.assertIn("no objects at --skip 150; 124 total matches", run("find", "SmoothReflexive", "--skip", "150"))
        with self.assertRaisesRegex(polydb.Fail, "top-level"):
            run("find", "SmoothReflexive", "--fields", "F_VECTOR.0")

    def test_missing_positionals_are_rejected_before_network(self):
        for args in (("count", "--query", "{}"), ("find", "--limit", "5"),
                     ("distinct", "SmoothReflexive", "--query", "{}"), ("get", "SmoothReflexive", "--save", "out.json")):
            with self.assertRaises(polydb.Fail):
                run(*args)
        self.assertEqual(self.calls, [])

    def test_find_pages_past_ten(self):
        out = run("find", "SmoothReflexive", "DIM=4", "--limit", "18")
        self.assertIn("F.4D.0017", out)
        self.assertNotIn("F.4D.0018", out)
        self.assertIn("(1-18 of 124 matching objects", out)
        finds = [prm for path, prm in self.calls if path.startswith("/find/")]
        self.assertEqual([(f["skip"], f["limit"]) for f in finds], [(0, 10), (10, 8)])
        self.assertTrue(all(json.loads(f["sort"]) == {"_id": 1} for f in finds))
        self.calls.clear()
        out = run("find", "SmoothReflexive", "DIM=4", "--limit", "100", "--skip", "20")
        self.assertIn("(21-25 of 124", out)       # a short page ends the paging
        self.assertEqual(len([1 for path, _ in self.calls if path.startswith("/find/")]), 1)

    def test_count_distinct_get(self):
        self.assertIn("124 objects in Polytopes.Lattice.SmoothReflexive", run("count", "SmoothReflexive", "DIM=4"))
        self.assertIn("(3 distinct values of N_VERTICES)", run("distinct", "SmoothReflexive", "N_VERTICES"))
        out = run("get", "SmoothReflexive", "F.3D.0001", "--fields", "F_VECTOR")
        self.assertIn('"F_VECTOR"', out)
        self.assertNotIn("N_VERTICES", out)
        out = run("get", "SmoothReflexive", "F.3D.0001", "--fields", "PRISM_BASE")
        self.assertEqual(json.loads(out), {"_id": "F.3D.0001"})
        path = Path(self.tmp.name) / "obj.json"
        run("get", "SmoothReflexive", "F.3D.0001", "--save", str(path))
        self.assertEqual(json.loads(path.read_text())["_id"], "F.3D.0001")
        with self.assertRaisesRegex(polydb.Fail, "cannot save"):
            run("get", "SmoothReflexive", "F.3D.0001", "--save", str(path))

    def test_unknown_field_warns(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            run("count", "SmoothReflexive", "NOFIELD=1")
        self.assertIn("NOFIELD is not a field of a sample object", err.getvalue())
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            run("count", "SmoothReflexive", "--query", '{"F_VECTOR.0": 11}')
        self.assertEqual(err.getvalue(), "")   # a dotted path into a known field is fine

    def test_failed_save_can_be_retried(self):
        path = polydb.CACHE / "object.json"
        write_text = Path.write_text

        def partial_write(draft, text, **kwargs):
            write_text(draft, text[:16], **kwargs)
            raise OSError("simulated partial write")

        args = ("get", "SmoothReflexive", "F.3D.0001", "--save", str(path))
        with patch.object(Path, "write_text", autospec=True, side_effect=partial_write):
            with self.assertRaisesRegex(polydb.Fail, "cannot save"):
                run(*args)
        self.assertFalse(path.exists())
        run(*args)
        self.assertEqual(json.loads(path.read_text())["_id"], "F.3D.0001")

    def test_collections_listing(self):
        out = run("collections", "smooth")
        self.assertIn("Polytopes.Lattice.SmoothReflexive", out)
        self.assertIn("(1 collections)", out)

    def test_cache_rebuilds_entries_with_invalid_shapes(self):
        coll = "Polytopes.Lattice.SmoothReflexive"
        catalog = polydb.CACHE / "collections.json"
        catalog.write_text(json.dumps({coll: 42}))

        def collection_metadata(path, params=None):
            if path == "/collections/Polytopes":
                return [coll]
            if path == "/collection/" + coll:
                return {"description": "Smooth reflexive lattice polytopes"}
            return []

        with patch.object(polydb, "get_json", side_effect=collection_metadata):
            self.assertIn("(1 collections)", run("collections"))
        self.assertIsInstance(json.loads(catalog.read_text())[coll], str)

        fields = polydb.CACHE / ("fields-%s.json" % coll)
        fields.write_text("[{}]")
        self.assertIn("124 objects", run("count", "SmoothReflexive", "DIM=4"))
        self.assertIn("DIM", json.loads(fields.read_text()))


if __name__ == "__main__":
    unittest.main()
