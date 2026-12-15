# Modified for agent-workbench to test portable cross-references and Windows cache locking.
# The examples adapt teorth/optimizationproblems material. See ../NOTICE.md.
"""Offline tests for optconst.py. Run: python -m unittest discover -s skills/optimization-constants-query/scripts -p 'test_*.py'"""

import contextlib
import email.message
import importlib.util
import io
import json
import tarfile
import tempfile
import threading
import time
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("optconst", Path(__file__).resolve().with_name("optconst.py"))
oc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oc)

SHA = "87b4ebbd426ff8db597a2004cc45da17903bdcf2"
NEWER = "1" * 40
SITE = "https://teorth.github.io/optimizationproblems/constants/"

README = r"""# Optimization Constants in Mathematics

**IMPORTANT NOTE**: one should not blindly use the results on this site.

| Number | Description | Best lower bound | Best upper bound |
| ------ | ----------- | ---------------- | ---------------- |
| [1a](%(s)s1a.html) | Sidon set autocorrelation constant | 1.2802 (1.292*) | 1.5027435 |
| [2](%(s)s2a.html) | Erdős minimum overlap constant | 0.379005 | $\lvert x \rvert \le 2$ |
| [3a](%(s)s3a.html) | Irrationality measure of $\pi$ | $C\_{3a} \ge 2$ | $<7.1$ |
| [3b](%(s)s3b.html) | A row whose page is missing | 1 | 2 |


## Recent progress

- [1a](%(s)s1a.html) **improved lower bound (unverified):** $C\_{1a} \geq 1.292$* by [A. B.](https://example.org/x-31-Dec-2030), 3 Jun 2026; corrected 23 Oct 2026.
- [2](%(s)s2a.html) **solved:** $C_2 = 2$ by S. Jin, 27 Jul 2026.
- [3a](%(s)s3a.html), [1a](%(s)s1a.html) **independently replayed:** the certificates behind
  both bounds, 27 Jul 2026.
- [3a](%(s)s3a.html) **improved lower bound:** by T. Astor (paper coming soon).

## How to cite this repo

Use this BibTeX entry:

```
@misc{optimization-constants-repo,
  title = {Optimization Constants in Mathematics},
  url = {https://github.com/teorth/optimizationproblems}
}
```
""" % {"s": SITE}

CONTRIBUTING = """# Contributing Guidelines

## What constants are appropriate to record here?

Constants with a literature.

## How to Contribute

### Adding a New Constant

1. **Fork the repository**.

### Updating Existing Bounds

1. **Fork the repository** and create a new branch.
3. **Also update the corresponding cell of the table in [README.md](README.md)**.

## Recording bounds

- **The bound tables are histories, not just leaderboards.**

## AI use policy

Use of AI to help prepare submissions is permitted, so long as this is noted in the submission text.
"""

PAGE_1A = r"""# Sidon set autocorrelation constant

## Description of constant

$C\_{1a}$ is the largest constant with
$$
\max_t f*f(t) \ge C_{1a} \Big(\int f\Big)^2, \quad A\_t
$$
See [Erdős problem #30](https://www.erdosproblems.com/30).

## Known upper bounds

| Bound | Reference | Comments |
| ----- | --------- | -------- |
| 1.75 | [MO2009] | first |
| 1.5027435 | [[AT2026]](#AT2026) | %(long)s |

## Known lower bounds

| Bound | Reference | Comments |
| ----- | --------- | -------- |
| 1.28 | [CS2017, Theorem 1] |
| $1.292^\*$ | [PBV2026] | step function with $\lvert x \rvert$ and an escaped \| pipe |

Results should be arranged in chronological order.

## Additional comments and links

- Related: [Erdős Problem #36](https://www.erdosproblems.com/forum/thread/36).
- Further bounds for related constants in [COMMENT2026].

## References

- [MO2009] M. Matolcsi, C. Vinuesa.
  Improved bounds on the supremum of autoconvolutions.
- **[CS2017]** A. Cloninger, S. Steinerberger.
- <a id="AT2026"></a>**[AT2026]** Atris. Records.
- [PBV2026] A. Piterbarg et al.
- [COMMENT2026] Further bounds.
- [UNUSED1999] Never cited.

## Contribution notes

ChatGPT was used to prepare this page.
""" % {"long": "x" * 300}

PAGE_2A = """
## The Erdős minimum overlap constant

## Description of constant

The limit of $M(n)/n$.

## Known upper bounds

| Bound | Reference | Comments |
|-------|-----------|----------|
| 0.38085856 | [Atris] | |

## Known lower bounds

| Bound | Reference | Comments |
|-------|-----------|----------|
| 0.379005 | [W2022] | |

## References

- [Atris] Atris.
- [W2022] E. White.
"""

PAGE_3A = r"""# The irrationality measure of $\pi$

## Description of constant

The irrationality measure $\mu(\pi)$.

## Known upper bounds

| Bound | Reference | Comments |
| ----- | --------- | -------- |
| 7.1 | [B2026] | |

## Known lower bounds

| Bound | Reference | Comments |
| ----- | --------- | -------- |
| 2 | Trivial | |

## Certificate for the bound

```
# not a heading
x = 1
```

## References

- [B2026] Y. Bai.
"""

FILES = {"README.md": README, "CONTRIBUTING.md": CONTRIBUTING, "constants/1a.md": PAGE_1A,
         "constants/2a.md": PAGE_2A, "constants/3a.md": PAGE_3A}


def archive(files=FILES, commit=SHA, top=None, mtime=1793160942):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", format=tarfile.PAX_FORMAT, pax_headers={"comment": commit}) as tf:
        for path, text in files.items():
            data = text.encode("utf-8")
            info = tarfile.TarInfo("%s/%s" % (top or "optimizationproblems-" + commit, path))
            info.size, info.mtime = len(data), mtime
            tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def snap():
    return {"version": 1, "commit": SHA, "date": "2026-10-28T04:15:42Z", "files": dict(FILES)}


def run(fn, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        fn(*args)
    return out.getvalue(), err.getvalue()


class Small(unittest.TestCase):
    def setUp(self):
        self.saved_min = oc.MIN_CONSTANTS
        oc.MIN_CONSTANTS = 3

    def tearDown(self):
        oc.MIN_CONSTANTS = self.saved_min


class Ids(unittest.TestCase):
    def test_forms(self):
        for s in ("9a", "9", " 9A ", "09", "C9", "C_9", "c_{9}", "C_{9a}", r"C\_{9a}", "$C_{9a}$", "constants/9a.md",
                  "https://teorth.github.io/optimizationproblems/constants/9a.html",
                  "https://github.com/teorth/optimizationproblems/blob/main/constants/9a.md"):
            self.assertEqual(oc.page_id(s), "9a", s)
        self.assertEqual(oc.page_id("C_{17b}"), "17b")

    def test_refusals(self):
        for s in ("", "C", "0", "9ab", "12345", "a9", "٣", "９", "9-a", "https://example.org/9a", "A000045"):
            with self.assertRaises(oc.Fail, msg=s):
                oc.page_id(s)


class Markdown(unittest.TestCase):
    def test_unescape_keeps_display_math_code_and_latex(self):
        self.assertEqual(oc.unescape(r"$C\_{9}$ and $d^\*$ and \| and $\\{x\\}$"), r"$C_{9}$ and $d^*$ and | and $\{x\}$")
        self.assertEqual(oc.unescape("$$\nC\\_{9}\n$$ `a\\_b` $\\{x\\}$"), "$$\nC\\_{9}\n$$ `a\\_b` $\\{x\\}$")
        self.assertEqual(oc.unescape("a\x1b[2Jb\x07c\td\ne"), "a[2Jbc\td\ne")      # no terminal control characters

    def test_cells(self):
        self.assertEqual(oc.cells(r"| a \| b | [K] | c |"), [r"a \| b", "[K]", "c"])
        self.assertEqual(oc.cells("| 1.28 | [CS2017] |"), ["1.28", "[CS2017]"])

    def test_fold(self):
        self.assertIn(" erdos minimum", oc.fold("Erdős minimum"))
        self.assertIn(" pi ", oc.fold(r"measure of $\pi$"))
        self.assertNotIn("example", oc.fold("[x](https://example.org/y) z"))

    def test_readme_rows(self):
        rows = oc.readme_rows(README)
        self.assertEqual([(r["label"], r["page"]) for r in rows], [("1a", "1a"), ("2", "2a"), ("3a", "3a"), ("3b", "3b")])
        self.assertEqual(rows[1]["upper"], r"$\lvert x \rvert \le 2$")
        with self.assertRaises(oc.Fail):
            oc.readme_rows("# no table")

    def test_recent_entries(self):
        e = oc.recent_entries(README)
        self.assertEqual([x["ids"] for x in e], [["1a"], ["2a"], ["3a", "1a"], ["3a"]])
        self.assertEqual(e[0]["date"], "2026-10-23")        # the latest date written; not the one in the link
        self.assertEqual(e[0]["kind"], "improved lower bound (unverified)")
        self.assertTrue(e[0]["text"].startswith(r"$C\_{1a} \geq 1.292$*"))
        self.assertIn("both bounds, 27 Jul 2026.", e[2]["text"])   # a continuation line
        self.assertEqual(e[3]["date"], "")

    def test_page(self):
        p = oc.parse_page(PAGE_1A)
        self.assertEqual(p["title"], "Sidon set autocorrelation constant")
        self.assertEqual([r["bound"] for r in p["upper"][0]], ["1.75", "1.5027435"])
        self.assertEqual(p["lower"][0][0], {"bound": "1.28", "ref": "[CS2017, Theorem 1]", "comment": ""})
        self.assertEqual(p["lower"][1], ["Results should be arranged in chronological order."])
        self.assertEqual([k for k, _ in p["references"]],
                         ["MO2009", "CS2017", "AT2026", "PBV2026", "COMMENT2026", "UNUSED1999"])
        self.assertIn("Improved bounds on the supremum", p["references"][0][1])
        self.assertEqual(oc.cited_keys(p) & {"MO2009", "CS2017", "AT2026", "PBV2026", "UNUSED1999"},
                         {"MO2009", "CS2017", "AT2026", "PBV2026"})
        self.assertEqual(oc.parse_page(PAGE_2A)["title"], "The Erdős minimum overlap constant")   # a ## title
        three = oc.parse_page(PAGE_3A)
        self.assertEqual([t for t, _ in three["other"]], ["Certificate for the bound"])
        self.assertIn("# not a heading", three["other"][0][1])
        self.assertEqual([k for k, _ in three["references"]], ["B2026"])

    def test_erdos_numbers(self):
        self.assertEqual(oc.erdos_numbers(PAGE_1A), [30, 36])
        self.assertEqual(oc.erdos_numbers(r"Erd\H{o}s problem 757; erdosproblems.com/forum/thread/52"), [52, 757])


class Commands(Small):
    def setUp(self):
        super().setUp()
        self.data = oc.Data(snap())
        self.saved = oc.LIST_SHOWN, oc.SEARCH_SHOWN

    def tearDown(self):
        oc.LIST_SHOWN, oc.SEARCH_SHOWN = self.saved
        super().tearDown()

    def test_list(self):
        out, _ = run(oc.cmd_list, self.data, False)
        self.assertIn("4 constants (4 rows in the README table)", out)
        self.assertIn("2a   C_2     Erdős minimum overlap constant  [lower 0.379005; upper $\\lvert x \\rvert \\le 2$]", out)
        self.assertIn("3a   C_3a    Irrationality measure of $\\pi$  [lower $C_{3a} \\ge 2$; upper $<7.1$]", out)
        self.assertIn("3b   C_3b    A row whose page is missing  [lower 1; upper 2]  (no page at this commit)", out)
        self.assertIn("commit 87b4ebb of 2026-10-28; the site does not certify these bounds", out)
        oc.LIST_SHOWN = 1
        out, _ = run(oc.cmd_list, self.data, False)
        self.assertIn("(first 1 of 4 shown; --all lists them", out)

    def test_search(self):
        out, _ = run(oc.cmd_search, self.data, ["erdos"], False)
        self.assertIn("2 constants match 'erdos': 1 by name, 1 by definition, 0 elsewhere", out)
        self.assertLess(out.index("2a "), out.index("1a "))
        out, _ = run(oc.cmd_search, self.data, ["pi"], False)
        self.assertIn("3a ", out)
        out, _ = run(oc.cmd_search, self.data, ["minimum overlap"], False)
        self.assertIn("1 constant matches 'minimum overlap'", out)
        out, _ = run(oc.cmd_search, self.data, ["overlap minimum"], False)
        self.assertIn("No constant has every word", out)
        out, _ = run(oc.cmd_search, self.data, ["matolcsi"], False)
        self.assertIn("1a ", out)
        self.assertIn("(page)", out)
        oc.SEARCH_SHOWN = 1
        out, _ = run(oc.cmd_search, self.data, ["erdos"], False)
        self.assertIn("(first 1 of 2 shown; --all lists them", out)
        with self.assertRaises(oc.Fail):
            oc.cmd_search(self.data, ["--", "*"], False)

    def test_show(self):
        out, _ = run(oc.cmd_show, self.data, "1a", False)
        self.assertIn("C_1a (1a): Sidon set autocorrelation constant\npage:    %s1a.html" % SITE, out)
        self.assertIn("source:  https://github.com/teorth/optimizationproblems/blob/%s/constants/1a.md" % SHA, out)
        self.assertIn("best bounds in the README table: lower 1.2802 (1.292*); upper 1.5027435", out)
        self.assertIn("* marks a bound whose verification is currently minimal", out)
        self.assertIn("  $C_{1a}$ is the largest constant with\n  $$\n  \\max_t f*f(t) \\ge C_{1a} \\Big(\\int f\\Big)^2, \\quad A\\_t", out)
        self.assertIn("Known upper bounds (2 rows, in the page's order: oldest first, superseded rows kept):\n  1.75 | [MO2009] | first", out)
        self.assertIn("  $1.292^*$ | [PBV2026] | step function with $\\lvert x \\rvert$ and an escaped | pipe", out)
        self.assertIn("  note: Results should be arranged in chronological order.", out)
        self.assertIn("x" * 200 + "…", out)
        self.assertNotIn("x" * 260, out)
        self.assertIn("2026-10-23 1a  improved lower bound (unverified)", out)
        self.assertIn("Erdős problems this page mentions: #30, #36.", out)
        self.assertIn("python -X utf8 scripts/erdos.py show 30 from the installed erdos-problems-query skill directory", out)
        self.assertIn("References cited in the bounds, definition or comments (5 of 6):", out)
        self.assertIn("  - [COMMENT2026] Further bounds.", out)
        self.assertNotIn("UNUSED1999", out)
        self.assertIn("Contribution notes (how the page was prepared, including AI use):\n  ChatGPT", out)
        self.assertIn("(cut: the end of 1 long upper-bound comment; 1 other reference; --all", out)
        out, _ = run(oc.cmd_show, self.data, "1a", True)
        self.assertIn("x" * 300, out)
        self.assertIn("UNUSED1999", out)
        self.assertNotIn("(cut:", out)
        out, _ = run(oc.cmd_show, self.data, "3a", False)
        self.assertIn("the section 'Certificate for the bound' (4 lines)", out)
        out, _ = run(oc.cmd_show, self.data, "3a", True)
        self.assertIn("Certificate for the bound:\n  ```\n  # not a heading", out)
        out, _ = run(oc.cmd_show, self.data, "3b", False)
        self.assertIn("the repository has no page constants/3b.md at this commit", out)

    def test_unknown_ids(self):
        with self.assertRaises(oc.Fail) as e:
            self.data.known("3c")
        self.assertIn("no constant 3c at commit 87b4ebb (4 constants, 1a to 3b); family 3 has 3a, 3b", str(e.exception))
        with self.assertRaises(oc.Fail) as e:
            self.data.known("91a")
        self.assertNotIn("family", str(e.exception))

    def test_propose(self):
        out, _ = run(oc.cmd_propose, self.data, "1a")
        self.assertIn("To propose a better bound for C_1a (Sidon set autocorrelation constant):", out)
        self.assertIn("now: lower 1.2802 (1.292*); upper 1.5027435", out)
        self.assertIn("- last lower-bound row on the page: $1.292^*$ | [PBV2026]", out)
        self.assertIn("--- CONTRIBUTING.md: Updating Existing Bounds (commit 87b4ebb) ---\n1. **Fork the repository** and "
                      "create a new branch.\n3. **Also update", out)
        self.assertIn("--- CONTRIBUTING.md: AI use policy (commit 87b4ebb) ---\nUse of AI", out)
        self.assertIn("This script submits nothing.", out)
        del self.data.files["CONTRIBUTING.md"]
        out, _ = run(oc.cmd_propose, self.data, "2a")
        self.assertIn("(not found at this commit; read https://github.com/teorth/optimizationproblems/blob/%s/CONTRIBUTING.md)" % SHA, out)

    def test_cite(self):
        out, _ = run(oc.cmd_cite, self.data, "2a")
        self.assertIn("@misc{optimization-constants-repo,\n  title = {Optimization Constants in Mathematics},", out)
        self.assertIn("page: %s2a.html (C_2, Erdős minimum overlap constant)" % SITE, out)


class Archive(Small):
    def test_reads_a_good_archive(self):
        s = oc.read_archive(archive(), "optimizationproblems-" + SHA, SHA)
        self.assertEqual((s["commit"], s["date"]), (SHA, "2026-10-28T04:15:42Z"))
        self.assertEqual(set(s["files"]), set(FILES))

    def test_refuses_bad_archives(self):
        whole = archive()
        for raw, top, sha, why in (
                (whole[:len(whole) // 2], SHA, SHA, "damaged or incomplete"),
                (whole[:-8], SHA, SHA, "damaged or incomplete"),          # the gzip trailer: checksum and length
                (archive(commit=NEWER), NEWER, SHA, "is of commit 1111111, not 87b4ebb"),
                (archive(top="other-top"), SHA, SHA, "holds other-top"),
                (archive({k: v for k, v in FILES.items() if k != "constants/3a.md"}), SHA, SHA, "fewer than the 3"),
                (archive(dict(FILES, **{"README.md": "# none"})), SHA, SHA, "no table of constants"),
                (b"<!doctype html><title>Unicorn</title>", SHA, SHA, "did not send a gzip archive")):
            with self.assertRaises(oc.Fail, msg=why) as e:
                oc.read_archive(raw, "optimizationproblems-" + top, sha)
            self.assertIn(why, str(e.exception))


class Cache(Small):
    """oc.get replaced by canned answers; the cache in a temporary directory."""

    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = oc.CACHE, oc.get
        oc.CACHE = Path(self.tmp.name) / "cache"
        self.calls = []
        self.api, self.raw = SHA, archive()
        self.lock = threading.Lock()
        oc.get = self.get

    def tearDown(self):
        oc.CACHE, oc.get = self.saved
        self.tmp.cleanup()
        super().tearDown()

    def get(self, url, tries=3, timeout=60, limit=None):
        with self.lock:
            self.calls.append(url)
        if url == oc.API:
            if isinstance(self.api, Exception):
                raise self.api
            time.sleep(0.05)
            return json.dumps({"sha": self.api, "commit": {"committer": {"date": "2026-10-28T04:15:42Z"}}}).encode()
        if url in (oc.ARCHIVE % self.api, oc.ARCHIVE % "refs/heads/main"):
            if isinstance(self.raw, Exception):
                raise self.raw
            return self.raw
        raise oc.Fail("cannot reach %s" % url)

    def age(self, seconds):
        state = json.loads((oc.CACHE / "state.json").read_text())
        for k in ("checked", "failed"):
            if k in state:
                state[k] -= seconds
        (oc.CACHE / "state.json").write_text(json.dumps(state))

    def test_cached_then_checked_daily(self):
        s = oc.snapshot()
        self.assertEqual(s["commit"], SHA)
        self.assertEqual(self.calls, [oc.API, oc.ARCHIVE % SHA])
        self.calls.clear()
        oc.snapshot()
        self.assertEqual(self.calls, [])                 # checked less than a day ago
        self.age(86401)
        oc.snapshot()
        self.assertEqual(self.calls, [oc.API])           # same commit: no download
        self.age(86401)
        self.calls.clear()
        self.api, self.raw = NEWER, archive(commit=NEWER)
        self.assertEqual(oc.snapshot()["commit"], NEWER)
        self.assertEqual(self.calls, [oc.API, oc.ARCHIVE % NEWER])

    def test_api_failure_falls_back_to_the_branch_archive(self):
        self.api = oc.Fail("GitHub's API allowance for this address is used up")
        self.raw = archive(top="optimizationproblems-main")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            s = oc.snapshot()
        self.assertEqual(self.calls, [oc.API, oc.ARCHIVE % "refs/heads/main"])
        self.assertIn("API allowance for this address is used up); read the newest commit of main from its archive",
                      err.getvalue())
        self.assertEqual((s["commit"], s["date"]), (SHA, "2026-10-28T04:15:42Z"))   # the date from the archive
        self.assertEqual(oc.read_snapshot()["commit"], SHA)

    def test_unverified_downloads_are_never_cached(self):
        whole = archive()
        for raw in (whole[:-8], archive(commit=NEWER), b"<html>busy</html>"):
            self.raw = raw
            with self.assertRaises(oc.Fail) as e:
                oc.snapshot(force=True)
            self.assertIn("could not download the repository from GitHub", str(e.exception))
            self.assertFalse((oc.CACHE / "snapshot.json").exists())

    def test_failed_refresh_keeps_the_old_copy_and_waits_an_hour(self):
        oc.snapshot()
        self.age(86401)
        self.api = oc.Fail("cannot reach api.github.com")
        self.raw = oc.Fail("cannot reach codeload.github.com")
        self.calls.clear()
        s, err = None, io.StringIO()
        with contextlib.redirect_stderr(err):
            s = oc.snapshot()
        self.assertEqual(s["commit"], SHA)
        self.assertIn("using the cached copy at commit 87b4ebb of 2026-10-28", err.getvalue())
        self.assertEqual(len(self.calls), 2)
        self.calls.clear()
        with contextlib.redirect_stderr(err):
            oc.snapshot()
        self.assertEqual(self.calls, [])                 # within the hour after a failure
        self.assertIn("the last check of GitHub failed 0 minutes ago", err.getvalue())
        self.age(3601)
        with contextlib.redirect_stderr(err):
            oc.snapshot()
        self.assertEqual(len(self.calls), 2)

    def test_explicit_failed_refresh_reports_failure_without_state(self):
        oc.snapshot()
        self.api = oc.Fail("cannot reach api.github.com")
        self.raw = oc.Fail("cannot reach codeload.github.com")
        with patch.object(oc, "save"), self.assertRaisesRegex(oc.Fail, "the check failed"):
            oc.main(["refresh"])
        self.assertEqual(oc.read_snapshot()["commit"], SHA)

    def test_damaged_cache_files_are_treated_as_missing(self):
        oc.CACHE.mkdir(parents=True)
        for text in ("[1]", "{", json.dumps(dict(snap(), files={"README.md": "# none"})),
                     json.dumps(dict(snap(), commit="xyz")), json.dumps(dict(snap(), files=[]))):
            (oc.CACHE / "snapshot.json").write_text(text)
            self.assertIsNone(oc.read_snapshot())
        for state in ("[1]", json.dumps({"checked": 10 ** 309, "commit": SHA}), json.dumps({"checked": "x"})):
            oc.snapshot(force=True)
            (oc.CACHE / "state.json").write_text(state)
            self.calls.clear()
            oc.snapshot()
            self.assertEqual(self.calls, [oc.API], state)

    def test_two_cold_runs_download_once(self):
        results = []
        threads = [threading.Thread(target=lambda: results.append(oc.snapshot()["commit"])) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(results, [SHA, SHA])
        self.assertEqual(self.calls, [oc.API, oc.ARCHIVE % SHA])


class Network(unittest.TestCase):
    """oc.get against a fake urlopen."""

    def setUp(self):
        self.saved = oc.urllib.request.urlopen, oc.time.sleep
        self.sleeps = []
        oc.time.sleep = self.sleeps.append
        self.answers = []

        def urlopen(req, timeout=60):
            answer = self.answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return contextlib.closing(io.BytesIO(answer))
        oc.urllib.request.urlopen = urlopen

    def tearDown(self):
        oc.urllib.request.urlopen, oc.time.sleep = self.saved

    @staticmethod
    def error(code, headers=None, body=b""):
        h = email.message.Message()
        for k, v in (headers or {}).items():
            h[k] = v
        return urllib.error.HTTPError(oc.API, code, "error", h, io.BytesIO(body))

    def test_retries_then_succeeds(self):
        self.answers = [self.error(503), b"ok"]
        self.assertEqual(oc.get(oc.API), b"ok")
        self.assertEqual(self.sleeps, [2])

    def test_reports_instead_of_waiting(self):
        for headers, why in (({"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1795326445"},
                              "allowance for this address is used up (60 requests an hour without a token); it renews at"),
                             ({"Retry-After": "120"}, "retry after at least 120 seconds")):
            self.answers = [self.error(403 if "X-RateLimit-Remaining" in headers else 429, headers)]
            with self.assertRaises(oc.Fail) as e:
                oc.get(oc.API)
            self.assertIn(why, str(e.exception))
            self.assertEqual(self.sleeps, [])

    def test_errors(self):
        self.answers = [self.error(404, body=b'{"message": "Not Found"}')]
        with self.assertRaises(oc.Fail) as e:
            oc.get(oc.API)
        self.assertIn("not found: %s: Not Found" % oc.API, str(e.exception))
        self.answers = [OSError("down")] * 3
        with self.assertRaises(oc.Fail) as e:
            oc.get(oc.API)
        self.assertIn("cannot reach api.github.com: down", str(e.exception))
        self.answers = [b"x" * 11]
        with self.assertRaises(oc.Fail) as e:
            oc.get(oc.API, limit=10)
        self.assertIn("far more than expected", str(e.exception))


class Options(unittest.TestCase):
    def test_refusals_before_any_download(self):
        saved = oc.snapshot
        oc.snapshot = lambda force=False: self.fail("no download for a refused command")
        try:
            for argv in (["show"], ["show", "1a", "2a"], ["show", "x1"], ["show", "1a", "--since", "2026-01-01"],
                         ["list", "x"], ["list", "--al"], ["search"], ["propose"], ["propose", "1a", "2a"],
                         ["propose", "--new"], ["cite", "1a", "2a"], ["cite", "--all"], ["refresh", "now"]):
                with self.assertRaises(oc.Fail, msg=argv):
                    oc.main(argv)
        finally:
            oc.snapshot = saved

    def test_usage(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(oc.main([]), 2)
            self.assertEqual(oc.main(["--help"]), 0)
            self.assertEqual(oc.main(["nonsense"]), 2)
        self.assertIn("optconst.py show ID [--all]", out.getvalue())


if __name__ == "__main__":
    unittest.main()
