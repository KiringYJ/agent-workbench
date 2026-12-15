# Check a mathematical proof or refutation

Adapted from Open Math OS's `siege-workflow`. See [NOTICE.md](../NOTICE.md).

## What to check

- For a new candidate, put its exact statement and complete argument in
  `D/checks/<id>-proof.md` or point the ledger entry to an existing clean copy.
- For a supplied proof, record the statement exactly in `D/problem.md` and
  the supplied statement and proof in `D/checks/claim.md`. Add the goal as
  `OPEN --goal`, then record the submitted candidate as `PROVED --on <goal-id>`
  with its locator. The candidate's ledger entry precedes verification.
- Give readers the clean statement and proof, with dependencies and sources.
  Keep exploratory notes and previous reviewers' verdicts out of an
  independent review. If the argument changes, record a new candidate and
  review the exact revision reported.

## Check the argument

- Match the statement's objects, quantifiers, domains, and hypotheses. Trace
  every implication and case, including degenerate and boundary inputs.
- Verify cited results and their hypotheses where used. Look for circular use,
  dropped cases, and claims stronger than the cited source.
- Record a specific gap by locating the step and naming the missing implication
  or counterexample. Record uncertainty separately, with what would resolve it.
- Write the outcome and coverage in `checks/<id>-read.md`. Use check kind
  `self` for the author, `model` for a different agent, or `person` for an
  actual human review. Record the reviewer and exact artifact checked.

## Recompute and check formally

- When a proof depends on computations, rerun those computations independently
  and compare against hand-verifiable examples. Record versions, commands,
  exit status, output, and covered range. Small-case tests can expose a false
  general claim. Record a `compute` check for the evidence it covers.
- When an existing Lean statement is available or formalization is requested,
  use `lean-workflow` and `lean-statement-audit` if available. Run the proof
  and inspect `#print axioms`. Confirm the statement, hypotheses, and allowed
  dependencies match before recording a `lean` check. An audit of a weaker
  statement supplies evidence only for that statement.
- Request an independent reading when required by the user or project, or
  when useful for consequential results and permitted by the host. Give it
  the clean argument and ask for a located first gap or a report of what was
  checked. Record a required but unavailable check as missing.

## Record the verdict

- Use `ledger add D CHECK "PASS: <coverage>" --on <id> --kind <kind> --at <file>`
  or `"GAP: <step and why>"` with its evidence. A gate pass needs a whole
  argument reading or matching Lean check. A self-reading has limited
  independence. Recomputations can support the argument or refutation.
- For a confirmed gap, retract the candidate. A repaired argument is a new
  candidate. A broken proof leaves the theorem open unless separate evidence
  establishes or refutes it. A refutation needs a verified counterexample
  satisfying all hypotheses or another proof of the negation.
- Run `ledger gate D`. Report the checked argument and scope, an open
  obligation, or a refutation as the evidence warrants. Distinguish a gap in
  the supplied argument from the status of its mathematical statement.
