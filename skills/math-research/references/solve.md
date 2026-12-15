# Solve a hard mathematical problem

Adapted from Open Math OS's `siege-workflow`. See [NOTICE.md](../NOTICE.md).

## Set up or resume

- On a new problem, create `D/work/` and `D/checks/`. Put the exact statement
  in `D/problem.md` and record objects, quantifiers, assumptions, and acceptance
  criteria in `D/notes.md`.
- Record the goal with `ledger add D OPEN "<statement>" --goal --at problem.md`.
  On resumption, run `ledger status D`, read the notes, and continue from open
  obligations. If the script reports an altered ledger, compare with a known
  good copy and resolve the discrepancy before adding entries.
- When lookup is appropriate and permitted, check primary sources for known
  results and applicable hypotheses. Use `math-pdf-reader` for source fidelity
  and `math-databases` for relevant catalogues when available. Record the exact
  source, version, and anchor and keep the user's lookup and scope constraints.

## Work and record

1. Try the direct argument. Record settled steps and their evidence in the
   notes before pursuing longer branches. Give important claims ledger IDs.
2. Record a candidate as `PROVED` or `REFUTED` with an argument locator
   (`--at` is a file in `D`, optionally with an anchor). In the entry text,
   cite dependencies as `#N`. Use `--on N` to identify the open statement
   being settled. A proof citing its own target as a premise is circular.
   The gate follows dependencies in both the statement and the solution.
   Reserve `--on` the goal for a result with all its quantifiers
   and hypotheses. Mark a restricted result `--case`.
3. Record an unproved dependency as `OPEN` and a set-aside approach as
   `TRIED --on N`, with the obstruction. Use `RETRACT --on N` when evidence
   invalidates a claim, then retract or rederive claims that used it. Keep
   source-reported results, assumptions, computations, and conjectures
   identifiable in the notes and final proof.
4. Use computations to test a mechanism. Check your code against hand-worked
   examples and record the actual range tested. Label a broader pattern as an
   open claim. When Lean work is in scope, use `lean-workflow` if available.

## Checkpoint and change approach

At the end of a line of attack, run `ledger checkpoint D`. New settled claims
outside special cases count as progress in the ledger. Assess whether they
address the goal's actual obstruction. At two stalled checkpoints or on
repeating the same gap, write the missing implication and change the mechanism
or decomposition.

An independent researcher can take one bounded branch when the host and user's
constraints permit. Supply the precise claim, tested cases, verified premises,
failed attempts, resource limits, and evidence required. Keep a candidate
argument in a local file and review it before using it. Record unsupported
lemmas as open and unsuccessful approaches as tried.

## Finish

1. Check the candidate under [Check](check.md), then run `ledger gate D`.
2. Write a self-contained `D/proof.md` beginning with **Status**. Include the
   exact disposition, conditions and hypotheses, gate outcome, actual check
   coverage, gaps or skipped checks, and sources. An unclosed goal warrants the
   strongest justified partial result and the exact remaining obligation.
3. When pursuing a stronger statement, record it as a separate open entry.
   Retain the settled original goal as a fallback.
