# Modified for Agent Workbench: run subprocesses in UTF-8 mode for redirected Windows output.
"""Tests for pibase.py on a small bundle. Run: python -m unittest discover -s skills/pi-base-query/scripts -p 'test_*.py'"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("pibase.py")


def atom(p, v=True):
    return {"kind": "atom", "property": p, "value": v}


BUNDLE = {
    "version": {"ref": "main", "sha": "0123456789abcdef"},
    "properties": [
        {"uid": "P000001", "name": "Compact", "aliases": []},
        {"uid": "P000002", "name": "$T_2$", "aliases": ["Hausdorff"]},
        {"uid": "P000003", "name": "Normal", "aliases": []},
        {"uid": "P000004", "name": "Metrizable", "aliases": []},
        {"uid": "P000005", "name": "Sequentially compact", "aliases": []},
        {"uid": "P000006", "name": "Countable", "aliases": []},
        {"uid": "P000007", "name": "Discrete", "aliases": []},
        {"uid": "P000008", "name": "Finite", "aliases": []},
    ],
    "spaces": [
        {"uid": "S000001", "name": "Unit interval", "aliases": [], "description": "[0,1]."},
        {"uid": "S000002", "name": "Stone-Čech compactification of the integers", "aliases": [], "description": "beta omega."},
        {"uid": "S000003", "name": "Unknown space", "aliases": [], "description": "Little is known."},
    ],
    "theorems": [
        # Compact and Hausdorff => Normal; Metrizable => Hausdorff; Metrizable and Compact => Sequentially compact
        {"uid": "T000001", "when": {"kind": "and", "subs": [atom("P000001"), atom("P000002")]}, "then": atom("P000003")},
        {"uid": "T000002", "when": atom("P000004"), "then": atom("P000002")},
        {"uid": "T000003", "when": {"kind": "and", "subs": [atom("P000004"), atom("P000001")]}, "then": atom("P000005")},
        # only a proof by contradiction gives Compact => Finite: not Finite gives Countable and
        # Discrete (T4, T5), which together rule out Compact (T6)
        {"uid": "T000004", "when": atom("P000008", False), "then": atom("P000006")},
        {"uid": "T000005", "when": atom("P000008", False), "then": atom("P000007")},
        {"uid": "T000006", "when": {"kind": "and", "subs": [atom("P000006"), atom("P000007")]}, "then": atom("P000001", False)},
    ],
    "traits": [
        {"space": "S000001", "property": "P000001", "value": True},
        {"space": "S000001", "property": "P000004", "value": True},
        {"space": "S000002", "property": "P000001", "value": True},
        {"space": "S000002", "property": "P000002", "value": True},
        {"space": "S000002", "property": "P000005", "value": False},
        {"space": "S000003", "property": "P000001", "value": True},
    ],
}


class PiBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bundle = Path(self.tmp.name) / "bundle.json"
        self.bundle.write_text(json.dumps(BUNDLE))

    def tearDown(self):
        self.tmp.cleanup()

    def run_pb(self, *args, ok=True):
        r = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPT), *args, "--bundle", str(self.bundle)],
                           capture_output=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0 if ok else 1, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def test_forward_deduction(self):
        out = self.run_pb("why", "S000001", "Normal")
        self.assertIn("has P000003 Normal  by T000001", out)
        self.assertIn("has P000002 $T_2$  by T000002", out)
        self.assertIn("has P000004 Metrizable  (asserted", out)

    def test_contrapositive_deduction(self):
        # beta omega is compact, Hausdorff, not sequentially compact, so (T000003) not metrizable
        out = self.run_pb("why", "S000002", "Metrizable")
        self.assertIn("lacks P000004 Metrizable  by T000003", out)

    def test_find_with_negation_counts_unknowns(self):
        out = self.run_pb("find", "compact", "hausdorff", "not sequentially compact")
        self.assertIn("S000002", out)
        self.assertNotIn("S000001  Unit", out)
        self.assertIn("(1 known; 1 more spaces are not known either way)", out)

    def test_unknown_is_not_false(self):
        out = self.run_pb("why", "S000003", "Metrizable")
        self.assertIn("is not known either way", out)

    def test_names_and_errors(self):
        self.assertIn("P000002", self.run_pb("property", "hausdorff"))
        self.assertIn("matches 2 property entries", self.run_pb("theorems", "pact", ok=False))
        self.assertIn("no property matches", self.run_pb("find", "connected", ok=False))
        out = self.run_pb("space", "unit interval")
        self.assertIn("Has (5;", out)   # sequentially compact by T000003
        self.assertIn("P000001 Compact*; P000002 $T_2$; P000003 Normal; P000004 Metrizable*; P000005 Sequentially compact", out)

    def test_implies_through_a_chain(self):
        out = self.run_pb("implies", "metrizable", "compact", "then", "normal")
        self.assertIn("Proved by π-Base's theorems: Metrizable and Compact ⇒ Normal.", out)
        self.assertIn("by T000001", out)
        self.assertIn("by T000002", out)

    def test_implies_by_contradiction(self):
        # metrizable and not sequentially compact force not compact (T000003, contrapositive)
        out = self.run_pb("implies", "metrizable", "not sequentially compact", "=>", "not compact")
        self.assertIn("Proved by π-Base's theorems", out)
        self.assertIn("by T000003", out)

    def test_implies_unsettled_lists_counterexamples(self):
        out = self.run_pb("implies", "compact", "hausdorff", "=>", "sequentially compact")
        self.assertIn("False in π-Base: each space above is a counterexample", out)
        self.assertIn("S000002", out)
        out = self.run_pb("implies", "compact", "=>", "metrizable")
        self.assertIn("False in π-Base", out)   # S000002 is compact and (deduced) not metrizable
        out = self.run_pb("implies", "normal", "=>", "compact")
        self.assertIn("Open in π-Base", out)

    def test_contradictory_premises(self):
        out = self.run_pb("implies", "metrizable", "not hausdorff", "=>", "compact")
        self.assertIn("contradict each other", out)
        self.assertIn("has P000004 Metrizable  (assumed)", out)
        self.assertIn("but T000002", out)
        self.assertIn("contradict each other", self.run_pb("implies", "compact", "not compact", "then", "hausdorff"))

    def test_refuted(self):
        # metrizable and compact force sequentially compact, so "not sequentially compact" is refuted
        out = self.run_pb("implies", "metrizable", "compact", "=>", "not sequentially compact")
        self.assertIn("Refuted by π-Base's theorems", out)
        self.assertIn("by T000003", out)
        self.assertIn("Refuted trivially", self.run_pb("implies", "metrizable", "=>", "not metrizable"))
        self.assertIn("Proved trivially", self.run_pb("implies", "metrizable", "=>", "metrizable"))

    def test_contradiction_shows_the_whole_proof(self):
        out = self.run_pb("implies", "compact", "=>", "finite")
        self.assertIn("Proved by π-Base's theorems: Compact ⇒ Finite. Assuming not Finite", out)
        self.assertIn("has P000006 Countable  by T000004", out)
        self.assertIn("has P000007 Discrete  by T000005", out)
        self.assertIn("lacks P000008 Finite  (assumed)", out)
        self.assertIn("has P000001 Compact  (assumed)", out)
        self.assertIn("but T000006", out)

    def test_contradictory_premises_come_before_trivial_cases(self):
        out = self.run_pb("implies", "metrizable", "not hausdorff", "then", "not metrizable")
        self.assertIn("contradict each other", out)

    def test_refuted_by_contradiction_with_the_conclusion(self):
        # "Compact => not Finite": nothing follows from Compact alone, but adding not Finite gives
        # Countable and Discrete (T4, T5), which rule out Compact (T6)
        out = self.run_pb("implies", "compact", "then", "not finite")
        self.assertIn("Refuted by π-Base's theorems: Compact ⇒ not Finite. Assuming not Finite", out)
        self.assertIn("but T000006", out)

    def test_property_by_id_and_argument_errors(self):
        self.assertIn("P000001  Compact", self.run_pb("property", "P000001"))
        out = self.run_pb("implies", "compact", "=", "hausdorff", ok=False)
        self.assertIn("do not delete it", out)
        self.assertIn("Write the word then", out)
        self.assertIn("at least one property", self.run_pb("find", "--all", ok=False))

    def test_diacritics_do_not_matter(self):
        self.assertIn("S000002", self.run_pb("space", "stone cech"))


if __name__ == "__main__":
    unittest.main()
