---
name: math-research
description: Work through a hard mathematical problem or audit a proof using an append-only claims ledger, explicit proof obligations, and checks of the exact argument. Use for a proof, counterexample, classification, or gap analysis that needs a durable record of what was established.
---

<!-- agent-workbench: managed portable-skill -->

# Math Research

Adapted from Open Math OS's `siege-workflow`. See [NOTICE.md](NOTICE.md) and
[LICENSE](LICENSE).

## Dispatch

Use the `math-research` entry in `AI_AGENT_GUIDE.md`'s **Skill Model and Reasoning
Routing** table and resolve each stage through the active platform binding.
The default is `research-math`. Keep orchestration direct. Use
`critical-proof` for main theorems, potentially fatal gaps, or a genuine impasse.
Dispatch bounded independent approaches or reviews only when useful or required.

## Workflow

For a read-only review or analysis, follow the mathematical checks using the
existing evidence and report in the conversation. Use the workspace workflow
below when the requested deliverable includes files.

1. Choose or resume a problem directory `D`, using the project's conventions or
   `research/<slug>/` if there are none. Preserve the exact statement and agree on
   the target when ambiguity changes what would count as a solution.
2. Follow [Solve](references/solve.md) to track dependencies, attempts, open
   obligations, and progress. For a submitted proof start at
   [Check](references/check.md#what-to-check).
3. Follow [Check](references/check.md) to examine the exact candidate argument.
   Record confirmed gaps and retain separate evidence for each check.
4. Run the ledger gate and write `D/proof.md` with the strongest supported
   result, evidence, and remaining gaps or checks.

From the project root, use Python 3 to run the installed
[scripts/ledger.py](scripts/ledger.py), passing the path to `D`. The
references abbreviate `python <skill-dir>/scripts/ledger.py` as `ledger`. Only
the orchestrator writes the ledger. Store candidate proofs and check reports
in stable files so their hashes stay valid between runs. A gate pass checks
the bookkeeping for recorded evidence. Assess the mathematics and the
coverage and independence of the actual checks before reporting a conclusion.
When Python is unavailable, retain the argument and findings and report the
gate as unrun.
