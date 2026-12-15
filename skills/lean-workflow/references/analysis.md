# Analysis proof patterns

Adapted for agent-workbench. See [sources and changes](../NOTICE.md).

Use local Mathlib signatures to check tactic, lemma, and instance availability.

- **Uniform estimates.** Place `∃ C` before every parameter on which the source says the constant is independent. Inspect implicit parameters and indices of bundled data too. To combine local estimates, show each local constant is bounded by a permitted common witness, then apply the monotone bound.
- **Structured carriers.** Preserve the intended norm and topology in finite dimensions. Separate coordinate or basis changes from inequalities. Factor repeated conversions into small typed lemmas and use the API that matches the object already in the goal. For example, check the norm and product topology before replacing a Euclidean carrier with a plain function space.
- **Normalization.** Isolate finite-sum reassociation, cast normalization, denominator cancellation under nonzero hypotheses, and polynomial arithmetic from the analytic argument. Give `Finset.sup'` its nonempty witness explicitly when inference stalls. Use named real variables for `log`, `exp` and `rpow` terms when proving a separate algebraic identity.
- **Variational problems.** State the weak formulation, then prove gauge invariance where applicable, energy and coercivity estimates, and uniqueness at the relevant level. For a closed constraint, try an existing closed submodule of a Hilbert space. To show a generated space satisfies a linear constraint, place its generators in the closed kernel and pass to the closure.
- **Integrability.** For a coefficient acting on a gradient, consider an `L²` bound on the resulting vector field, followed by an inner-product integrability result for the two `L²` fields. For matrix-valued maps, factor proofs through coordinates or continuous operators and check the almost-everywhere hypotheses before invoking the integration API.
