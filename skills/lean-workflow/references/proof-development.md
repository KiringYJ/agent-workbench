# Search, proof patterns, and style

Adapted for agent-workbench. See [sources and changes](../NOTICE.md).

## Find an existing declaration

- Search by the main operation, namespace, or recast goal. For example, use `rg -n 'theorem .*Continuous' Mathlib/Topology` from the pinned Mathlib checkout, or use the project editor's workspace search. Look at declarations and call sites to find naming patterns, not just exact strings.
- With a local goal, try `exact?`, `apply?`, or `rw?` to find a fitting theorem or rewrite. Check candidates with `#check` and inspect the intended binder with `#check @name`. Use `#print` when the body or declaration form matters. Confirm the import and use in the target context.
- When an enabled type or natural-language search service helps, use permitted queries and treat results as leads. Availability and indexed versions can differ from the current checkout.
- Try searching for an equivalent goal after unfolding a reducible wrapper, changing the cast, or recognizing an existing abstraction. If the library lacks the result, prove it at the generality needed by its consumers.

## Translate and debug the proof

| Reasoning step | Lean starting point |
|---|---|
| Prove an intermediate claim | `have h : P := by ...` |
| Reduce to a sufficient condition | `suffices h : P by ...`, followed by the proof of `P` |
| Produce or unpack an existential witness | `refine ⟨w, ?_⟩` or `obtain ⟨w, hw⟩ := h` |
| Establish equality pointwise | Use the relevant extensionality lemma or `ext` |
| Chain equalities or inequalities | `calc` with typed intermediate expressions |
| Equality by definitional reduction | `rfl`, or `change` to expose the form you expect |
| Transport inequality through monotone operations | An explicit monotonicity lemma or `gcongr` |
| Check an unresolved instance | `#synth` at a fully specified type, then inspect implicit parameters |

Read the first substantive goal or error after a change. When a coercion, metavariable, or dependent argument is ambiguous, pin the type of a small subterm or use named arguments at the application. Isolate a failure in a focused local example.

Use `simp` for the local normal form and `simp?` to see what rewrites it used. Explicit rewrites help when order matters or the simplifier unfolds too much. For arithmetic, try `omega` for linear natural or integer goals, `ring` for polynomial identities, and `linarith` for linear inequalities of suitable ordered types. Supply domain and nonzero proofs when clearing denominators. For continuity, measurability, or differentiability of composed functions, check the available property tactics and expose the missing side conditions.

Use existing naming and formatting conventions. Mathlib commonly has lower snake case theorem names, PascalCase types/structures, and lower camel case data-level definitions. For ambiguous names, inspect adjacent declarations and match the operation and namespace. Check proposed simp lemmas for a clear direction toward a normal form and use the repository's linter for accepted style.
