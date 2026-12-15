# Profile-guided optimization

Adapted for agent-workbench. See [sources and changes](../NOTICE.md).

| Expensive phase | First experiment |
|---|---|
| Import loading | Narrow consumer imports and validate instance, notation, and tactic availability. Split at a stable API boundary only if it changes loaded dependencies or creates useful parallelism. |
| Statement elaboration | Inspect dependent arguments, aliases, implicit types, casts, and repeated definitional equality. Give an ambiguous subterm its concrete type. |
| Typeclass inference | Check the carrier and metavariables in the search goal. For repeated closed searches, try a concretely typed local instance and measure reuse, scope, visibility, and downstream effects. |
| Arithmetic | Isolate the expensive algebra in a small lemma with a typed context. Compare explicit bounds or a targeted tactic when broad search dominates. |
| Simplification | Locate the expensive call. Use a targeted rewrite or compare the lemma set suggested by `simp?`. Leave ordinary `simp` alone when it works at acceptable cost. |
| Congruence search | When the function is known, compare `congrArg f` with broad `congr`. |
| Large contexts or proof terms | Compare a small helper lemma and check its use in downstream targets. |

Use the project's profiler and diagnostics to separate proof work from imports and statement elaboration. If local policy permits a proof-hole experiment, keep it in an isolated untracked copy and record its diagnostic limitations. Validate any actual change with the complete proof.

Check both end-to-end timing and the indicated hotspot. Profiler totals need not sum to wall time and can vary with contention. Prefer the original code when matched measurements fail to reproduce the improvement.
