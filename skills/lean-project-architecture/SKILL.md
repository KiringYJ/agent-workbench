---
name: lean-project-architecture
description: Plan or refactor a Lean 4 formalization around source results, reusable APIs, module boundaries, and acyclic imports. Use for dependency planning, coordinated proof campaigns, module migration, or release preparation.
---

<!-- agent-workbench: managed portable-skill -->

# Lean project architecture

Use the `lean-project-architecture` entry in the project guide's **Skill Model and Reasoning Routing** table and resolve its tier through the active platform binding.

1. Read the repository rules and any mathematical source. Identify the results that must remain stable, including their premises, carriers, quantifiers, and witness dependencies. Inspect the pinned dependencies for reusable APIs.
2. Map actual proof dependencies before assigning files. A lightweight plan lists source results, prerequisites, open questions, and the next provable steps. An obligation attached to a proof edge belongs in the proof or in a separately proved helper.
3. Form an acyclic import graph. Place definitions and access lemmas with their reusable consumers in mind, and separate infrastructure from source-specific assembly. Choose file boundaries by cohesive APIs. Preserve visibility and import conventions supported by the pinned toolchain.
4. For authorized parallel work, specify owned files, exact proof targets, allowed dependencies, check commands, and a handoff. Coordinate changes to shared APIs and validate the integrated result.
5. Build affected targets and consumers, and report changes to public declarations, evidence, and open obligations.

| Task | Reference |
|---|---|
| Working in or migrating to the Lean module system | [Module system](references/module-system.md) |
| Working on a campaign that adopts frozen declarations | [Frozen declaration campaigns](references/frozen-campaign.md) |
| Preparing a public or registry release | [Release preparation](references/release.md) |

Use `lean-statement-audit` for dedicated source fidelity review and `lean-elaboration` to measure performance when available. Select these by task.

Adapted for agent-workbench. See [sources and changes](NOTICE.md).
