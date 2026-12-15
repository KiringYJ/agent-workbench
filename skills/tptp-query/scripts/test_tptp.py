# Modified for Agent Workbench: exercise concurrent cache refreshes on Windows as well as POSIX.
"""Offline tests for tptp.py with synthetic pages in the shapes of the TPTP web viewer and TPTP2T
(no network). Run: python -m unittest discover -s skills/tptp-query/scripts -p 'test_*.py'"""

import contextlib
import email.message
import gzip
import importlib.util
import io
import json
import os
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location("tptp", Path(__file__).resolve().with_name("tptp.py"))
tptp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tptp)

SEP = "%" + "-" * 78

PUZ = """%s
%% File     : PUZ001+1 : TPTP v10.0.0. Released v2.0.0.
%% Domain   : Puzzles
%% Problem  : Dreadbury Mansion
%% Refs     : [Pel86] Pelletier (1986), Seventy-five Problems
%% Names    : Pelletier 55 [Pel86]

%% Status   : Theorem
%% Rating   : 0.11 v10.0.0, 0.09 v9.1.0
%% Comments : Also known as "Who killed Aunt Agatha" & <more>
%s
%%----Include axioms
include('Axioms/PUZ001+0.ax').
%%$static(x,include('Axioms/NOT001+0.ax'))
fof(pel55,conjecture,
    killed(agatha,agatha) ).

fof(pel55_11,axiom,
    ( agatha != butler & a => b ) ).
%s
""" % (SEP, SEP, SEP)

AX0 = """%s
%% File     : PUZ001+0 : TPTP v10.0.0. Released v2.0.0.
%s
include('Axioms/SET007/SET007+0.ax').
fof(ax0,axiom, lives(agatha) ).
""" % (SEP, SEP)

AX7 = "%% File     : SET007+0 : TPTP v10.0.0.\nfof(s,axiom, $true ).\n"


def escape(text):
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&#34;").replace("'", "&#39;"))


def viewer(filename, text):
    """A file page as seetptp.tptp.org serves it: escaped text in <pre>, include and reference links."""
    body = escape(text)
    body = body.replace("include(&#39;Axioms/", "include(&#39;<a href=\"/file/TPTPWorld/TPTP/Axioms/")
    import re
    body = re.sub(r'(<a href="/file/TPTPWorld/TPTP/)(Axioms/[^&]+)(&#39;)', r'\1\2">\2</a>\3', body)
    body = body.replace("[Pel86]", '[<a href="/bibtex/Pel86" rel="nofollow">Pel86</a>]')
    return ("<!doctype html>\n<title>%s</title>\n<style>\n  pre { font-size: 13pt; }\n  pre a { color: #1a73e8; }\n"
            "</style>\n<div class=\"heading-row\">\n  <h1>%s</h1>\n</div>\n\n  <pre>%s</pre>\n" % (filename, filename, body))


def too_large(filename):
    return ('<h1>%s</h1>\n  <p class="note">This file is too large to display here (455.2 MB).\n'
            '  <a href="/download/x" rel="nofollow">Download it as a .tgz</a> instead.</p>\n' % filename)


NOT_FOUND = "<h1>X</h1><p class=\"error\">File not found.</p>"

README = "TPTP-v10.0.0 ReadMe\n------------------ Fri Nov 6 2026.\n\nCopyright\n"
SYNOPSIS = "Overall Statistics\nDomains                     2       :\nProblems                     5       :   1 (20%) +\n"
PROBLEM_LIST = """--------------------------------------------------------------------------------
Domain GRP = Group Theory
2 problems (1 abstract), 1 CNF, 1 FOF, 0 TFF, 0 THF
--------------------------------------------------------------------------------
GRP001 ( -1 +1 _0 ^0) X^2 = identity => commutativity
--------------------------------------------------------------------------------
Domain PUZ = Puzzles
3 problems (2 abstract), 1 CNF, 1 FOF, 0 TFF, 1 THF
--------------------------------------------------------------------------------
PUZ001 ( -1 +1 _0 ^0) Dreadbury Mansion
PUZ031 ( -0+0 _0 ^1) Schubert's Steamroller
"""
REVERSE = """Pelletier 55                     [Pel86]    : PUZ001+1.p
Pelletier 55                     [Pel86]    : PUZ001-1.p
steamroller.ver1.in              [ANL]      : PUZ031^5.p
x [y] z                          [Src]      : GRP001-1.p
"""
ROWS = [("GRP001-1", "CNF", "UNS", "0.00", "CNF_UNS_RFO_PEQ_UEQ", "8"),
        ("GRP001+1", "FOF", "THM", "?", "FOF_THM_RFO_PEQ", "9"),
        ("PUZ001-1", "CNF", "UNS", "0.07", "CNF_UNS_RFO_SEQ_NHN", "15"),
        ("PUZ001+1", "FOF", "THM", "0.11", "FOF_THM_RFO_SEQ", "14"),
        ("PUZ031^5", "THF", "THM", "0.25", "TH0_THM_NEQ_NAR_NDT", "19")]


def tptp2t(rows=ROWS, echo="tptp2T -q2 -pp", count=None):
    lines = ["%Problem            Frm SZS   Rtng SPC                     FmlCls  UnitF  TypeF"]
    for name, form, status, rating, spc, n in rows:
        lines.append('<A HREF="https://seetptp.tptp.org/file/TPTPWorld/TPTP/Problems/%s/%s.p">%s</A>            '
                     "%s %s   %s %-23s %6s      1      0" % (name[:3], name.replace("^", "%5E"), name, form, status,
                                                            rating, spc, n))
    return ("<HTML><HR>%s<HR>\n<PRE>\n%s\n\n%% %d problems and 0 solutions found (out of 0 output files)\n</PRE>\n<HR>"
            % (echo, "\n".join(lines), len(rows) if count is None else count))


SOLUTIONS = """<div class="heading-row"><h1>PUZ001+1</h1>
<a href="/file/TPTPWorld/TPTP/Problems/PUZ/PUZ001+1.p">Problem</a></div>
<a class="item" href="/file/TPTPWorld/TSTP/Solutions/PUZ/PUZ001+1/E---3.5.1.THM-CRf.s">E</a>
<a class="item" href="/file/TPTPWorld/TSTP/Solutions/PUZ/PUZ001+1/Vampire---5.0.1.THM-Ref.s">V</a>
<a class="item" href="/file/TPTPWorld/TSTP/Solutions/PUZ/PUZ001+1/Vampire---4.9.THM-Ref.s">V</a>
<a class="item" href="/file/TPTPWorld/TSTP/Solutions/PUZ/PUZ001+1/Vampire-SAT---5.0.1.THM-Ref.s">VS</a>
<a class="item" href="/file/TPTPWorld/TSTP/Solutions/PUZ/PUZ001+1/Infinox---1.0.FTH-Ass.s">I</a>
"""


class Web:
    """A fake fetch: URL -> (status, text), recording the requests."""

    def __init__(self, pages=None):
        self.pages, self.log = dict(pages or {}), []

    def __call__(self, url, data=None, ok=(200,), tries=3, timeout=60):
        self.log.append(url)
        if url not in self.pages:
            raise tptp.Fail("cannot reach %s: offline" % url)
        code, text = self.pages[url]
        if code not in ok:
            raise tptp.Fail("HTTP %s from %s" % (code, url))
        return code, text


def doc(name, text):
    return tptp.see_url("TPTP/Documents/" + name), (200, viewer(name, text))


def library(**over):
    pages = dict([doc("ReadMe", README), doc("OverallSynopsis", SYNOPSIS), doc("ProblemList", PROBLEM_LIST),
                  doc("ReverseIndex", REVERSE)])
    pages[tptp.TPTP2T] = (200, tptp2t())
    pages[tptp.see_url("TPTP/Problems/PUZ/PUZ001+1.p")] = (200, viewer("PUZ001+1.p", PUZ))
    pages[tptp.see_url("TPTP/Axioms/PUZ001+0.ax")] = (200, viewer("PUZ001+0.ax", AX0))
    pages[tptp.see_url("TPTP/Axioms/SET007/SET007+0.ax")] = (200, viewer("SET007+0.ax", AX7))
    pages.update(over)
    return Web(pages)


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        tptp.main(list(argv))
    return out.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.object(tptp, "CACHE", Path(self.tmp.name) / "cache")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.err = io.StringIO()
        redirect = contextlib.redirect_stderr(self.err)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def web(self, web):
        patcher = mock.patch.object(tptp, "fetch", web)
        patcher.start()
        self.addCleanup(patcher.stop)
        return web


class Verbatim(Base):
    def test_page_text_is_the_file(self):
        self.assertEqual(tptp.page_text(viewer("PUZ001+1.p", PUZ), "PUZ001+1.p"), PUZ)

    def test_refuses_other_markup_wrong_pages_and_stray_ampersands(self):
        page = viewer("PUZ001+1.p", PUZ)
        for bad in (page.replace("Dreadbury", "<b>Dreadbury</b>"), page.replace("&amp;", "&", 1),
                    page.replace("<h1>PUZ001+1.p</h1>", "<h1>PUZ002+1.p</h1>"), page + "<pre>x</pre>",
                    "<html>maintenance</html>"):
            with self.assertRaises(tptp.Fail):
                tptp.page_text(bad, "PUZ001+1.p")

    def test_too_large(self):
        with self.assertRaises(tptp.TooLarge) as e:
            tptp.page_text(too_large("CSR002+5.ax"), "CSR002+5.ax")
        self.assertIn("455.2 MB", str(e.exception))

    def test_includes_skip_comments(self):
        self.assertEqual(tptp.includes(PUZ), ["Axioms/PUZ001+0.ax"])
        self.assertEqual(tptp.includes("  include('Axioms/GEO004+3.ax',[a,b]).\n% include('Axioms/X.ax')."),
                         ["Axioms/GEO004+3.ax"])
        self.assertEqual(tptp.includes(
            "/*\ninclude('Axioms/comment.ax').\n*/\n"
            "fof(p,axiom,\n include('an atom inside a formula')).\n"
            "include % layout\n ( /* also layout */\n 'Axioms/GEO004+3.ax')."),
            ["Axioms/GEO004+3.ax"])

    def test_header_split_and_release(self):
        header, rest = tptp.split_header(PUZ)
        self.assertEqual(header[-1], SEP)
        self.assertEqual(rest[0], "%----Include axioms")
        self.assertEqual(len(header) + len(rest), len(tptp.lines_of(PUZ)))
        self.assertEqual(tptp.release_of(PUZ), "v10.0.0")
        self.assertEqual(tptp.split_header("fof(a,axiom,p).\n")[0], None)


class Names(unittest.TestCase):
    def test_problem_forms(self):
        for given in ("PUZ001+1", "puz001+1", "PUZ001+1.p", "Problems/PUZ/PUZ001+1.p",
                      "https://seetptp.tptp.org/file/TPTPWorld/TPTP/Problems/PUZ/PUZ001%2B1.p"):
            self.assertEqual(tptp.problem_name(given), "PUZ001+1")
        for good in ("SET014^4", "ARI001_1", "SYN001-1.005", "PUZ001_10", "DAT002=1"):
            self.assertEqual(tptp.problem_name(good), good)

    def test_problem_refusals(self):
        for bad in ("PUZ001", "PUZ001+0", "PUZ0001+1", "PUZ001+1.5", "../etc/passwd", "PUZ００1+1", "", "PUZ001 1"):
            with self.assertRaises(tptp.Fail):
                tptp.problem_name(bad)

    def test_axiom_paths(self):
        self.assertEqual(tptp.target("SET001-0.ax"), "TPTP/Axioms/SET001-0.ax")
        self.assertEqual(tptp.target("Axioms/SET007/SET007+0.ax"), "TPTP/Axioms/SET007/SET007+0.ax")
        self.assertEqual(tptp.target("PUZ001+1"), "TPTP/Problems/PUZ/PUZ001+1.p")
        for bad in ("Axioms/../x.ax", "Axioms/a/b/SET001-0.ax", "/etc/x.ax", "SET1-0.ax"):
            with self.assertRaises(tptp.Fail):
                tptp.target(bad)
        self.assertEqual(tptp.see_url("TPTP/Problems/SET/SET014^4.p"),
                         "https://seetptp.tptp.org/file/TPTPWorld/TPTP/Problems/SET/SET014%5E4.p")


class Documents(unittest.TestCase):
    def test_parsers(self):
        self.assertEqual(tptp.parse_readme(README), "v10.0.0")
        self.assertEqual(tptp.parse_synopsis(SYNOPSIS), 5)
        domains, abstract = tptp.parse_problem_list(PROBLEM_LIST)
        self.assertEqual(domains["PUZ"], ["Puzzles", 3, 2, 1, 1, 0, 1])
        self.assertEqual(abstract["PUZ031"], [0, 0, 0, 1, "Schubert's Steamroller"])
        known = tptp.parse_reverse_index(REVERSE)
        self.assertEqual(known["PUZ001+1"], ["Pelletier 55 [Pel86]"])
        self.assertEqual(known["GRP001-1"], ["x [y] z [Src]"])
        rows = tptp.parse_tptp2t(tptp2t())
        self.assertEqual(rows[4], ["PUZ031^5", "THF", "THM", "0.25", "TH0_THM_NEQ_NAR_NDT", 19])
        self.assertIsNone(tptp.verify(rows, 5, domains, abstract))

    def test_refusals(self):
        for bad in ("<p>maintenance</p>", tptp2t(echo="tptp2T -q2 -pp Domains PUZ"), tptp2t(count=6),
                    tptp2t().replace("FOF THM", "XYZ THM", 1), tptp2t().replace("<PRE>\n", "<PRE>\nstray line\n")):
            with self.assertRaises(tptp.Fail):
                tptp.parse_tptp2t(bad)
        for bad in (tptp.parse_readme, tptp.parse_synopsis, tptp.parse_problem_list, tptp.parse_reverse_index):
            with self.assertRaises(tptp.Fail):
                bad("nothing here")

    def test_verify_finds_disagreements(self):
        domains, abstract = tptp.parse_problem_list(PROBLEM_LIST)
        rows = tptp.parse_tptp2t(tptp2t())
        self.assertIn("OverallSynopsis", tptp.verify(rows, 6, domains, abstract))
        self.assertIn("PUZ031+1", tptp.verify(rows[:4] + [["PUZ031+1"] + rows[4][1:]], 5, domains, abstract))
        self.assertIn("PUZ031", tptp.verify(rows[:4] + [["PUZ031+1", "FOF"] + rows[4][2:]], 5, domains, abstract))


class Index(Base):
    def test_cold_build_is_cached_and_reused(self):
        web = self.web(library())
        self.assertIn("2 of its 5 problems", run("search", "pelletier", "55"))
        self.assertEqual(len(web.log), 5)
        self.assertTrue((tptp.CACHE / "index.json").exists())
        run("search", "steamroller")
        self.assertEqual(len(web.log), 5)    # no request within a day

    def test_daily_check_reads_only_the_readme(self):
        web = self.web(library())
        run("domains")
        state = tptp.CACHE / "state.json"
        state.write_text(json.dumps({"checked": time.time() - 2 * tptp.DAY}))
        run("domains")
        self.assertEqual(web.log[5:], [tptp.see_url("TPTP/Documents/ReadMe")])

    def test_failed_refresh_keeps_the_old_index(self):
        web = self.web(library())
        run("domains")
        (tptp.CACHE / "state.json").write_text(json.dumps({"checked": 0}))
        web.pages[doc("ReadMe", "")[0]] = (200, viewer("ReadMe", README.replace("v10.0.0", "v10.1.0")))
        web.pages[tptp.TPTP2T] = (200, "<html>down for maintenance</html>")
        out = run("domains")
        self.assertIn("TPTP v10.0.0", out)
        self.assertIn("Using the cached index of TPTP v10.0.0", self.err.getvalue())
        n = len(web.log)
        run("domains")       # the failure is remembered for a day
        self.assertEqual(len(web.log), n)

    def test_unverified_index_is_rejected_without_repeating_the_post(self):
        web = self.web(library(**dict([doc("OverallSynopsis", SYNOPSIS.replace(" 5 ", " 6 "))])))
        with self.assertRaisesRegex(tptp.Fail, "does not check out"):
            run("domains")
        with self.assertRaisesRegex(tptp.Fail, "next attempt is after"):
            run("search", "pelletier")
        self.assertEqual(web.log.count(tptp.TPTP2T), 1)
        self.assertFalse((tptp.CACHE / "index.json").exists())

    def test_cold_post_transport_failure_is_throttled(self):
        web = library()
        web.pages[tptp.TPTP2T] = (503, "unavailable")
        fetch = mock.Mock(side_effect=web)
        self.web(fetch)
        with self.assertRaisesRegex(tptp.Fail, "HTTP 503"):
            run("domains")
        with self.assertRaisesRegex(tptp.Fail, "next attempt is after"):
            run("domains")
        form_call, = [call for call in fetch.call_args_list if call.args[0] == tptp.TPTP2T]
        self.assertEqual(form_call.kwargs["tries"], 1)

    def test_damaged_cache_is_rebuilt(self):
        web = self.web(library())
        run("domains")
        good = json.loads((tptp.CACHE / "index.json").read_text())
        damaged = ['{"version": 1, "problems": "x"}', "[1, 2]", "not json", "null"]
        for key, value in (("known", {"PUZ001+1": [1]}), ("titles", {"PUZ001": None}),
                           ("domains", {"PUZ": ["Puzzles", "3", 2, 1, 1, 0, 1]}),
                           ("problems", [["PUZ001+1", "FOF", "THM", "high", "FOF_THM", 14]])):
            damaged.append(json.dumps(dict(good, **{key: value})))
        for bad in damaged:
            (tptp.CACHE / "index.json").write_text(bad)
            (tptp.CACHE / "state.json").write_text(json.dumps({"checked": time.time()}))
            n = len(web.log)
            self.assertIn("v10.0.0", run("domains"))
            self.assertEqual(len(web.log), n + 5, bad)     # rebuilt, not used
            self.assertEqual(json.loads((tptp.CACHE / "index.json").read_text()), good)

    def test_two_cold_runs_build_once(self):
        import threading
        web = library()

        def slow(*args, **kwargs):
            time.sleep(0.05)
            return web(*args, **kwargs)
        self.web(slow)
        results = []
        threads = [threading.Thread(target=lambda: results.append(tptp.load_index()["release"])) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(results, ["v10.0.0", "v10.0.0"])
        self.assertEqual(web.log.count(tptp.TPTP2T), 1)

    def test_offline_without_cache(self):
        self.web(Web())
        with self.assertRaises(tptp.Fail) as e:
            run("domains")
        self.assertIn("could not build the TPTP index", str(e.exception))


class Search(Base):
    def setUp(self):
        super().setUp()
        self.web(library())

    def test_words_titles_and_known_names(self):
        out = run("search", "steamroller")
        self.assertIn("PUZ031^5", out)
        self.assertIn("known as steamroller.ver1.in [ANL]", out)
        self.assertIn("1 of its 5 problems", run("search", "schubert's"))
        self.assertIn("No TPTP v10.0.0 problem matches", run("search", "dread", "steam"))
        self.assertIn("2 of its 5", run("search", "DREAD"))       # start of a word, any case
        self.assertIn("No TPTP", run("search", "readbury"))

    def test_filters(self):
        self.assertIn("1 of its 5", run("search", "--domain", "puz", "--form", "FOF", "--status", "Theorem"))
        self.assertIn("2 of its 5", run("search", "--form", "TH0,CNF", "--domain", "PUZ"))
        self.assertIn("2 of its 5", run("search", "--status", "UNS"))
        self.assertIn("4 of its 5", run("search", "--spc", "rfo"))
        self.assertIn("1 of its 5", run("search", "--spc", "RFO_UEQ"))
        out = run("search", "--rating", "0.1-1")
        self.assertIn("2 of its 5", out)
        self.assertIn("1 unrated problems left out", out)
        self.assertIn("1 of its 5", run("search", "--rating", "0"))

    def test_file_form_and_spc_form(self):
        index = {"release": "v10.0.0", "built": "2026-11-22", "titles": {}, "known": {}, "domains": {"SWX": ["S"] + [0] * 6},
                 "problems": [["SWX240_1", "TFF", "THM", "0.00", "FOF_THM_RFO_SEQ", 5],
                              ["SWX001+1", "FOF", "THM", "0.00", "FOF_THM_RFO_SEQ", 5],
                              ["SWX002_1", "TFF", "THM", "0.00", "TF0_THM_EQU_NAR", 5]]}
        with mock.patch.object(tptp, "load_index", return_value=index):
            self.assertIn("1 of its 3", run("search", "--form", "FOF"))
            self.assertIn("2 of its 3", run("search", "--form", "TFF"))
            self.assertIn("1 of its 3", run("search", "--form", "TF0"))

    def test_refusals(self):
        for argv in (["--domain", "XYZ"], ["--form", "HOL"], ["--status", "Proved"], ["--rating", "0.9-0.5"],
                     ["--rating", "1.5"], ["--rating", "０.5"], ["--form", "CNF", "--status", "THM"],
                     ["--domain", "PUZ,PUZ"], ["--status", "THM,Theorem"], ["--spc", "ABC"], ["--spc", "RFO__"],
                     ["--domain", "PUZ", "--domain", "GRP"], ["x", "x"], [""], ["--domain"], ["--rating", "--all"]):
            with self.assertRaises(tptp.Fail, msg=argv):
                run("search", *argv)

    def test_cap_and_all(self):
        with mock.patch.object(tptp, "SEARCH_SHOWN", 2):
            out = run("search", "--domain", "PUZ,GRP")
            self.assertIn("first 2 of 5 shown", out)
            self.assertEqual(sum(1 for line in out.splitlines() if line[:3] in ("PUZ", "GRP")), 2)
            self.assertEqual(sum(1 for line in run("search", "--domain", "PUZ,GRP", "--all").splitlines()
                                 if line[:3] in ("PUZ", "GRP")), 5)

    def test_domains(self):
        out = run("domains")
        self.assertIn("PUZ  Puzzles", out)
        self.assertIn("2 domains", out)


class Files(Base):
    def test_show_prints_the_file_verbatim(self):
        self.web(library())
        out = run("show", "PUZ001+1")
        body = out.split("\n", 1)[1].split("\n<== ")[0] + "\n"
        self.assertEqual(body, PUZ)
        n = len(tptp.lines_of(PUZ))
        self.assertIn("(lines 1-%d of %d)" % (n, n), out)
        self.assertIn("It includes Axioms/PUZ001+0.ax", out)

    def test_header_formulae_and_cap(self):
        self.web(library())
        header = run("show", "PUZ001+1", "--header")
        self.assertIn("% Status   : Theorem", header)
        self.assertNotIn("conjecture", header)
        formulae = run("show", "PUZ001+1", "--formulae")
        self.assertNotIn("% Status", formulae)
        self.assertIn("conjecture", formulae)
        self.assertIn("is left out", formulae)
        with mock.patch.object(tptp, "SHOW_LINES", 3):
            self.assertIn("lines 1-3 of %d shown: --all" % len(tptp.lines_of(PUZ)), run("show", "PUZ001+1"))

    def test_missing_and_too_large_files(self):
        web = self.web(library(**{tptp.see_url("TPTP/Problems/PUZ/PUZ002+1.p"): (404, NOT_FOUND),
                                  tptp.see_url("TPTP/Axioms/CSR002+5.ax"): (200, too_large("CSR002+5.ax"))}))
        with self.assertRaises(tptp.Fail) as e:
            run("show", "PUZ002+1")
        self.assertIn("has no file Problems/PUZ/PUZ002+1.p", str(e.exception))
        with self.assertRaises(tptp.TooLarge):
            run("show", "Axioms/CSR002+5.ax")
        web.pages[tptp.see_url("TPTP/Axioms/SET007+0.ax")] = (404, NOT_FOUND)
        out = run("show", "SET007+0.ax")     # not in Axioms/, then found in Axioms/SET007/
        self.assertIn("Axioms/SET007/SET007%2B0.ax", out)
        web.pages[tptp.see_url("TPTP/Axioms/SET007+1.ax")] = (404, NOT_FOUND)
        web.pages[tptp.see_url("TPTP/Axioms/SET007/SET007+1.ax")] = (404, NOT_FOUND)
        with self.assertRaises(tptp.Fail) as e:
            run("show", "SET007+1.ax")
        self.assertIn("nor Axioms/SET007/SET007+1.ax", str(e.exception))

    def test_get_saves_problems_and_includes(self):
        self.web(library())
        d = Path(self.tmp.name) / "files"
        out = run("get", "PUZ001+1", "--dir", str(d))
        self.assertIn("Saved 3 files", out)
        self.assertEqual((d / "Problems/PUZ/PUZ001+1.p").read_bytes(), PUZ.encode())
        self.assertEqual((d / "Axioms/PUZ001+0.ax").read_text(), AX0)
        self.assertEqual((d / "Axioms/SET007/SET007+0.ax").read_text(), AX7)
        self.assertIn("eprover", out)
        self.assertIn("Saved 0 files", run("get", "PUZ001+1", "--dir", str(d)))
        (d / "Axioms/PUZ001+0.ax").write_text("changed")
        with self.assertRaises(tptp.Fail) as e:
            run("get", "PUZ001+1", "--dir", str(d))
        self.assertIn("other content", str(e.exception))

    def test_get_saves_nothing_when_a_file_is_missing(self):
        self.web(library(**{tptp.see_url("TPTP/Axioms/SET007/SET007+0.ax"): (200, too_large("SET007+0.ax"))}))
        d = Path(self.tmp.name) / "files"
        with self.assertRaises(tptp.Fail) as e:
            run("get", "PUZ001+1", "--dir", str(d))
        self.assertIn("nothing was saved", str(e.exception))
        self.assertFalse(d.exists())

    def test_get_preserves_a_concurrently_created_destination(self):
        self.web(library())
        root = Path(self.tmp.name) / "files"
        dest = root / "Problems/PUZ/PUZ001+1.p"
        link = os.link

        def with_competing_writer(tmp, path):
            if path == dest:
                dest.write_text("user content")
            return link(tmp, path)

        with mock.patch.object(tptp.os, "link", side_effect=with_competing_writer):
            with self.assertRaisesRegex(tptp.Fail, "already exists"):
                run("get", "PUZ001+1", "--dir", str(root))
        self.assertEqual(dest.read_text(), "user content")
        self.assertEqual(list(dest.parent.iterdir()), [dest])

    def test_get_refuses_a_directory_link_outside_the_output(self):
        self.web(library())
        root = Path(self.tmp.name) / "files"
        other = Path(self.tmp.name) / "other"
        root.mkdir()
        other.mkdir()
        (root / "Axioms").symlink_to(other, target_is_directory=True)
        with self.assertRaisesRegex(tptp.Fail, "points outside"):
            run("get", "PUZ001+1", "--dir", str(root))
        self.assertFalse(list(other.iterdir()))

    def test_get_does_not_install_problem_on_late_axiom_conflict(self):
        self.web(library())
        root = Path(self.tmp.name) / "files"
        axiom = root / "Axioms/PUZ001+0.ax"
        link = os.link

        def with_competing_writer(tmp, path):
            if path == axiom:
                axiom.write_text("local axioms")
            return link(tmp, path)

        with mock.patch.object(tptp.os, "link", side_effect=with_competing_writer):
            with self.assertRaisesRegex(tptp.Fail, "already exists"):
                run("get", "PUZ001+1", "--dir", str(root))
        self.assertEqual(axiom.read_text(), "local axioms")
        self.assertFalse((root / "Problems/PUZ/PUZ001+1.p").exists())

    def test_get_refuses_odd_includes_and_too_many(self):
        odd = PUZ.replace("Axioms/PUZ001+0.ax", "../../etc/passwd")
        self.web(library(**{tptp.see_url("TPTP/Problems/PUZ/PUZ001+1.p"): (200, viewer("PUZ001+1.p", odd))}))
        with self.assertRaises(tptp.Fail):
            run("get", "PUZ001+1", "--dir", str(Path(self.tmp.name) / "x"))
        with self.assertRaises(tptp.Fail):
            run("get", *["PUZ001+%d" % i for i in range(1, 22)], "--dir", "x")
        with self.assertRaises(tptp.Fail):
            run("get", "Axioms/PUZ001+0.ax", "--dir", "x")


class Solutions(Base):
    def folder(self, name):
        return "%s/?folder=TPTPWorld/TSTP/Solutions/%s/%s/" % (tptp.SEE, name[:3], name.replace("+", "%2B"))

    def test_list(self):
        self.web(Web({self.folder("PUZ001+1"): (200, SOLUTIONS)}))
        out = run("solutions", "PUZ001+1")
        self.assertIn("5 (FTH FiniteTheorem 1, THM Theorem 4)", out)
        self.assertIn("CNFRefutation", out)
        self.assertIn("(the files: %s)" % self.folder("PUZ001+1"), out)

    def test_none_and_missing(self):
        self.web(Web({self.folder("BOO040-1"): (404, "<p class=\"no-solutions\">There are no solutions for BOO040-1.</p>"),
                      self.folder("PUZ999+9"): (404, "This folder doesn&#39;t exist.")}))
        self.assertIn("holds no solution files for BOO040-1", run("solutions", "BOO040-1"))
        with self.assertRaises(tptp.Fail) as e:
            run("solutions", "PUZ999+9")
        self.assertIn("This folder doesn't exist.", str(e.exception))


class Network(unittest.TestCase):
    def response(self, code, body=b"", headers=None):
        msg = email.message.Message()
        for k, v in (headers or {}).items():
            msg[k] = v
        if code == 200:
            r = mock.MagicMock()
            r.status, r.headers = 200, msg
            r.read.return_value = body
            r.__enter__.return_value = r
            return r
        return urllib.error.HTTPError("https://x", code, "err", msg, io.BytesIO(body))

    def test_gzip_404_and_retry_after(self):
        with mock.patch.object(tptp, "GAP", 0), mock.patch.object(tptp.time, "sleep"):
            with mock.patch.object(tptp.urllib.request, "urlopen", return_value=self.response(
                    200, gzip.compress(b"hello"), {"Content-Encoding": "gzip", "Content-Type": "text/html; charset=utf-8"})):
                self.assertEqual(tptp.fetch("https://seetptp.tptp.org/x"), (200, "hello"))
            with mock.patch.object(tptp.urllib.request, "urlopen", side_effect=self.response(404, b"File not found.")):
                self.assertEqual(tptp.fetch("https://seetptp.tptp.org/x", ok=(200, 404)), (404, "File not found."))
            with mock.patch.object(tptp.urllib.request, "urlopen", side_effect=self.response(429, b"", {"Retry-After": "120"})):
                with self.assertRaises(tptp.Fail) as e:
                    tptp.fetch("https://seetptp.tptp.org/x")
                self.assertIn("at least 120 seconds", str(e.exception))
            calls = [self.response(503), self.response(200, b"ok")]
            with mock.patch.object(tptp.urllib.request, "urlopen", side_effect=calls):
                self.assertEqual(tptp.fetch("https://seetptp.tptp.org/x"), (200, "ok"))
            with mock.patch.object(tptp.urllib.request, "urlopen", return_value=self.response(
                    200, b"\x1f\x8b broken", {"Content-Encoding": "gzip"})):
                with self.assertRaises(tptp.Fail):
                    tptp.fetch("https://seetptp.tptp.org/x")


class CommandLine(unittest.TestCase):
    def test_usage_and_conflicts(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tptp.main([]), 2)
            self.assertEqual(tptp.main(["--help"]), 0)
        for argv in (["show", "PUZ001+1", "--header", "--formulae"], ["show", "PUZ001+1", "--domain", "PUZ"],
                     ["search", "x", "--dir", "d"], ["get", "PUZ001+1", "--all", "--dir", "d"], ["show"],
                     ["show", "PUZ001+1", "--bogus"], ["domains", "x"], ["search", "--size", "0-50"],
                     ["solutions", "PUZ001+1", "--all"], ["show", "PUZ001+1", "--all", "--all"], ["search"]):
            with self.assertRaises(tptp.Fail, msg=argv):
                tptp.main(argv)


if __name__ == "__main__":
    unittest.main()
