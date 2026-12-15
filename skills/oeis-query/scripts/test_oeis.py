# Modified for Agent Workbench: replace the captured OEIS response with a synthetic fixture.
"""Offline tests for oeis.py. Run: python -m unittest discover -s skills/oeis-query/scripts -p 'test_*.py'"""

import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("oeis", Path(__file__).resolve().with_name("oeis.py"))
oeis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oeis)


class ANumbers(unittest.TestCase):
    def test_forms(self):
        for s in ("A000108", "a108", "108", "000108"):
            self.assertEqual(oeis.anumber(s), "A000108")

    def test_refusals(self):
        for s in ("St000018", "A12345678", "1,2,5"):
            with self.assertRaises(oeis.Fail):
                oeis.anumber(s)


# Synthetic wire-format fixture.
TEXT = """# Example response

Search: seq:2,4,8,16,32
Showing 1-2 of 2

%I A900001
%S A900001 1,2,4,8,16,
%T A900001 32,64
%N A900001 Example sequence one.
%F A900001 a(n) = 2^n.
%F A900001 a(n+1) = 2*a(n).
%O A900001 0,2
%K A900001 nonn

%I A900002
%S A900002 0,2,4,8,16
%N A900002 Example sequence two.
%O A900002 0,2
"""


class Text(unittest.TestCase):
    def test_entries(self):
        e = oeis.entries(TEXT)
        self.assertEqual(list(e), ["A900001", "A900002"])
        self.assertEqual("".join(e["A900001"]["S"] + e["A900001"]["T"]), "1,2,4,8,16,32,64")
        self.assertEqual(len(e["A900001"]["F"]), 2)
        self.assertEqual(e["A900002"]["O"], ["0,2"])


if __name__ == "__main__":
    unittest.main()
