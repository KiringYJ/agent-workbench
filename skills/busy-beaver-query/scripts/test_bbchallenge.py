# Modified for Agent Workbench: exercise request spacing with the portable monotonic clock.
"""Offline tests for bbchallenge.py with canned answers shaped like the services' (no network).
Run: python -m unittest discover -s skills/busy-beaver-query/scripts -p 'test_*.py'"""

import contextlib
import importlib.util
import io
import json
import os
import tempfile
import time
import urllib.error
import urllib.parse
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("bbchallenge", Path(__file__).resolve().with_name("bbchallenge.py"))
bb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bb)

SEED = "1RB0LD_1LC1RC_1LA0RC_---0LE_0RB1LD"            # seed machine 7410754
MIRROR = "1LB0RD_1RC1LC_1RA0LC_---0RE_0LB1RD"          # its mirror image
CHAMPION = "1RB1LC_1RC1RB_1RD0LE_1LA1LD_1RZ0LA"        # the BB(5) champion, not in the seed database
FAR = "FAR-finite-automata-reduction-run-JEB-max-6-DFA-states"
RIGHTS = {"url": "https://creativecommons.org/licenses/by/4.0/", "text": "Creative Commons Attribution"}


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        bb.main(list(argv))
    return out.getvalue()


class Codes(unittest.TestCase):
    def test_standard_text_format(self):
        m = bb.parse_code("1RB1LB_1LA1RZ")
        self.assertEqual((m.n, m.m), (2, 2))
        self.assertEqual(m.rows[1][1], (1, 1, -1))           # Z is beyond the states: halting
        self.assertEqual(m.text(), "1RB1LB_1LA1RZ")
        self.assertEqual(m.text(seed=True), "1RB1LB_1LA---")
        self.assertEqual(bb.parse_code(" 1rb0ld 1lc1rc 1la0rc ---0le 0rb1ld ").text(), SEED)
        h = bb.parse_code("1RB1RH_1LB1LA")                   # H is a halting letter for 2 states
        self.assertEqual(h.rows[0][1][2], -1)
        self.assertEqual(bb.parse_code("1RB2LB1RZ_2LA2RB1LB").m, 3)
        self.assertIsNone(bb.parse_code(SEED).rows[3][0])

    def test_bad_codes(self):
        for s in ("", "1RB1LB_1LA", "1RB1LB_1LA1RZ0", "1QB1LB_1LA1RZ", "2RB1LB_1LA1RZ", "1R-1LB_1LA1RZ",
                  "１RB1LB_1LA1RZ", "1RB1LB;1LA1RZ", "1RB", "_".join(["1RA1RA"] * 26), "1RB1LB_1LA1RZ$(x)"):
            with self.assertRaises(bb.Fail, msg=s):
                bb.parse_code(s)

    def test_targets(self):
        for s, want in (("7410754", 7410754), ("#7,410,754", 7410754), ("0", 0), ("88664063", 88663999 + 64),
                        ("https://bbchallenge.org/7410754", 7410754), ("bbchallenge.org/7410754&status=x", 7410754)):
            self.assertEqual(bb.parse_target(s), ("id", want))
        kind, m = bb.parse_target("https://bbchallenge.org/%s&status=halt" % CHAMPION)
        self.assertEqual((kind, m.text()), ("code", CHAMPION))
        for s in ("88664064", "7,41,754", "-1", "٧٤"):
            with self.assertRaises(bb.Fail, msg=s):
                bb.parse_target(s)

    def test_wiki_titles_and_numbers(self):
        for s, want in (("bb6", "BB(6)"), ("BB(5,2)", "BB(5)"), ("bb(2,5)", "BB(2,5)"), ("BB 2x5", "BB(2,5)"),
                        ("Holdouts_lists", "Holdouts lists"), ("Skelet  17", "Skelet 17")):
            self.assertEqual(bb.wiki_title(s), want)
        self.assertEqual(bb.number({"--steps": "1,000,000"}, "--steps", 5, 1, 10 ** 8), 10 ** 6)
        self.assertEqual(bb.number({"--steps": None}, "--steps", 5, 1, 10), 5)
        for v in ("0", "1e6", "-3", "", "١"):
            with self.assertRaises(bb.Fail, msg=v):
                bb.number({"--steps": v}, "--steps", 5, 1, 10 ** 8)


class Simulator(unittest.TestCase):
    def test_champions(self):
        for code, steps, ones in (("1RB1LB_1LA1RZ", 6, 4), ("1RB1LB_1LA0LC_1RZ1LD_1RD0RA", 107, 13),
                                  ("1RB2LB1RZ_2LA2RB1LB", 38, 9)):
            r = bb.simulate(bb.parse_code(code), 1000)
            self.assertEqual((r["halted"], r["steps"], r["ones"]), ("transition", steps, ones), code)

    def test_undefined_transition_is_one_step_short(self):
        out = run("simulate", "1RB1LB_1LA---")
        self.assertIn("after 5 steps it reaches the undefined transition B1 (---)", out)
        self.assertIn("halts after 6 steps with 4 ones on the tape (4 before that step)", out)
        out = run("simulate", "1RB1LA_---1LA")            # read as 1RZ, the last step writes a 1 on a 0
        self.assertIn("reaches the undefined transition B0 (---)", out)
        self.assertIn("halts after 2 steps with 2 ones on the tape (1 before that step)", out)

    def test_never_halts_only_past_the_proved_bound(self):
        out = run("simulate", "1RB1LB_1LA1RA", "--steps", "7")
        self.assertIn("It never halts", out)
        self.assertIn("within S(2) = 6 steps", out)
        out = run("simulate", "1RB1LB_1LA1RA", "--steps", "6")
        self.assertNotIn("It never halts", out)
        self.assertIn("try --steps 7", out)
        out = run("simulate", "1RB1RA_1LC1LB_1RA1LD_1RA1LE_1RZ0LC_1RA1RA", "--steps", "100")
        self.assertIn("no maximum is proved for 6 states", out)
        self.assertNotIn("never halts", out)

    def test_tape_grows_both_ways(self):
        r = bb.simulate(bb.parse_code("1LA1LA"), 200000)          # runs left forever
        self.assertEqual((r["halted"], r["ones"], r["cells"]), (None, 200000, 200001))
        r = bb.simulate(bb.parse_code("1RA1RA"), 200000)
        self.assertEqual((r["ones"], r["cells"]), (200000, 200001))

    def test_output_and_limits(self):
        out = run("simulate", "1RB1LB_1LA1RZ")
        self.assertIn("Halted after 6 steps, the last one the halting transition B1 = 1RZ; 4 ones", out)
        self.assertIn("A  1RB  1LB", out)
        self.assertIn("S(2,4) = 3,932,964 is proved", run("simulate", "1RB2LA1RA1RA_1LB1LA3RB1RZ", "--steps", "10"))
        for bad in (["--steps", "0"], ["--steps", "100000001"], ["--bogus"], ["--tape"], ["--steps"],
                    ["--steps", "5", "--steps", "6"]):
            with self.assertRaises(bb.Fail):
                run("simulate", "1RB1LB_1LA1RZ", *bad)
        with self.assertRaises(bb.Fail):
            run("simulate")


HTML = """<div class="mw-parser-output"><div role="note"><b>Unsolved problem:</b><div>Does it halt?</div></div>
<p>The <b>champion</b> <code><a href="/wiki/X">1RB1LB_1LA1RZ</a></code> (<a class="external text"
href="https://bbchallenge.org/1RB1LB_1LA1RZ&amp;status=halt">bbch</a>) runs 6<sup>th</sup> and
10<sup>42</sup> steps<sup id="cite_ref-1" class="reference"><a href="#cite_note-1">[1]</a></sup>.<br/>Next line\x1b[31m.
</p><p><math display="block"><mrow><mi>S</mi><mo>(</mo><mn>6</mn><mo>)</mo><mo>&gt;</mo><msup><mn>10</mn>
<mrow><mn>2</mn><mi>n</mi></mrow></msup><mo>=</mo><mfrac><mn>1</mn><mn>2</mn></mfrac><mi>b</mi></mrow></math></p>
<h2><span class="mw-headline" id="History">History</span><span class="mw-editsection">[edit]</span></h2>
<table class="wikitable"><caption>Bounds</caption><tbody><tr><th>Date</th><th>Machine</th></tr>
<tr><td>June 2025</td><td><a class="external text" href="https://example.org/f.txt">f.txt</a></td></tr></tbody></table>
<div class="mw-heading mw-heading3"><h3 id="Sub">Sub part</h3></div>
<ul><li>one<ul><li>nested</li></ul></li><li>two</li></ul>
<table><tbody><tr><td><table class="wikitable"><tr><th>A</th><td>1RB</td></tr></table><p>Caption text</p></td>
<td><figure><img src="x.png"/><figcaption>A picture</figcaption></figure></td></tr></tbody></table>
<pre>Standard format   Steps
1RB1LB_1LA1RZ     6</pre>
<h2>References</h2><div class="mw-references-wrap"><ol class="references"><li><span class="mw-cite-backlink">^</span>
<span class="reference-text">Pascal Michel. <a class="external text" href="https://example.org/ha">Survey</a>.</span></li></ol></div>
<style>.x{}</style></div>"""


class Wikitext(unittest.TestCase):
    def test_html_to_text(self):
        lines, heads = bb.html_to_text(HTML)
        text = "\n".join(lines)
        self.assertIn("Unsolved problem:\nDoes it halt?", text)
        self.assertIn("The champion 1RB1LB_1LA1RZ runs 6th and 10^(42) steps[1].\nNext line [31m.", text)
        self.assertIn("    S(6) > 10^(2n) = (1/2)b", text)
        self.assertIn("== History ==", text)
        self.assertNotIn("[edit]", text)
        self.assertIn("Table: Bounds\nDate | Machine\nJune 2025 | f.txt", text)
        self.assertIn("=== Sub part ===", text)
        self.assertIn("- one\n  - nested\n- two", text)
        self.assertIn("A | 1RB\nCaption text\n[Figure] A picture", text)    # a layout table, cell by cell
        self.assertIn("    Standard format   Steps\n    1RB1LB_1LA1RZ     6", text)
        self.assertIn("1. Pascal Michel. Survey <https://example.org/ha>.", text)   # references keep targets
        self.assertNotIn("x{}", text)
        self.assertNotIn("bbch", text)
        self.assertEqual([(lv, t) for lv, t, _ in heads], [(2, "History"), (3, "Sub part"), (2, "References")])

    def test_numbering(self):
        heads = [(2, "A", 0), (3, "A1", 2), (3, "A2", 4), (4, "A2a", 5), (2, "B", 9), (3, "B1", 10)]
        self.assertEqual([n for n, _, _, _ in bb.numbered(heads)], ["1", "1.1", "1.2", "1.2.1", "2", "2.1"])

    def test_snippet(self):
        s = bb.snippet("{{TM|1RB1LB_1LA1RZ|halt}} is the [[Champions|champion]] '''here''' &lt;pre&gt;S(n)")
        self.assertEqual(s, "1RB1LB_1LA1RZ is the champion here S(n)")


class Offline(unittest.TestCase):
    """Commands against canned answers: fetch() is replaced and the cache is a temporary directory."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = bb.CACHE, bb.fetch
        bb.CACHE = Path(self.tmp.name)
        self.answers, self.calls = [], []

        def fake(url, accept=(200,), tries=3, cached=None):
            self.calls.append(urllib.parse.unquote(url))
            for key, status, body in self.answers:
                if key in urllib.parse.unquote(url):
                    if isinstance(body, Exception):
                        raise body
                    if status not in accept:
                        raise bb.Fail("HTTP %d" % status)
                    return status, body if isinstance(body, bytes) else json.dumps(body).encode()
            raise AssertionError("unexpected request %s" % url)
        bb.fetch = fake

    def tearDown(self):
        bb.CACHE, bb.fetch = self.saved
        self.tmp.cleanup()

    def wiki_pages(self, pages, redirects=()):
        return {"batchcomplete": True, "query": {"redirects": [{"from": a, "to": b} for a, b in redirects],
                                                 "pages": pages, "rightsinfo": RIGHTS}}

    def test_machine_by_id(self):
        self.answers = [("/machine/7410754/decider", 200, {"decider_file": FAR}),
                        ("/machine/7410754", 200, {"machine_code": SEED, "machine_id": 7410754, "status": "decided"}),
                        ("action=query", 200, self.wiki_pages([{"title": SEED.replace("_", " "), "missing": True}]))]
        out = run("machine", "7,410,754")
        self.assertIn("Machine #7,410,754 of the seed database  https://bbchallenge.org/7410754", out)
        self.assertIn("Code:     " + SEED, out)
        self.assertIn("Status:   decided: proved not to halt", out)
        self.assertIn("Decider:  Finite Automata Reduction, run of 9 April 2022 (at most 6 DFA states), which "
                      "settled 503,169 seed machines", out)
        self.assertIn(bb.INDEXES + FAR, out)
        self.assertIn("Wiki:     no page titled with this code", out)
        run("machine", "7410754")
        self.assertEqual(len(self.calls), 3)                    # the second run is answered by the cache

    def test_machine_by_code_normalized_with_wiki_page(self):
        self.answers = [("/machine/equivalent/" + MIRROR, 200, {
                            "equivalent_machine_code": SEED, "equivalent_machine_id": 7410754,
                            "machine_code": MIRROR, "status": "decided"}),
                        ("/machine/7410754/decider", 200, {"decider_file": None}),
                        ("/machine/7410754", 200, {"machine_code": SEED, "machine_id": 7410754, "status": "decided"}),
                        ("action=query", 200, self.wiki_pages([{"title": "Some machine", "pageid": 9}],
                                                              [(SEED.replace("_", " "), "Some machine")]))]
        out = run("machine", MIRROR.replace("_", " "))
        self.assertIn("You gave:  " + MIRROR, out)
        self.assertIn("(the stored form: mirror image and state order normalized)", out)
        self.assertIn("Decider:  none listed", out)
        self.assertIn('Wiki:     Some machine  https://wiki.bbchallenge.org/wiki/Some_machine', out)

    def test_machine_not_found_and_halting_transitions_sent_as_undefined(self):
        self.answers = [("/machine/equivalent/", 200, {"equivalent_machine_code": CHAMPION.replace("1RZ", "---"),
                                                       "equivalent_machine_id": None, "machine_code": "x"}),
                        ("action=query", 200, self.wiki_pages([{"title": "5-state busy beaver winner"}],
                                                              [(CHAMPION.replace("_", " "), "5-state busy beaver winner")]))]
        out = run("machine", CHAMPION)
        self.assertIn("No confirmed seed database match: " + CHAMPION, out)
        self.assertIn("88,664,064 machines the 2021 enumeration left undecided", out)
        self.assertIn("Wiki:     5-state busy beaver winner", out)
        self.assertIn("--steps 47176871", out)
        self.assertIn("/machine/equivalent/" + CHAMPION.replace("1RZ", "---"), self.calls[0])
        self.assertEqual(len(self.calls), 2)        # every transition is used: no second lookup

    def test_unused_transitions_are_retried_as_undefined(self):
        full = SEED.replace("---", "1LA")
        self.answers = [("/machine/equivalent/" + full, 200, {"equivalent_machine_code": full,
                                                             "equivalent_machine_id": None, "machine_code": full}),
                        ("/machine/equivalent/" + SEED, 200, {"equivalent_machine_code": SEED,
                                                             "equivalent_machine_id": 7410754, "machine_code": SEED,
                                                             "status": "decided"}),
                        ("/machine/7410754/decider", 200, {"decider_file": FAR}),
                        ("/machine/7410754", 200, {"machine_code": SEED, "machine_id": 7410754, "status": "decided"}),
                        ("action=query", 200, self.wiki_pages([{"title": "x", "missing": True}]))]
        out = run("machine", full)
        self.assertIn("Machine #7,410,754", out)
        self.assertIn("stored with D0, unused in its first 100,000 steps, as ---", out)

    def test_trimmed_candidate_requires_consistent_proof_status(self):
        full = SEED.replace("---", "1LA")
        first = (full, None, None, None)
        with patch.object(bb, "api_equivalent", side_effect=[first, (SEED, 7410754, "undecided", None)]):
            self.answers = [("action=query", 200, self.wiki_pages([{"title": "x", "missing": True}]))]
            out = run("machine", full)
        self.assertIn("has no confirmed nonhalting proof", out)
        self.assertNotIn("both run the same", out)
        for code, status in ((SEED, "undecided"), (MIRROR, "decided")):
            with patch.object(bb, "api_equivalent", side_effect=[first, (SEED, 7410754, "decided", None)]):
                with patch.object(bb, "api_machine", return_value={"machine_code": code, "status": status}):
                    with self.assertRaisesRegex(bb.Fail, "did not confirm|two different codes"):
                        run("machine", full)

    def test_machine_refusals_without_requests(self):
        self.answers = [("action=query", 200, self.wiki_pages([{"title": "x", "missing": True}]))]
        out = run("machine", "0RB1LC_1RC1RB_1RD0LE_1LA1LD_---0LA")
        self.assertIn("writes 0; the seed database was enumerated from A0 = 1RB", out)
        out = run("machine", "1RB1RA_0LC1LE_1LD1LC_1LA0LB_1LF1RE_---0RA")
        self.assertIn("not applicable (it holds 5-state 2-symbol machines only)", out)
        self.assertFalse([c for c in self.calls if "api.bbchallenge.org" in c])
        with self.assertRaises(bb.Fail):
            run("machine", *[str(i) for i in range(11)])
        with self.assertRaises(bb.Fail):
            run("machine", "7410754", "1RB")        # every input is checked before any request
        self.assertEqual(len(self.calls), 2)

    def test_api_error_and_wrong_shapes_are_not_cached(self):
        self.answers = [("/machine/equivalent/", 400, {"error": "`x` is not a 5-state 2-symbol machine"}),
                        ("action=query", 200, self.wiki_pages([{"title": "x", "missing": True}]))]
        self.assertIn("the API refused it: `x` is not", run("machine", SEED))
        self.answers = [("/machine/5", 200, {"machine_code": SEED, "machine_id": 6, "status": "decided"})]
        with self.assertRaisesRegex(bb.Fail, "unexpected answer from api.bbchallenge.org"):
            run("machine", "5")
        with self.assertRaises(bb.Fail):
            run("machine", "5")
        self.assertEqual(len([c for c in self.calls if c.endswith("/machine/5")]), 2)

    def test_damaged_and_expired_cache(self):
        self.answers = [("/machine/5/decider", 200, {"decider_file": FAR})]
        self.assertEqual(bb.api_decider(5), FAR)
        f = bb.cache_file(bb.API + "/machine/5/decider")
        f.write_text(json.dumps({"url": bb.API + "/machine/5/decider", "status": 200, "data": {"decider_file": 7}}))
        bb.api_decider(5)                                   # valid JSON, wrong shape: asked again
        f.write_text("{")
        bb.api_decider(5)
        self.assertEqual(len(self.calls), 3)
        bb.api_decider(5)
        self.assertEqual(len(self.calls), 3)
        os.utime(f, (time.time() - 2 * bb.MAX_AGE,) * 2)
        bb.api_decider(5)
        self.assertEqual(len(self.calls), 4)

    def test_decider_runs_cover_the_seed_database(self):
        self.assertEqual(sum(v[4] for v in bb.DECIDERS.values()), bb.SEED_SIZE)

    def search_answer(self, hits, total, suggestion=None):
        info = {"totalhits": total}
        if suggestion:
            info["suggestion"] = suggestion
        return {"batchcomplete": True, "query": {"searchinfo": info, "search": hits, "rightsinfo": RIGHTS}}

    def test_search(self):
        code_title = "1RB1RA 0LC1LE 1LD1LC 1LA0LB 1LF1RE ---0RA"
        self.answers = [("srwhat=title", 200, self.search_answer([{"title": "Antihydra", "snippet": ""}], 1)),
                        ("srwhat=text", 200, self.search_answer([
                            {"title": code_title, "size": 23, "timestamp": "2025-08-11T00:00:00Z",
                             "snippet": "#REDIRECT [[<span class=\"searchmatch\">Antihydra</span>]]"},
                            {"title": "BB(6)", "size": 16730, "timestamp": "2026-11-15T11:33:11Z",
                             "snippet": "the Cryptid machine <span class=\"searchmatch\">Antihydra</span> in June 2024"}],
                            22))]
        out = run("search", "antihydra", "--limit", "2")
        self.assertIn("Pages whose title contains the words (1):\n  Antihydra  https://wiki.bbchallenge.org/wiki/Antihydra", out)
        self.assertIn("Pages whose text contains the words: 22; 1-2:", out)
        self.assertIn(" 1. %s (machine %s) -> Antihydra" % (code_title, code_title.replace(" ", "_")), out)
        self.assertIn(" 2. BB(6)\n    https://wiki.bbchallenge.org/wiki/BB(6)  (16,730 bytes, edited 2026-11-15)", out)
        self.assertIn("the Cryptid machine Antihydra in June 2024", out)
        self.assertIn("(more: --offset 2)", out)
        self.assertIn("licence: Creative Commons Attribution (https://creativecommons.org/licenses/by/4.0/)", out)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.calls[1]).query)
        self.assertEqual((q["srsearch"], q["srlimit"], q["sroffset"]), (["antihydra"], ["2"], ["0"]))

    def test_search_empty_past_end_and_errors(self):
        self.answers = [("srwhat=text", 200, self.search_answer([], 3))]
        out = run("search", "x", "--offset", "5")
        self.assertIn("--offset must be below 3", out)
        self.assertFalse([c for c in self.calls if "srwhat=title" in c])
        self.answers = [("srwhat=title", 200, self.search_answer([], 0)),
                        ("srwhat=text", 200, self.search_answer([], 0, "antihydra"))]
        out = run("search", "antihdra")
        self.assertIn("No page title contains all the words.", out)
        self.assertIn("The wiki suggests: antihydra", out)
        self.answers = [("srwhat=title", 200, {"error": {"code": "srsearch-text-disabled", "info": "Search is off."}})]
        with self.assertRaisesRegex(bb.Fail, "BusyBeaverWiki: Search is off"):
            run("search", "y")
        with self.assertRaises(bb.Fail):
            run("search")

    def page_answers(self):
        return [("action=query", 200, self.wiki_pages([{
                    "title": "BB(6)", "pageid": 125, "revisions": [{"revid": 10804, "timestamp": "2026-11-15T11:33:11Z"}]}])),
                ("action=parse", 200, {"parse": {"title": "BB(6)", "revid": 10804, "text": HTML}})]

    def test_page(self):
        self.answers = self.page_answers()
        out = run("page", "bb6")
        self.assertIn("BB(6)  -  BusyBeaverWiki  https://wiki.bbchallenge.org/wiki/BB(6)", out)
        self.assertIn("Revision 10804 of 2026-11-15 11:33:11 UTC", out)
        self.assertIn("Sections: 1 History (", out)
        self.assertIn("1.1 Sub part (", out)
        self.assertIn('Source: "BB(6)", BusyBeaverWiki, revision 10804 (2026-11-15), '
                      'https://wiki.bbchallenge.org/w/index.php?oldid=10804', out)
        self.assertIn("licence: Creative Commons Attribution (https://creativecommons.org/licenses/by/4.0/)", out)
        self.assertIn("oldid=10804", self.calls[1])
        out = run("page", "BB(6)", "--section", "sub", "--lines", "1")
        self.assertIn("=== Sub part ===", out)
        self.assertNotIn("- two", out)
        self.assertIn("shown of this section's lines", out)
        self.assertNotIn("== History ==", out.split("Sections:")[1])
        out = run("page", "BB(6)", "--section", "2")
        self.assertIn("Pascal Michel", out)
        with self.assertRaisesRegex(bb.Fail, "no section"):
            run("page", "BB(6)", "--section", "Nothing")
        with self.assertRaisesRegex(bb.Fail, "matches several sections"):
            run("page", "BB(6)", "--section", "r")
        self.assertEqual(len(self.calls), 2)                   # all from the cache after the first run

    def test_page_missing_and_invalid(self):
        self.answers = [("action=query", 200, self.wiki_pages([{"title": "Nothing here", "missing": True}]))]
        with self.assertRaisesRegex(bb.Fail, "has no page 'Nothing here'"):
            run("page", "Nothing", "here")
        for bad in (["BB(6)#History"], ["a|b"], ["BB(6)", "--all", "--lines", "5"], ["BB(6)", "--links"], []):
            with self.assertRaises(bb.Fail):
                run("page", *bad)
        self.answers = [("action=query", 200, self.wiki_pages([{"title": "Special:Random", "ns": -1, "special": True}]))]
        with self.assertRaisesRegex(bb.Fail, "special page"):
            run("page", "Special:Random")

    def test_wiki_unavailable_is_reported_in_machine(self):
        self.answers = [("/machine/7410754/decider", 200, {"decider_file": FAR}),
                        ("/machine/7410754", 200, {"machine_code": SEED, "machine_id": 7410754, "status": "decided"}),
                        ("action=query", 200, bb.Fail("cannot reach wiki.bbchallenge.org"))]
        self.assertIn("Wiki:     not checked (cannot reach wiki.bbchallenge.org)", run("machine", "7410754"))


class Network(unittest.TestCase):
    """fetch() and spaced() with a fake clock and a fake opener."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = bb.CACHE, bb.time
        bb.CACHE = Path(self.tmp.name) / "c"
        self.elapsed, self.slept = 1000.0, []
        test = self

        class Clock:
            @staticmethod
            def time():
                return test.elapsed

            @staticmethod
            def monotonic():
                return test.elapsed

            @staticmethod
            def sleep(s):
                test.slept.append(s)
                test.elapsed += s
        bb.time = Clock

    def tearDown(self):
        bb.CACHE, bb.time = self.saved
        self.tmp.cleanup()

    def test_spacing_across_runs(self):
        self.assertEqual(bb.spaced(lambda: 1), 1)
        self.assertEqual(self.slept, [])
        self.elapsed += 0.25
        bb.spaced(lambda: 2)
        self.assertEqual(self.slept, [0.75])
        (bb.CACHE / "last-request").write_text(repr(self.elapsed + 3600))   # a stamp in the future
        bb.spaced(lambda: 3)
        self.assertEqual(self.slept[-1], bb.SPACING)

    def test_waiting_run_uses_the_answer_cached_meanwhile(self):
        do = Mock()
        self.assertEqual(bb.spaced(do, lambda: "hit"), "hit")
        do.assert_not_called()
        self.assertEqual(self.slept, [])

    def test_answer_cached_during_spacing_skips_request(self):
        bb.spaced(lambda: None)
        request = Mock()
        before = Mock(side_effect=[None, "cached while waiting"])
        self.assertEqual(bb.spaced(request, before), "cached while waiting")
        request.assert_not_called()
        self.assertEqual(self.slept, [bb.SPACING])

    def test_unusable_cache_stops_before_request(self):
        bb.CACHE.parent.mkdir(parents=True, exist_ok=True)
        bb.CACHE.write_text("a file, not a directory")
        do = Mock()
        with self.assertRaisesRegex(bb.Fail, "writable cache"):
            bb.spaced(do)
        do.assert_not_called()

    def test_http_errors(self):
        url = bb.API + "/machine/1"
        cases = ((500, {}, b"<html>Internal Server Error</html>", "the API answers 500"),
                 (429, {"Retry-After": "3600"}, b"", "Retry after at least 3600 seconds"),
                 (302, {"Location": "https://example.org/"}, b"", "HTTP 302"),
                 (404, {}, b'{"error": "no such thing"}', "HTTP 404: no such thing"))
        for code, headers, body, msg in cases:
            reply = urllib.error.HTTPError(url, code, "", headers, io.BytesIO(body))
            with patch.object(bb.OPENER, "open", side_effect=reply) as opener:
                with self.assertRaisesRegex(bb.Fail, msg):
                    bb.fetch(url)
                opener.assert_called_once()
        self.assertIsNone(bb.NoRedirect().redirect_request(None, None, 302, "", {}, url))

    def test_retry_then_success_and_accepted_statuses(self):
        url = bb.API + "/machine/equivalent/x"
        busy = urllib.error.HTTPError(url, 503, "", {"Retry-After": "2"}, io.BytesIO(b""))
        refused = urllib.error.HTTPError(url, 400, "", {}, io.BytesIO(b'{"error": "bad"}'))
        with patch.object(bb.OPENER, "open", side_effect=[busy, refused]) as opener:
            self.assertEqual(bb.fetch(url, accept=(200, 400)), (400, b'{"error": "bad"}'))
            self.assertEqual(opener.call_count, 2)

    def test_html_answer_with_status_200_is_refused_and_not_cached(self):
        class Reply(io.BytesIO):
            status = 200
        with patch.object(bb.OPENER, "open", return_value=Reply(b"<html>Maintenance</html>")):
            with self.assertRaisesRegex(bb.Fail, "did not answer with JSON"):
                bb.api_decider(5)
        self.assertFalse(bb.cache_file(bb.API + "/machine/5/decider").exists())


if __name__ == "__main__":
    unittest.main()
