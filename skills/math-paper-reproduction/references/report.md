# Report (`D/REPORT.md`)

Adapted from Open Math OS's `math-paper-reproduction`. See [NOTICE.md](../NOTICE.md).

Open with the title, the exact version and a status line:

> `n` results inventoried, `k` formalized; `j` proved as the paper states them (`i` of these
> from external assumptions, `v` resting on one checked only against the paper's statement;
> `f1` following the paper, `f2` repaired, `f3` alternative proofs, `f4` no proof in the paper);
> `c` refuted, `d` proved only in modified form, `o` formalized but not proved; issues: `f`
> fatal, `m` major, `s` minor confirmed (`p` of all confirmed repaired), `u` suspected;
> reproduction: `r` of `t` items agree.

Count each paper result once, under one disposition: refuted when its negation is proved with
all its hypotheses in force (a proved correction does not change that); modified when it is
neither proved nor refuted as stated and a variant is proved. A refutation or variant that uses
an `E` carries that assumption's check, in its row and as a count in the line. Counterexamples
and corrections are sub-rows, outside these totals. A reproduction item agrees only on its whole
declared target; a check over a bounded range is partial and counted apart. For a partial
inventory write "at least `n` results inventoried". When stage 4 did not run, write "Lean: not
run" or "Lean: not applicable" instead of its counts.

Then these sections, in this order:

1. **Paper and scope.** Authors, title, version, source URL, date obtained; what the report
   covers and what it does not.
2. **Main results and proof strategy**, from `claims.md`.
3. **Issues.** Table: id, location, kind, severity, status, evidence (short), Lean name.
4. **Reproduction.** Table: item, method and evidence (script and output file, or Lean name),
   expected (with tolerance), observed, verdict.
5. **Lean status.** Use one row per `R` id and record paper label, Lean names,
   statement fidelity (exact, modified with issue id, or unformalized with reason),
   formal disposition (proved as stated, conditional with `E` ids and their
   checks, refuted with counterexample, or open with reason), and proof fidelity
   (follows the paper, repaired with issue id, alternative proof, no source
   proof, or n/a). Label any proved variant separately.
6. **External assumptions.** Table: `E` id, reference, Lean name and statement, check, used by
   (`R` ids), small-case test.
7. **Commands and versions.** Toolchain, Mathlib revision, build and audit commands with their
   exit codes, the path to `audit.txt`.
8. **Not done.** Results not formalized and why; checks skipped and why; who reviewed what (your
   own reading is not independent).
