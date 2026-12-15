---
name: lean-elaboration
description: Diagnose slow Lean 4 elaboration, tactics, and builds. Use for heartbeat timeouts, profiling a slow declaration or import, or benchmarking matched build targets before and after an optimization.
---

<!-- agent-workbench: managed portable-skill -->

# Lean performance

Use the `lean-elaboration` entry in the project guide's **Skill Model and Reasoning Routing** table and resolve its tier through the active platform binding.

1. Read the local policy, pinned toolchain, and build targets. Reproduce the symptom at the smallest relevant scope with dependencies already built where possible. For a requested repository benchmark, follow [Build measurement](references/measurement.md).
2. Identify the expensive phase. Distinguish import loading, statement elaboration, typeclass inference, tactic execution, and artifact output. Use scoped diagnostics available in the pinned toolchain, such as `set_option profiler true in` on a copied declaration or temporary local edit. See [Optimization techniques](references/optimization.md) for phase-specific experiments.
3. Compare one change at a time against the same target, toolchain, cache state, timing method, and concurrency. Repeat noisy runs. Preserve theorem meaning, dependency pins, and build caches. Treat heartbeat increases as budget changes and follow any project limits.
4. Validate downstream imports and uses before retaining a measured improvement. Report the exact commands, target, cache state, baseline, changed timings, variability, and checked consumers. For a measurement-only request, leave source fixes as findings. Indicate which measurements could not be taken if tooling is unavailable.

Adapted for agent-workbench. See [sources and changes](NOTICE.md).
