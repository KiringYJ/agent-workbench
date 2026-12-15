---
name: lean-workflow
description: Write, repair, or explain Lean 4 proofs in an existing project. Use for finding lemmas and imports in pinned dependencies, translating mathematical arguments, debugging proof goals, and validating focused changes.
---

<!-- agent-workbench: managed portable-skill -->

# Lean proof development

Use the `lean-workflow` entry in the project guide's **Skill Model and Reasoning Routing** table and resolve its tier through the active platform binding.

1. Read local instructions, the pinned toolchain and Lake configuration, and the affected declarations. Identify the goal, relevant definitions, and mathematical source if supplied. Preserve premises, carriers, quantifier order, and witness dependencies.
2. Search the project and its pinned dependencies by namespace, type, or goal. Check candidate signatures, implicit arguments, and imports locally before relying on them.
3. Make the smallest coherent proof or API change. Prove intermediate obligations in local steps or reusable lemmas. Preserve dependency pins and build caches, and follow the project's rules for exploratory proof holes. Never use a custom axiom to close a goal.
4. Use the project's check command. With an installed pinned toolchain and prepared dependencies, a focused check might be `lake env lean File.lean` or `lake build Project.Module`. Check affected consumers if an interface changed. Keep exploratory diagnostics out of delivered code.
5. Report exactly what compiled, open goals, and any changes to theorem statements or trust assumptions. If local compilation is unavailable, identify the unchecked claims.

Read [Search, proof patterns, and style](references/proof-development.md) for tactics and declaration discovery. Read [Analysis proof patterns](references/analysis.md) when estimates, structured carriers, or integrability are the obstacle.

Use `lean-statement-audit` for a source correspondence review, `lean-elaboration` for performance investigations, and `lean-project-architecture` for module, campaign, or release design when available.

Adapted for agent-workbench. See [sources and changes](NOTICE.md).
