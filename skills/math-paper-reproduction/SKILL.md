---
name: math-paper-reproduction
description: Reproduce or audit a specific version of a paper by mapping its claims and dependencies, checking its arguments, recomputing results, and recording Lean proof and statement fidelity where applicable. Use for a paper provided as a PDF, TeX source, arXiv identifier, DOI, or other cited version.
---

<!-- agent-workbench: managed portable-skill -->

# Math Paper Reproduction

Adapted from Open Math OS's `math-paper-reproduction`. See
[NOTICE.md](NOTICE.md) and [LICENSE](LICENSE).

## Dispatch

Use the `math-paper-reproduction` entry in `AI_AGENT_GUIDE.md`'s **Skill Model
and Reasoning Routing** table and resolve each stage through the active
platform binding. The default is `research-math`. Keep scope, evidence, and
final dispositions with the orchestrator. Route literal extraction to
`peripheral` and consequential proof gaps to `critical-proof`. Use bounded
independent lanes when they add useful coverage.

## Workflow

For a read-only review or analysis, apply the relevant checks to the available
evidence and report in the conversation. For reproduction files, use project
conventions or `D = reproductions/<slug>/` when there are none. Follow the main
results' dependency chain first.

1. **Inventory** the exact version and separate the paper's own results
   (`R1`, …) from its imported results (`E1`, …). Follow
   [Read and audit](references/read.md#obtain-the-exact-version).
2. **Audit** the arguments and citations. Preserve exact source claims and
   record issues with their location, evidence, and consequence. Follow
   [Read and audit](references/read.md#audit).
3. **Reproduce** computational and empirical claims by
   [Recompute and compare](references/reproduce.md).
4. **Replay in Lean** when applicable and in scope. Follow
   [Lean reproduction](references/lean.md) to record source-statement fidelity,
   formal proof status, proof fidelity, and external assumptions independently.
5. **Report** coverage, exact dispositions, and missing work using
   [Report](references/report.md).

Use `math-pdf-reader` for source fidelity, `math-databases` for appropriate
catalogues, `lean-workflow` for proof development, and `lean-statement-audit`
for statement checks when available. Work with the project and tools already
available. If the paper's text is inaccessible, report which version is needed.
If Lean or required inputs are unavailable, finish the eligible stages and
report what could be checked.
