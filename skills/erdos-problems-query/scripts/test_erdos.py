"""Tests for erdos.py's parser and filters, offline. Run: python -m unittest discover -s skills/erdos-problems-query/scripts -p 'test_*.py'"""

import base64
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("erdos", Path(__file__).resolve().with_name("erdos.py"))
erdos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(erdos)

SAMPLE = '''- number: "1"
  prize: "$500"
  informal_status:
    state: "disproved"
    last_update: "2025-08-31"
  formal_status:
    state: "Lean"
    last_update: "2026-09-03"
    note: >-
      A folded note
      over two lines.
  status:
    state: "disproved (Lean)"
    last_update: "2026-09-03"
  oeis: ["A276661"]
  formalized:
    state: "yes"
    last_update: "2025-08-31"
  tags: ["number theory", "additive combinatorics"]

- number: "30"
  prize: "$1000"
  informal_status:
    state: "open"
  formal_status:
    state: "unformalized"
    note: "A quoted note (with a colon: here)
      that goes on, \\"quoted\\" inside."
  status:
    state: "open"
    last_update: "2025-08-31"
  oeis: ["A143824", "A227590",
    "A003022", "possible"]
  formalized:
    state: "yes"
  tags: ["number theory", "sidon sets"]
  comments: "Sidon"
'''


class Parser(unittest.TestCase):
    def setUp(self):
        self.saved = sys.modules.get("yaml")
        sys.modules["yaml"] = None   # test the fallback parser, not PyYAML

    def tearDown(self):
        if self.saved is None:
            sys.modules.pop("yaml", None)
        else:
            sys.modules["yaml"] = self.saved

    def test_layout(self):
        p1, p30 = erdos.parse(SAMPLE)
        self.assertEqual(p1["status"], {"state": "disproved (Lean)", "last_update": "2026-09-03"})
        self.assertEqual(p1["formal_status"]["note"], "A folded note over two lines.")
        self.assertEqual(p1["tags"], ["number theory", "additive combinatorics"])
        self.assertEqual(p30["oeis"], ["A143824", "A227590", "A003022", "possible"])
        self.assertEqual(p30["formal_status"]["note"],
                         'A quoted note (with a colon: here) that goes on, "quoted" inside.')
        self.assertEqual(erdos.oeis_ids(p30), ["A143824", "A227590", "A003022"])

    def test_bad_line_is_refused(self):
        with self.assertRaises(erdos.Fail):
            erdos.parse("just text\n")

    def test_a_file_cut_inside_a_list_or_string_is_refused(self):
        cut = SAMPLE[:SAMPLE.index('"A003022", "possible"]')]
        with self.assertRaises(erdos.Fail):
            erdos.parse(cut)
        cut = SAMPLE[:SAMPLE.index('that goes on')]
        with self.assertRaises(erdos.Fail):
            erdos.parse(cut)


class Filters(unittest.TestCase):
    def setUp(self):
        saved, sys.modules["yaml"] = sys.modules.get("yaml"), None
        self.db = {str(p["number"]): p for p in erdos.parse(SAMPLE)}
        if saved is None:
            sys.modules.pop("yaml", None)
        else:
            sys.modules["yaml"] = saved

    def numbers(self, *filters):
        out = []
        real = erdos.line
        erdos.line = lambda p: out.append(p["number"]) or ""
        try:
            import io, contextlib
            with contextlib.redirect_stdout(io.StringIO()):
                erdos.cmd_find(self.db, list(filters))
        finally:
            erdos.line = real
        return out

    def test_open_includes_every_open_state(self):
        self.db["30"]["informal_status"]["state"] = "falsifiable"
        self.db["30"]["status"]["state"] = "falsifiable"
        self.assertEqual(self.numbers("status:open"), ["30"])
        self.assertEqual(self.numbers("status:falsifiable"), ["30"])
        self.db["1"]["informal_status"]["state"] = "open"
        self.db["1"]["status"]["state"] = "open (Lean)"
        self.assertEqual(self.numbers("status:open"), ["1", "30"])
        self.assertEqual(self.numbers("status:open (lean)"), ["1"])

    def test_filters(self):
        self.assertEqual(self.numbers("status:open"), ["30"])
        self.assertEqual(self.numbers("status:disproved"), ["1"])
        self.assertEqual(self.numbers("tag:sidon"), ["30"])
        self.assertEqual(self.numbers("prize", "lean"), ["1", "30"])
        self.assertEqual(self.numbers("prize:1000"), ["30"])
        self.assertEqual(self.numbers("prize:$500"), ["1", "30"])
        with self.assertRaises(erdos.Fail):
            self.numbers("prize:lots")
        self.assertEqual(self.numbers("text:sidon"), ["30"])
        with self.assertRaises(erdos.Fail):
            self.numbers("bogus")


def contents(raw, sha=None):
    blob = b"blob %d\0" % len(raw) + raw
    return json.dumps({"size": len(raw), "sha": sha or hashlib.sha1(blob).hexdigest(),
                       "content": base64.b64encode(raw).decode(), "encoding": "base64"})


class Download(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = erdos.CACHE, erdos.get, sys.modules.get("yaml")
        erdos.CACHE = Path(self.tmp.name)
        sys.modules["yaml"] = None

    def tearDown(self):
        erdos.CACHE, erdos.get = self.saved[0], self.saved[1]
        if self.saved[2] is None:
            sys.modules.pop("yaml", None)
        else:
            sys.modules["yaml"] = self.saved[2]
        self.tmp.cleanup()

    def test_verified_download_is_accepted(self):
        erdos.get = lambda url: contents(SAMPLE.encode())
        self.assertEqual(sorted(erdos.problems()), ["1", "30"])

    def test_a_mismatch_keeps_the_old_cache(self):
        cache = erdos.CACHE / "problems.yaml"
        cache.write_text(SAMPLE)
        os.utime(cache, (0, 0))   # expired
        erdos.get = lambda url: contents(SAMPLE[:200].encode(), sha="0" * 40)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(sorted(erdos.problems()), ["1", "30"])
        self.assertIn("does not match", err.getvalue())
        self.assertEqual(cache.read_text(), SAMPLE)

    def api_down(self, raw=SAMPLE):
        def get(url):
            if "api.github.com" in url:
                raise erdos.Fail("HTTP 403 from %s" % url)
            return raw
        erdos.get = get

    def test_without_the_api_a_short_raw_file_is_refused(self):
        self.api_down()
        with self.assertRaises(erdos.Fail):   # 2 problems cannot be the whole database
            erdos.problems()

    def test_without_the_api_the_old_cache_is_kept(self):
        cache = erdos.CACHE / "problems.yaml"
        cache.write_text(SAMPLE)
        os.utime(cache, (0, 0))   # expired
        self.api_down(raw=SAMPLE.split("\n- number")[0] + "\n")   # a cut-off raw copy
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(sorted(erdos.problems()), ["1", "30"])
        self.assertIn("using the cached database", err.getvalue())
        self.assertEqual(cache.read_text(), SAMPLE)

    def test_an_unverified_copy_is_used_once_and_never_cached(self):
        self.api_down()
        saved, erdos.MIN_PROBLEMS = erdos.MIN_PROBLEMS, 2
        try:
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(sorted(erdos.problems()), ["1", "30"])
        finally:
            erdos.MIN_PROBLEMS = saved
        self.assertIn("unverified copy for this run only", err.getvalue())
        self.assertFalse((erdos.CACHE / "problems.yaml").exists())

    def test_empty_filters_are_refused(self):
        for f in ("prize:", "lean:", "oeis:", "tag:"):
            with self.assertRaises(erdos.Fail):
                erdos.cmd_find({}, [f])

if __name__ == "__main__":
    unittest.main()
