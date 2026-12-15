# Lean reproduction

Adapted from Open Math OS's `math-paper-reproduction`. See [NOTICE.md](../NOTICE.md).

## Setup and layout

- Use an existing trusted Lake project's pinned Lean and Mathlib setup. Put
  reproduction modules in a project-approved namespace or an isolated package
  using already available dependencies and project-approved pins. Use the
  project's documented replay route for a prebuilt environment. Record the
  toolchain, Mathlib revision, and module paths. Keep the project's pins and
  shared artifacts intact. If the prerequisites are missing, report the Lean
  stage as unrun.
- Keep definitions and notation in a definitions module, and results in
  modules aligned with the paper's sections. Add the `R` id, label, and source
  location to each theorem's docstring. Keep a statement awaiting proof as a
  `Prop` definition or a statement in the inventory.
- Add an audit module that imports all reproduction modules and contains
  `#print axioms` for every theorem cited in the report, including variants,
  counterexamples, and any formal reproduction evidence.

## External results

- Record each imported fact as an `E` item in `claims.md`, identifying the
  reference, statement, and uses. Keep results cited as background without
  proof dependencies in the inventory.
- Check the exact statement and its hypotheses against the cited source or an
  identified library theorem. Record “source checked,” “matched to
  <library declaration>,” or “paper's statement only.” Report unavailable
  sources and mismatches at their use sites. Test small and degenerate cases
  when cheap.
- A formal proof following the paper may invoke a verified library equivalent
  or carry the cited fact as an explicit named hypothesis. Use an
  `External.lean` module for named propositions when useful. If the user or
  project specifically permits stand-in axioms, declare them in that module
  with their `E` ids and provenance. Never add an assumption to bypass a
  paper-owned obligation. Verify the source's hypotheses at each application.
- Record assumptions disclosed by the theorem type as well as those shown by
  `#print axioms`. Compare actual dependencies to the paper's proof, including
  library equivalents and any citation bypassed in a replacement proof. Report
  a proof from stand-in axioms or named external hypotheses as conditional.
  Evidence from an inapplicable, misquoted, or refuted premise leaves that
  obligation open.

## Statement and proof fidelity

- Compare formal definitions, notation, binder scope, quantifier order, implicit
  premises, domains, nonemptiness, and behavior at zero with the source.
  Check all standing hypotheses and Lean-specific operations such as
  natural-number subtraction or division.
- Start with the paper's argument and name helper lemmas by the steps they
  discharge. Record the location and justification for each repair. A supplied
  proof, a faithful reconstruction, a repair, and an alternative proof can
  establish the same statement with different evidence about the paper's argument.
- Keep a theorem for a corrected or weakened formulation distinct from the
  source claim. To refute the source claim, establish its negation or verify a
  counterexample satisfying all its hypotheses. A failure of a proof step
  establishes an issue in the argument and can leave the theorem open.

## Audit

From the trusted Lake project root, build the exact audit module with
`lake build +Lib.Reproduction.Audit` and run `lake env lean Lib/Reproduction/Audit.lean`
with the actual module name and path. Record commands, exit codes, and complete
output under `D`. Use a fresh build output location or verify that the targeted
build refreshed the affected modules for the final inputs. Audit failures,
timeouts, and missing per-theorem axiom records leave the affected claims
unverified.

Inspect the paper-owned modules and build output for admitted proofs,
unapproved axioms, and native decision procedures. Read each theorem's full
axiom list and compare by exact name. Accept the project's allowed axioms
(normally `propext`, `Classical.choice`, and `Quot.sound`) and only explicitly
permitted external axioms, which must be reported. An audit citing `sorryAx`,
an unrecognized trust dependency, or an unchecked theorem gives no formal proof
credit. Report the compiled proposition and proof fidelity with the audit
result.
