# Adapted for agent-workbench from Open Math OS's siege-workflow. See NOTICE.md.
"""Run with python -B -m unittest discover -s skills/math-research/scripts."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("ledger.py")


class Ledger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.d = self.root / "research" / "p"
        (self.d / "checks").mkdir(parents=True)
        (self.d / "problem.md").write_text("Statement.\n")
        (self.d / "notes.md").write_text("1. A step.\n2. Another step.\n")

    def tearDown(self):
        self.tmp.cleanup()

    def run_ledger(self, *args, ok=True):
        r = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPT), *args], cwd=self.root,
                           capture_output=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0 if ok else 1, r.stdout + r.stderr)
        return (r.stdout if ok else r.stderr).strip()

    def add(self, *args, ok=True):
        return self.run_ledger("add", "research/p", *args, ok=ok)

    def gate(self):
        return self.run_ledger("gate", "research/p").splitlines()[0]

    def test_goal_proved_and_checked_by_a_model(self):
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        self.add("PROVED", "the goal", "--on", "1", "--at", "notes.md#2")
        self.assertEqual(self.gate(), "NOT YET: #2 has no check: check it (references/check.md)")
        self.add("CHECK", "PASS: every step read", "--on", "2", "--kind", "model", "--at", "notes.md")
        self.assertEqual(self.gate(), "PROVED #2. The argument was checked by: model.")

    def test_gate_wording_by_check_kind(self):
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        self.add("PROVED", "the goal", "--on", "1", "--at", "notes.md")
        self.add("CHECK", "PASS: values recomputed", "--on", "2", "--kind", "compute", "--at", "notes.md")
        self.assertTrue(self.gate().startswith("NOT YET: #2 has only computation checks"))
        self.add("CHECK", "PASS: read", "--on", "2", "--kind", "self", "--at", "notes.md")
        self.assertIn("read only by the model that wrote it", self.gate())

    def test_goal_resting_on_an_open_entry_is_refused(self):
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        self.add("OPEN", "lemma B")
        self.add("PROVED", "the goal, by #2", "--on", "1", "--at", "notes.md")
        self.add("CHECK", "PASS: read", "--on", "3", "--kind", "model", "--at", "notes.md")
        self.assertEqual(self.gate(), "NOT YET: #3 rests on #2, still OPEN")
        self.add("PROVED", "lemma B", "--on", "2", "--at", "notes.md#1")
        self.assertEqual(self.gate(), "PROVED #3. The argument was checked by: model.")

    def test_retracting_the_proof_of_a_cited_lemma(self):
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        self.add("OPEN", "lemma B")
        self.add("PROVED", "lemma B", "--on", "2", "--at", "notes.md")
        self.add("PROVED", "the goal, by #2", "--on", "1", "--at", "notes.md")
        self.add("CHECK", "PASS: read", "--on", "4", "--kind", "model", "--at", "notes.md")
        out = self.add("RETRACT", "lemma B's proof is wrong", "--on", "3")
        self.assertIn("resting on #3 or #2: #4", out)
        self.assertEqual(self.gate(), "NOT YET: #4 rests on #2, still OPEN")

    def test_goal_resting_on_a_refuted_entry_is_refused(self):
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        self.add("OPEN", "lemma B")
        self.add("REFUTED", "lemma B fails at n = 3", "--on", "2", "--at", "notes.md")
        self.add("PROVED", "the goal, by #2", "--on", "1", "--at", "notes.md")
        self.add("CHECK", "PASS: read", "--on", "4", "--kind", "model", "--at", "notes.md")
        self.assertEqual(self.gate(), "NOT YET: #4 rests on #2, which was refuted")

    def test_goal_resting_directly_on_refutation_is_refused(self):
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        self.add("REFUTED", "lemma B fails at n = 3", "--at", "notes.md")
        self.add("PROVED", "the goal, by #2", "--on", "1", "--at", "notes.md")
        self.add("CHECK", "PASS: read", "--on", "3", "--kind", "self", "--at", "notes.md")
        self.assertEqual(self.gate(), "NOT YET: #3 rests on #2, which was refuted")

    def test_gate_rejects_proof_by_its_own_open_goal(self):
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        self.add("PROVED", "the goal follows from #1", "--on", "1", "--at", "notes.md")
        self.add("CHECK", "PASS: read", "--on", "2", "--kind", "model", "--at", "notes.md")
        self.assertIn("circular dependency", self.gate())

    def test_settling_a_claim_preserves_its_recorded_dependencies(self):
        statement = self.d / "lemma.md"
        statement.write_text("Statement of reduction.", encoding="utf-8")
        self.add("OPEN", "lemma A")
        self.add("OPEN", "a reduction using #1", "--at", "lemma.md")
        self.add("PROVED", "the reduction", "--on", "2", "--at", "notes.md")
        self.add("OPEN", "goal", "--goal", "--at", "problem.md")
        self.add("PROVED", "the goal by #3", "--on", "4", "--at", "notes.md")
        self.add("CHECK", "PASS: read", "--on", "5", "--kind", "model", "--at", "notes.md")
        self.assertIn("still OPEN", self.gate())
        self.add("PROVED", "lemma A", "--on", "1", "--at", "notes.md")
        self.assertTrue(self.gate().startswith("PROVED #5."))
        statement.write_text("Different statement.", encoding="utf-8")
        self.assertIn("evidence for #2 changed", self.gate())
        statement.write_text("Statement of reduction.", encoding="utf-8")
        self.add("RETRACT", "wrong premise", "--on", "2")
        self.assertIn("retracted", self.gate())

    def test_gate_rejects_cycle_through_open_entries(self):
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        self.add("OPEN", "lemma B")
        self.add("PROVED", "lemma C by #2", "--at", "notes.md")
        self.add("PROVED", "lemma B by #3", "--on", "2", "--at", "notes.md")
        self.add("PROVED", "the goal by #2", "--on", "1", "--at", "notes.md")
        self.add("CHECK", "PASS: read", "--on", "5", "--kind", "self", "--at", "notes.md")
        self.assertIn("circular dependency", self.gate())

    def test_gate_rejects_proof_changes_and_missing_check_evidence(self):
        proof = self.d / "notes.md"
        review = self.d / "checks" / "review.md"
        review.write_text("Proof read.", encoding="utf-8")
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        self.add("PROVED", "the goal", "--on", "1", "--at", "notes.md")
        self.add("CHECK", "PASS: read", "--on", "2", "--kind", "self", "--at", "checks/review.md")
        self.assertTrue(self.gate().startswith("PROVED #2."))
        original = proof.read_bytes()
        proof.write_text("Edited proof.", encoding="utf-8")
        self.assertIn("evidence for #2 changed", self.gate())
        proof.write_bytes(original)
        review.unlink()
        self.assertTrue(self.gate().startswith("NOT YET: locator checks/review.md"))

    def test_brought_proof_of_a_false_statement(self):
        self.add("OPEN", "the statement", "--goal", "--at", "problem.md")
        self.add("PROVED", "the statement, as claimed", "--on", "1", "--at", "notes.md")
        self.add("CHECK", "GAP: step 4 fails at n = 40", "--on", "2", "--kind", "model", "--at", "notes.md")
        self.assertEqual(self.gate(), "NOT YET: unresolved GAP on #2")
        self.add("RETRACT", "step 4 fails", "--on", "2")
        self.add("REFUTED", "n = 40 is a counterexample", "--on", "1", "--at", "notes.md")
        self.assertEqual(self.gate(), "NOT YET: #5 has no check: check it (references/check.md)")
        self.add("CHECK", "PASS: the witness meets all premises", "--on", "5", "--kind", "self", "--at", "notes.md")
        self.assertTrue(self.gate().startswith("REFUTED #5."))

    def test_a_case_does_not_settle_the_goal(self):
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        out = self.add("PROVED", "the goal for n < 10", "--on", "1", "--case", "--at", "notes.md", ok=False)
        self.assertIn("a case does not settle an OPEN entry", out)
        self.add("OPEN", "all integers")
        out = self.add("PROVED", "the nonnegative integers", "--on", "2", "--case", "--at", "notes.md", ok=False)
        self.assertIn("a case does not settle an OPEN entry", out)

    def test_hand_edit_blocks_add_and_gate_until_undone(self):
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        ledger = self.d / "ledger.md"
        before = ledger.read_text(encoding="utf-8")
        ledger.write_text(before + "2. CHECK #1 [model]: PASS: invented — notes.md\n", encoding="utf-8")
        self.assertIn("edited by hand", self.add("OPEN", "lemma", ok=False))
        self.assertIn("edited by hand", self.gate())
        ledger.write_text(before, encoding="utf-8")
        self.add("OPEN", "lemma")

    def test_missing_ledger_with_stale_checksum_does_not_reset(self):
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        ledger = self.d / "ledger.md"
        ledger.unlink()
        self.assertIn("WARNING", self.run_ledger("status", "research/p"))
        self.assertIn("edited by hand", self.gate())
        self.assertIn("edited by hand", self.add("OPEN", "a replacement", "--goal", ok=False))
        self.assertFalse(ledger.exists())

    def test_ledger_and_checksum_cannot_be_symbolic_links(self):
        target = self.root / "other-file"
        target.write_text("Outside the problem directory.", encoding="utf-8")
        for name in ("ledger.md", ".ledger.sha256"):
            with self.subTest(name=name):
                link = self.d / name
                try:
                    link.symlink_to(target)
                except (OSError, NotImplementedError):
                    self.skipTest("Cannot create symlinks on this host")
                try:
                    self.assertIn("must be a regular file", self.add("OPEN", "a goal", "--goal", ok=False))
                    self.assertEqual(target.read_text(encoding="utf-8"), "Outside the problem directory.")
                finally:
                    link.unlink()

    def test_bad_input_is_refused(self):
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        self.assertIn("TEXT comes right after STATUS", self.add("OPEN", "--goal", "x", ok=False))
        self.assertIn("does not exist", self.add("PROVED", "x", "--at", "/etc/hosts", ok=False))
        self.assertIn("does not exist", self.add("PROVED", "x", "--at", "checks", ok=False))
        self.assertIn("does not exist", self.add("PROVED", "x", "--at", "person:reviewer", ok=False))
        self.assertIn("no step 9", self.add("PROVED", "x", "--at", "notes.md#9", ok=False))
        self.assertIn("is a status, not a command", self.run_ledger("PROVED", "research/p", ok=False))

    def test_checkpoint_counts_stalls(self):
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        self.assertTrue(self.run_ledger("checkpoint", "research/p").startswith("STALLED 1"))
        self.assertTrue(self.run_ledger("checkpoint", "research/p").startswith("STALLED 2"))
        self.add("PROVED", "a lemma", "--at", "notes.md")
        self.assertTrue(self.run_ledger("checkpoint", "research/p").startswith("PROGRESS"))

    def test_refuting_goal_may_mention_goal_number(self):
        self.add("OPEN", "the goal", "--goal", "--at", "problem.md")
        self.add("REFUTED", "n = 40 refutes #1", "--on", "1", "--at", "notes.md")
        self.add("CHECK", "PASS: checked at n = 40", "--on", "2", "--kind", "self", "--at", "notes.md")
        self.assertTrue(self.gate().startswith("REFUTED #2."))


if __name__ == "__main__":
    unittest.main()
