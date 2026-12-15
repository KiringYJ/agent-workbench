"""Offline tests for csplib.py. Run: python -m unittest discover -s skills/csplib-query/scripts -p 'test_*.py'"""

import contextlib
import importlib.util
import io
import json
import os
import re
import tempfile
import threading
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location("csplib", Path(__file__).resolve().with_name("csplib.py"))
csplib = importlib.util.module_from_spec(spec)
spec.loader.exec_module(csplib)

C1, C2 = "1" * 40, "2" * 40

SPEC1 = r"""---
Title:    Car Sequencing
Proposer: Barbara Smith
Category: Scheduling and related problems
---

A number of cars, with $a_1 < a_2$ and the relation $a \*321 b$, as in cite{Gent98, Kis04}.
For a related problem see {prob006}; also [prob077].

<pre>
x<sub>12</sub>	&lt; 2
</pre>

```
fenced &lt; kept
```

<table>
  <tr><td></td><td>Week 1</td></tr>
  <TR><TD>Period 1<TD>0 v 1
</table>

<center>
<figure>
  <img src="assets/k4.png" alt="solution to $K_4$ ">
  <figcaption>A graceful labelling of $K_4$</figcaption>
</figure>
</center>

See [the data](data/data.txt.html), <a href="../prob006/">Golomb</a>, x<sub>i</sub>, and ![pic](assets/p.png).
"""

SPEC6 = """---
Title: Golomb rulers
Proposer:
    - Peter van Beek
    - Özgür Akgün
Category:
    - Combinatorial mathematics
    - Bin packing
---
A Golomb ruler has all different differences. Sensors use them.
"""

SPEC77 = """---
Title: "Stochastic Assignment"
Proposer: David Hemmi, Guido Tack and Mark Wallace
Category: [TimeTabling, Bin Packing]
---
Two-stage stochastic scheduling with cars.
"""

BIB = r"""@comment{ignored}
@article{Kis04,
  author  = {Tam{\'a}s Kis},
  title   = {On the complexity of the car sequencing problem},
  journal = {Operations Research Letters},
  volume  = {32}, number = {4},
  pages   = {331--335},
  year    = {2004},
  doi     = {http://dx.doi.org/10.1016/j.orl.2003.09.003},
}
@inproceedings{Gent98,
  author    = "Gent, Ian P. and Matthie{\ss}en, Lars and Walsh, Toby",
  title     = {Two {R}esults on {Car-sequencing} Problems},
  booktitle = {In Proceedings of CP},
  year      = 1998,
  url       = {http://example.org/a@b},
}
@misc{nodate,
  title = {Undated note},
}
"""

FILES = {
    "Problems/prob001/specification.md": SPEC1,
    "Problems/prob001/models/car.mzn": "include \"globals.mzn\";\n" + "constraint true;\n" * 3,
    "Problems/prob001/models/car.pl": "car :- true.\n",
    "Problems/prob001/models/car.pl.metadata": "---\nType: SICStus Prolog\n---\n",
    "Problems/prob001/models/gen.py": "print(1)\n",
    "Problems/prob001/models/sat.inline.md": "A SAT encoder is [here](https://example.org/sat).\n",
    "Problems/prob001/data/data.txt": "10 5 6\n",
    "Problems/prob001/data/data.txt.metadata": "---\nTitle: Best known results are in [results/result1](../results/result1.md.html)\n---\n",
    "Problems/prob001/data/inst.zip": "PK\x03\x04binary\x00data",
    "Problems/prob001/data/inst.zip.metadata": "---\nTitle: Some instances\nType: MiniZinc\n---\n",
    "Problems/prob001/data/gone.zip.metadata": "---\nType: zip\n---\n",
    "Problems/prob001/references/references.bib": BIB,
    "Problems/prob001/references/notes.inline.md": "See also the ROADEF challenge.\n",
    "Problems/prob001/results/result1.md": "---\nTitle: best known results\n---\n* Instance 4/72: satisfiable\n",
    "Problems/prob001/assets/.gitkeep": "",
    "Problems/prob006/specification.md": SPEC6,
    "Problems/prob006/models/golomb.essence": "find x : int(0..9)\n",
    "Problems/prob006/models/golomb.eprime": "language ESSENCE' 1.0\n",
    "Problems/prob006/models/Golomb.py": "from pycsp3 import *\n",
    "Problems/prob006/models/Golomb.py.metadata": "---\nType: PyCSP3\n---\n",
    "Problems/prob006/models/g.mzn": "int: m;\n",
    "Problems/prob006/models/g.mzn.metadata": "---\nType: Minizinc\n---\n",
    "Problems/prob077/specification.md": SPEC77,
    "Problems/prob077/LICENSE": "MIT License\n\nCopyright (c) 2016\n",
    "Problems/prob077/models/x.cs": "class X {}\n",
    "Problems/prob077/models/x.cs.metadata": "---\nType: or-tools/C#\n---\n",
    "Problems/prob077/models/y.cc": "int main() {}\n",
    "Problems/prob077/models/z.c": "int main;\n",
    "Problems/prob077/models/z.c.metadata": "---\nType: C\n---\n",
    "Problems/prob077/models/w.pl": "w.\n",
    "Problems/prob077/models/w.pl.metadata": "---\nType: SWI-Prolog\n---\n",
    "Languages/MiniZinc/specification.md": "---\nTitle: MiniZinc\nExtensions:\n - mzn\n - dzn\n---\nMiniZinc.\n",
    "Languages/PyCSP3/specification.md": "---\nTitle: PyCSP3\nExtensions: py\n---\n",
    "Languages/Essence/specification.md": "---\nTitle: Essence\nExtensions:\n - essence\n - param\n---\n",
    "Languages/EssencePrime/specification.md": "---\nTitle: EssencePrime\nExtensions:\n - eprime\n---\n",
    "Languages/NuCS/specification.md": "---\nTitle: NuCS\nExtensions:\n---\n",
}


def data_of(text):
    return text.encode("utf-8")


def tree_listing(files):
    entries = [{"path": "Problems", "type": "tree", "sha": "f" * 40}]
    entries += [{"path": p, "type": "blob", "sha": csplib.blob_id(data_of(t)), "size": len(data_of(t))}
                for p, t in files.items()]
    entries.append({"path": "internal/readme.md", "type": "blob", "sha": "e" * 40, "size": 3})
    return {"sha": "x", "truncated": False, "tree": entries}


def index_of(files, commit=C1):
    tree = csplib.tree_files(tree_listing(files))
    texts = {tree[p][0]: files[p] for p in csplib.wanted(tree)}
    return {"version": 1, "commit": commit, "seen": "2026-11-21", "tree": tree, "texts": texts}


def pkt(s):
    b = s.encode()
    return b"%04x" % (len(b) + 4) + b


def advertisement(commit):
    return (pkt("# service=git-upload-pack\n") + b"0000" +
            pkt("%s HEAD\0multi_ack symref=HEAD:refs/heads/main agent=git/x\n" % commit) +
            pkt("%s refs/heads/main\n" % commit) + pkt("%s refs/pull/1/head\n" % ("a" * 40)) + b"0000")


def run(fn, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        fn(*args)
    return out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = (csplib.CACHE, csplib.get, csplib.open_url, csplib.load, csplib.MIN_PROBLEMS,
                      csplib.LIST_SHOWN, csplib.SEARCH_SHOWN, csplib.PRINT_LIMIT, csplib.LARGE)
        csplib.CACHE = Path(self.tmp.name) / "cache"
        csplib.MIN_PROBLEMS = 1
        self.files = dict(FILES)
        self.calls = []

    def tearDown(self):
        (csplib.CACHE, csplib.get, csplib.open_url, csplib.load, csplib.MIN_PROBLEMS,
         csplib.LIST_SHOWN, csplib.SEARCH_SHOWN, csplib.PRINT_LIMIT, csplib.LARGE) = self.saved
        self.tmp.cleanup()

    def serve(self, commit=C1, files=None, raw=None):
        """GitHub answers: the branch list, the tree of COMMIT and raw files (RAW overrides some)."""
        files = self.files if files is None else files
        raw = raw or {}

        def get(url, tries=3, timeout=60, api=False, limit=None):
            self.calls.append(url)
            if url == csplib.REFS:
                return advertisement(commit)
            if url == csplib.TREE % commit:
                self.assertTrue(api)
                return json.dumps(tree_listing(files)).encode()
            prefix = csplib.RAW % (commit, "")
            if url.startswith(prefix):
                path = urllib.parse.unquote(url[len(prefix):])
                if path in raw:
                    return raw[path]
                if path in files:
                    return data_of(files[path])
            raise csplib.Fail("not found: %s" % url)
        csplib.get = get


class Network(unittest.TestCase):
    """open_url against canned HTTP errors."""

    def setUp(self):
        self.saved = csplib.urllib.request.urlopen, csplib.time.sleep
        self.slept = []
        csplib.time.sleep = self.slept.append

    def tearDown(self):
        csplib.urllib.request.urlopen, csplib.time.sleep = self.saved

    def answers(self, *errors):
        todo = list(errors)

        def urlopen(req, timeout=60):
            e = todo.pop(0)
            if isinstance(e, bytes):
                return io.BytesIO(e)
            code, headers, body = e
            raise csplib.urllib.error.HTTPError(req.full_url, code, "x", headers, io.BytesIO(body))
        csplib.urllib.request.urlopen = urlopen

    def test_retry_after_is_honoured(self):
        self.answers((429, {"Retry-After": "7"}, b""), (503, {}, b""), b"ok")
        self.assertEqual(csplib.get("https://raw.githubusercontent.com/x"), b"ok")
        self.assertEqual(self.slept, [7, 4])

    def test_long_waits_and_rate_limits_are_reported(self):
        for err, why in (((429, {"Retry-After": "120"}, b""), "asks to wait 120 seconds"),
                         ((403, {"Retry-After": "30"}, b""), "asks to wait 30 seconds before trying again (HTTP 403)"),
                         ((403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "0"}, b"{}"),
                          "60 API requests an hour from one address is used up until 00:00 UTC"),
                         ((403, {}, b'{"message": "Forbidden by policy"}'), "HTTP 403 from https://api.github.com/x: "
                                                                             "Forbidden by policy"),
                         ((404, {}, b""), "not found")):
            self.answers(err)
            with self.assertRaises(csplib.Fail) as e:
                csplib.get("https://api.github.com/x", api=True)
            self.assertIn(why, str(e.exception))
        self.assertEqual(self.slept, [])

    def test_unreachable_after_bounded_retries(self):
        def urlopen(req, timeout=60):
            raise csplib.urllib.error.URLError("no route")
        csplib.urllib.request.urlopen = urlopen
        with self.assertRaises(csplib.Fail) as e:
            csplib.get("https://github.com/x", tries=2)
        self.assertIn("cannot reach https://github.com/x: no route", str(e.exception))
        self.assertEqual(self.slept, [2])


class Ids(unittest.TestCase):
    def test_forms(self):
        for s in ("6", "006", "prob006", "PROB6", " 6 ", "https://www.csplib.org/Problems/prob006/",
                  "http://www.csplib.org/Problems/prob006", "csplib.org/prob/prob006", "csplib:prob006"):
            self.assertEqual(csplib.pid_of(s), "prob006")
        self.assertEqual(csplib.pid_of("133"), "prob133")

    def test_refusals(self):
        for s in ("", "0", "1000", "prob1x", "٣", "six", "6.0", "-6", "prob 6x"):
            with self.assertRaises(csplib.Fail):
                csplib.pid_of(s)


class Refs(unittest.TestCase):
    def test_main_commit_from_the_advertisement(self):
        refs = csplib.parse_refs(advertisement(C1))
        self.assertEqual(refs["refs/heads/main"], C1)
        self.assertEqual(refs["HEAD"], C1)

    def test_garbage_and_cut_off_answers(self):
        for raw in (b"<html>rate limited</html>", advertisement(C1)[:-30], pkt("# service=other\n") + b"0000"):
            with self.assertRaises(csplib.Fail):
                csplib.parse_refs(raw)


class FrontMatter(unittest.TestCase):
    def test_forms(self):
        f, body = csplib.front_matter(SPEC6)
        self.assertEqual(f["proposer"], ["Peter van Beek", "Özgür Akgün"])
        self.assertEqual(f["category"], ["Combinatorial mathematics", "Bin packing"])
        self.assertTrue(body.startswith("A Golomb ruler"))
        f, _ = csplib.front_matter(SPEC77)
        self.assertEqual(f["title"], ["Stochastic Assignment"])
        self.assertEqual(f["category"], ["TimeTabling", "Bin Packing"])
        f, _ = csplib.front_matter("---\nTitle: Best: a colon\nExtensions:\n---\nx")
        self.assertEqual(f, {"title": ["Best: a colon"], "extensions": []})

    def test_no_or_unclosed_header(self):
        self.assertEqual(csplib.front_matter("Title: x\n"), ({}, "Title: x\n"))
        self.assertEqual(csplib.front_matter("---\nTitle: x\n")[0], {})


class Render(unittest.TestCase):
    def setUp(self):
        _, body = csplib.front_matter(SPEC1)
        self.lines = csplib.render(body, csplib.site_url("prob001"), {"prob006": "Golomb rulers"})
        self.text = "\n".join(self.lines)

    def test_math_cites_and_links(self):
        self.assertIn("$a_1 < a_2$ and the relation $a *321 b$, as in [Gent98, Kis04].", self.text)
        self.assertIn("see prob006 (Golomb rulers); also [prob077].", self.text)
        self.assertIn("[the data](https://www.csplib.org/Problems/prob001/data/data.txt.html)", self.text)
        self.assertIn("Golomb (https://www.csplib.org/Problems/prob006/)", self.text)
        self.assertIn("x_i, and [image: pic: https://www.csplib.org/Problems/prob001/assets/p.png]", self.text)

    def test_code_blocks(self):
        self.assertIn("    x_{12}  < 2", self.lines)          # <pre>: tags applied, entities decoded, tab expanded
        self.assertIn("    fenced &lt; kept", self.lines)      # Markdown code is shown as written

    def test_tables_and_figures(self):
        self.assertIn(" | Week 1", self.lines)
        self.assertIn("Period 1 | 0 v 1", self.lines)
        self.assertIn("[image: solution to $K_4$: https://www.csplib.org/Problems/prob001/assets/k4.png]", self.lines)
        self.assertIn("Caption: A graceful labelling of $K_4$", self.lines)
        self.assertTrue(self.lines[-1])                              # no trailing blank line
        self.assertFalse([line for line in self.lines if re.search(r"<(/?)(t[drh]|pre|img|figure|center)", line, re.I)])
        blank_runs = sum(1 for a, b in zip(self.lines, self.lines[1:]) if not a and not b)
        self.assertEqual(blank_runs, 0)


class Types(Base):
    def setUp(self):
        super().setUp()
        self.index = index_of(self.files)
        self.langs = csplib.languages(self.index)

    def kind(self, path):
        return csplib.describe(self.index, path, self.langs)[0]

    def test_metadata_then_extension(self):
        self.assertEqual(self.kind("Problems/prob001/models/car.pl"), "SICStus Prolog")
        self.assertEqual(self.kind("Problems/prob001/models/car.mzn"), "MiniZinc")
        self.assertEqual(self.kind("Problems/prob006/models/golomb.eprime"), "EssencePrime")
        self.assertEqual(self.kind("Problems/prob001/models/gen.py"), "py")     # not taken to be PyCSP3
        self.assertEqual(self.kind("Problems/prob077/models/y.cc"), "cc")
        self.assertEqual(csplib.describe(self.index, "Problems/prob001/data/inst.zip", self.langs),
                         ("MiniZinc", "Some instances"))

    def test_language_matching(self):
        def m(q, kind):
            return csplib.type_matcher(q, self.langs)(kind)
        self.assertTrue(m("prolog", "SICStus Prolog") and m("prolog", "SWI-Prolog") and m("Prolog", "B-Prolog"))
        self.assertTrue(m("minizinc", "Minizinc") and m("mzn", "MiniZinc") and m("mzn", "Minizinc"))
        self.assertTrue(m("c", "C") and m("c#", "or-tools/C#") and m("or-tools", "or-tools/C#"))
        self.assertFalse(m("c", "or-tools/C#") or m("c", "Comet") or m("c", "cc"))
        self.assertFalse(m("essence", "EssencePrime") or m("python", "PyCSP3"))
        with self.assertRaises(csplib.Fail):
            csplib.type_matcher(" ", self.langs)

    def test_problem_files(self):
        files, notes, other = csplib.problem_files(self.index, "prob001")
        self.assertEqual(files["data"], ["Problems/prob001/data/data.txt", "Problems/prob001/data/inst.zip"])
        self.assertEqual(notes["models"], ["Problems/prob001/models/sat.inline.md"])
        self.assertEqual(files["assets"], [])                      # .gitkeep is hidden
        self.assertEqual(csplib.problem_files(self.index, "prob077")[2], ["Problems/prob077/LICENSE"])
        self.assertNotIn("Problems/prob001/data/gone.zip.metadata", csplib.wanted(self.index["tree"]))


class Refresh(Base):
    def test_verified_download_is_cached_and_reused(self):
        self.serve()
        index = csplib.load()
        self.assertEqual(index["commit"], C1)
        self.assertEqual(sorted(csplib.problems(index)), ["prob001", "prob006", "prob077"])
        self.assertEqual(sum(1 for u in self.calls if u.startswith("https://api.github.com")), 1)
        self.calls.clear()
        csplib.load()
        self.assertEqual(self.calls, [])                   # checked within the week: no request
        state = json.loads((csplib.CACHE / "state.json").read_text())
        state["checked"] = 0
        (csplib.CACHE / "state.json").write_text(json.dumps(state))
        csplib.load()
        self.assertEqual(self.calls, [csplib.REFS])        # same commit: no API request, no download

    def test_new_commit_fetches_only_changed_files(self):
        self.serve()
        csplib.load()
        (csplib.CACHE / "state.json").write_text(json.dumps({"checked": 0}))
        self.files["Problems/prob006/specification.md"] = SPEC6.replace("Sensors", "Radio astronomy")
        self.calls.clear()
        self.serve(commit=C2)
        index = csplib.load()
        self.assertEqual(index["commit"], C2)
        raw = [u for u in self.calls if u.startswith("https://raw.githubusercontent.com")]
        self.assertEqual(raw, [csplib.RAW % (C2, "Problems/prob006/specification.md")])
        self.assertIn("Radio astronomy", csplib.problems(index)["prob006"]["body"])

    def test_unverified_files_are_never_cached(self):
        path = "Problems/prob006/specification.md"
        for bad, why in ((data_of(SPEC6.replace("Golomb", "Gxlomb")), "does not match"),
                         (data_of(SPEC6)[:-5], "does not match")):
            (csplib.CACHE / "state.json").unlink() if (csplib.CACHE / "state.json").exists() else None
            self.serve(raw={path: bad})
            with self.assertRaises(csplib.Fail) as e:
                csplib.load()
            self.assertIn(why, str(e.exception))
            self.assertFalse((csplib.CACHE / "index.json").exists())

    def test_bad_trees_are_refused(self):
        def tree_get(listing):
            def get(url, tries=3, timeout=60, api=False, limit=None):
                return advertisement(C1) if url == csplib.REFS else json.dumps(listing).encode()
            return get
        for listing in (dict(tree_listing(self.files), truncated=True), {"message": "Not Found"}, [1, 2]):
            (csplib.CACHE / "state.json").unlink() if (csplib.CACHE / "state.json").exists() else None
            csplib.get = tree_get(listing)
            with self.assertRaises(csplib.Fail) as e:
                csplib.load()
            self.assertIn("whole file tree", str(e.exception))
        csplib.MIN_PROBLEMS = 5
        (csplib.CACHE / "state.json").unlink()
        self.serve()
        with self.assertRaises(csplib.Fail) as e:
            csplib.load()
        self.assertIn("fewer than 5 problem specifications", str(e.exception))

    def test_failed_refresh_keeps_the_old_index(self):
        self.serve()
        csplib.load()
        (csplib.CACHE / "state.json").write_text(json.dumps({"checked": 0}))

        def offline(url, tries=3, timeout=60, api=False, limit=None):
            self.calls.append(url)
            raise csplib.Fail("cannot reach github.com")
        csplib.get = offline
        self.calls.clear()
        out, err = run(csplib.load)
        self.assertIn("could not check GitHub for a newer CSPLib commit (cannot reach github.com); using the "
                      "cached copy of commit 1111111", err)
        out, err = run(csplib.load)                        # the failure is remembered for a day
        self.assertIn("the next attempt is after", err)
        self.assertEqual(self.calls, [csplib.REFS])
        state = json.loads((csplib.CACHE / "state.json").read_text())
        state["checked"] -= 86401
        (csplib.CACHE / "state.json").write_text(json.dumps(state))
        self.serve()
        self.assertEqual(run(csplib.load)[1], "")          # a day later: checked again, and fine

    def test_without_an_index_every_run_tries(self):
        csplib.CACHE.mkdir(parents=True)
        (csplib.CACHE / "state.json").write_text(json.dumps({"checked": time.time(), "error": "offline"}))
        self.serve()
        self.assertEqual(csplib.load()["commit"], C1)

    def test_unwritable_cache_is_reported(self):
        csplib.CACHE.parent.mkdir(parents=True, exist_ok=True)
        csplib.CACHE.write_text("a file, not a directory")
        self.serve()
        with self.assertRaises(csplib.Fail) as e:
            csplib.load()
        self.assertIn("cannot use the cache directory", str(e.exception))

    def test_no_cache_and_no_network(self):
        csplib.get = lambda *a, **k: (_ for _ in ()).throw(csplib.Fail("cannot reach github.com"))
        with self.assertRaises(csplib.Fail) as e:
            csplib.load()
        self.assertIn("The first run needs internet access", str(e.exception))

    def test_damaged_or_wrong_shaped_cache_is_treated_as_missing(self):
        self.serve()
        csplib.CACHE.mkdir(parents=True)
        for junk in ("[1]", "{\"version\": 1}", "not json", json.dumps(dict(index_of(self.files), texts={}))):
            (csplib.CACHE / "index.json").write_text(junk)
            (csplib.CACHE / "state.json").write_text("{\"checked\": 1e400}")
            self.assertEqual(csplib.load()["commit"], C1)

    def test_two_cold_runs_download_once(self):
        self.serve()
        slow = csplib.get

        def get(url, **kw):
            time.sleep(0.05)
            return slow(url, **kw)
        csplib.get = get
        threads = [threading.Thread(target=csplib.load) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(self.calls.count(csplib.REFS), 1)

    def test_unchanged_commit_updates_the_date(self):
        self.serve()
        index = csplib.load()
        index["seen"] = "2026-01-01"
        (csplib.CACHE / "index.json").write_text(json.dumps(index))
        (csplib.CACHE / "state.json").write_text(json.dumps({"checked": 0}))
        self.assertNotEqual(csplib.load()["seen"], "2026-01-01")


class Commands(Base):
    def setUp(self):
        super().setUp()
        self.index = index_of(self.files)
        csplib.load = lambda: self.index
        self.serve()

    def test_list_and_filters(self):
        out, _ = run(csplib.cmd_list, [], None, None, False, False)
        self.assertIn("3 of CSPLib's 3 problems:\nprob001  Car Sequencing  (Scheduling and related problems; Barbara Smith)", out)
        out, _ = run(csplib.cmd_list, [], "bin packing", None, False, False)   # both spellings
        self.assertIn("prob006", out)
        self.assertIn("prob077", out)
        out, _ = run(csplib.cmd_list, [], None, "prolog", False, False)
        self.assertIn("prob001  Car Sequencing", out)
        self.assertIn("[car.pl]", out)
        self.assertIn("prob077  Stochastic Assignment  (TimeTabling; Bin Packing; David Hemmi, Guido Tack and "
                      "Mark Wallace)  [w.pl]", out)
        for args, why in (([], "zzz", None), "no category matches 'zzz'"), \
                         (([], None, "cobol"), "no model has a type matching 'cobol'"):
            with self.assertRaises(csplib.Fail) as e:
                csplib.cmd_list(*args, False, False)
            self.assertIn(why, str(e.exception))

    def test_search_titles_first_and_caps(self):
        out, _ = run(csplib.cmd_list, ["car"], None, None, False, True)
        self.assertIn("2 of CSPLib's 3 problems match 'car': 1 by title, then 1 by proposer, category or "
                      "specification.\nprob001", out)
        self.assertIn("prob077  Stochastic Assignment", out)
        self.assertIn("      Two-stage stochastic scheduling with cars.", out)
        out, _ = run(csplib.cmd_list, ["all different"], None, None, False, True)
        self.assertIn("prob006", out)
        out, _ = run(csplib.cmd_list, ["different all"], None, None, False, True)
        self.assertIn("No CSPLib problem matches", out)
        out, _ = run(csplib.cmd_list, ["sens"], None, None, False, True)
        self.assertIn("prob006", out)                      # a word matches at the start of a word
        out, _ = run(csplib.cmd_list, ["ensors"], None, None, False, True)
        self.assertIn("No CSPLib problem matches", out)
        out, _ = run(csplib.cmd_list, ["ozgur"], None, None, False, True)
        self.assertIn("1 of CSPLib's 3 problems match 'ozgur'", out)    # a proposer, accents ignored
        csplib.SEARCH_SHOWN = 1
        out, _ = run(csplib.cmd_list, ["car"], None, None, False, True)
        self.assertIn("(first 1 of 2 shown; --all lists them", out)
        out, _ = run(csplib.cmd_list, ["car"], None, None, True, True)
        self.assertNotIn("first 1 of 2", out)

    def test_show(self):
        out, _ = run(csplib.cmd_show, "prob001", False)
        self.assertTrue(out.startswith("prob001  Car Sequencing\nProposed by Barbara Smith\n"
                                       "Category: Scheduling and related problems\nhttps://www.csplib.org/Problems/prob001/\n"))
        self.assertIn("Files: 3 model files (MiniZinc 1, py 1, SICStus Prolog 1); 2 data files; 1 results file; "
                      "references.bib.", out)
        self.assertIn("@misc{csplib:prob001,\ntitle = {{CSPLib} Problem 001: Car Sequencing},\nauthor = {Barbara Smith},\n"
                      "editor = {Jefferson, Christopher and Miguel, Ian and Hnich, Brahim and Walsh, Toby and Gent, Ian P.},\n"
                      "booktitle = {{CSPLib}: A problem library for constraints},\n"
                      "howpublished = {\\url{http://www.csplib.org/Problems/prob001}}\n}", out)
        self.assertIn("CSPLib is licensed under CC BY 4.0", out)
        out, _ = run(csplib.cmd_show, "prob077", False)
        self.assertIn("own LICENSE file (MIT License)", out)
        self.assertIn("author = {David Hemmi, Guido Tack and Mark Wallace}", out)
        with self.assertRaises(csplib.Fail) as e:
            csplib.cmd_show("prob002", False)
        self.assertIn("CSPLib has no problem prob002", str(e.exception))
        self.assertIn("numbered from 1 to 77 with gaps", str(e.exception))

    def test_files(self):
        out, _ = run(csplib.cmd_files, "prob001", ["models", "data", "results", "references"], None)
        self.assertIn("models: 3 files\n  models/car.mzn", out)
        self.assertIn("note (sat.inline.md):\n    A SAT encoder is [here](https://example.org/sat).", out)
        self.assertIn("Best known results are in [results/result1](https://www.csplib.org/Problems/prob001/results/result1.md.html)", out)
        self.assertIn("results/result1.md", out)
        self.assertIn("best known results", out)                     # a Markdown file's own title
        self.assertNotIn("gone.zip", out)
        out, _ = run(csplib.cmd_files, "prob001", ["models", "data"], "minizinc")
        self.assertIn("models: 3 files, 1 of type 'minizinc'\n  models/car.mzn", out)
        self.assertIn("data: 2 files, 1 of type 'minizinc'\n  data/inst.zip", out)
        self.assertNotIn("note", out)
        out, _ = run(csplib.cmd_files, "prob077", ["models"], None)
        self.assertIn("other: LICENSE (", out)

    def test_get_prints_text_and_refuses_binary(self):
        out, _ = run(csplib.cmd_get, "prob001", "car.mzn", None, False, False)
        self.assertIn("prob001/models/car.mzn at commit 1111111", out)
        self.assertIn("type MiniZinc (checked against its blob id)", out)
        self.assertIn("https://github.com/csplib/csplib/blob/%s/Problems/prob001/models/car.mzn" % C1, out)
        self.assertIn('include "globals.mzn";', out)
        for name, why in (("inst.zip", "binary file"), ("nothing.txt", "has no file 'nothing.txt'"),
                          ("../prob006/models/g.mzn", "not a file of prob001"), ("assets/.gitkeep", "not a file")):
            with self.assertRaises(csplib.Fail) as e:
                csplib.cmd_get("prob001", name, None, False, False)
            self.assertIn(why, str(e.exception))
        csplib.PRINT_LIMIT = 10
        with self.assertRaises(csplib.Fail) as e:
            csplib.cmd_get("prob001", "models/car.mzn", None, False, False)
        self.assertIn("save it with --out DIR", str(e.exception))

    def test_get_cut_off_file_is_refused(self):
        self.serve(raw={"Problems/prob001/models/car.mzn": b"include"})
        with self.assertRaises(csplib.Fail) as e:
            csplib.cmd_get("prob001", "car.mzn", None, False, False)
        self.assertIn("does not match GitHub's blob id", str(e.exception))

    def test_get_saves_checked_files(self):
        body = data_of(self.files["Problems/prob001/data/inst.zip"])
        answers = [body, body[:-3]]

        def opener(url, tries=3, timeout=60, api=False):
            self.calls.append(url)
            return io.BytesIO(answers.pop(0))
        csplib.open_url = opener
        out_dir = Path(self.tmp.name) / "out"
        out, _ = run(csplib.cmd_get, "prob001", "data/inst.zip", str(out_dir), False, False)
        self.assertEqual((out_dir / "inst.zip").read_bytes(), body)
        self.assertIn("saved %s" % (out_dir / "inst.zip"), out)
        with self.assertRaises(csplib.Fail) as e:
            csplib.cmd_get("prob001", "data/inst.zip", str(out_dir), False, False)
        self.assertIn("exists already", str(e.exception))
        sha = self.index["tree"]["Problems/prob001/data/inst.zip"][0]
        (csplib.CACHE / "files" / sha).unlink()
        other = Path(self.tmp.name) / "other"
        with self.assertRaises(csplib.Fail) as e:
            csplib.cmd_get("prob001", "data/inst.zip", str(other), False, False)
        self.assertIn("Nothing was saved", str(e.exception))
        self.assertEqual(list(other.iterdir()), [])                 # no partial file left
        csplib.LARGE = 5
        with self.assertRaises(csplib.Fail) as e:
            csplib.cmd_get("prob001", "data/inst.zip", str(other), False, False)
        self.assertIn("add --large", str(e.exception))

    def test_get_saves_cached_file_without_network(self):
        filename = "models/car.mzn"
        run(csplib.cmd_get, "prob001", filename, None, False, False)
        dest = Path(self.tmp.name) / "save"
        with mock.patch.object(csplib, "open_url", side_effect=AssertionError("unexpected download")):
            run(csplib.cmd_get, "prob001", filename, str(dest), False, False)
        self.assertEqual((dest / "car.mzn").read_bytes(), data_of(self.files["Problems/prob001/" + filename]))

    def test_get_preserves_a_concurrently_created_destination(self):
        dest = Path(self.tmp.name) / "save" / "car.mzn"
        link = os.link

        def with_competing_writer(tmp, path):
            dest.write_text("user content")
            return link(tmp, path)

        model = self.files["Problems/prob001/models/car.mzn"]
        with mock.patch.object(csplib, "open_url", return_value=io.BytesIO(data_of(model))):
            with mock.patch.object(csplib.os, "link", side_effect=with_competing_writer):
                with self.assertRaisesRegex(csplib.Fail, "exists already"):
                    csplib.cmd_get("prob001", "models/car.mzn", str(dest.parent), False, False)
        self.assertEqual(dest.read_text(), "user content")
        self.assertEqual(list(dest.parent.iterdir()), [dest])

    def test_references(self):
        out, _ = run(csplib.cmd_files, "prob001", ["references"], None)
        self.assertIn("references/references.bib", out)
        self.assertIn("See also the ROADEF challenge.", out)
        out, _ = run(csplib.cmd_get, "prob001", "references/references.bib", None, False, False)
        self.assertIn("@article{Kis04,", out)


class Options(unittest.TestCase):
    def test_refusals(self):
        for argv in (["show"], ["show", "6", "7"], ["list", "golomb"], ["search"], ["show", "6", "--bib"],
                     ["list", "--category", "a", "--category", "b"], ["search", "x", "--language"],
                     ["show", "6", "--raw"], ["get", "6"], ["search", "x", "--proposer", "smith"],
                     ["files", "6", "widgets"], ["files", "6", "models", "models"], ["files"],
                     ["search", "x", "--category", " "], ["show", "6", "--every"], ["show", "6", "--out", "d"]):
            with self.assertRaises(csplib.Fail, msg=argv):
                csplib.main(argv)

    def test_usage(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(csplib.main([]), 2)
            self.assertEqual(csplib.main(["refs", "6"]), 2)
            self.assertEqual(csplib.main(["--help"]), 0)
        self.assertIn("csplib.py show N", out.getvalue())


if __name__ == "__main__":
    unittest.main()
