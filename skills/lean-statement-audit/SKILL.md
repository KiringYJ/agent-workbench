---
name: lean-statement-audit
description: Audit Lean 4 statements, definitions, and proof status against a mathematical source. Use to check source fidelity, hidden premises, quantifier order, carriers, canonical choices, proof holes, or axiom dependencies.
---

<!-- agent-workbench: managed portable-skill -->

# Lean statement audit

Use the `lean-statement-audit` entry in the project guide's **Skill Model and Reasoning Routing** table and resolve its tier through the active platform binding.

1. Identify the exact exported declarations, authoritative source revision and passages, and any adopted errata. Reconstruct the source claim from those passages before relying on Lean code or earlier summaries. Report fidelity as unverified when the source is unavailable.
2. Compare all explicit, implicit, and instance binders. Expand project-owned structures, predicates, typeclasses, and notation that can hide premises. Track which binder permits each dependency. Check quantifier order, carriers, endpoints, normalization, strength of conclusion, and shared constants or witnesses. If a premise is a source proof step, verify that the delivered theorem actually derives and uses it.
3. Inspect definition bodies and meaning-carrying dependencies. Check a literal formula on the full claimed domain. For a characterization, inspect Lean evidence of the defining property and the uniqueness or choice independence the source requires. An arbitrary witness can be valid when the source allows one.
4. When the pinned toolchain is available, compile the exact export and a focused application at the independently reconstructed type or defining equations. Check `#print axioms Namespace.export` and distinguish expected foundations, `sorryAx`, and additional project axioms or explicitly accepted assumptions. A successful build checks the Lean declaration independently of its correspondence with the mathematical source.
5. Report source correspondence and proof status separately, with exact locations, commands, missing or extra assumptions, and what remains unchecked. Keep audit-only work read-only apart from project-permitted scratch verification. Identify whether any requested independent review actually occurred.

Read [Frozen declaration audit](references/frozen-audit.md) only for an adopted frozen-declaration workflow or when the user asks for that process. Follow the repository's own manifest and change-control rules.

Adapted for agent-workbench. See [sources and changes](NOTICE.md).
