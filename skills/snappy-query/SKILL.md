---
name: snappy-query
description: Identify hyperbolic 3-manifolds and knot or link complements, query SnapPy censuses, and compute invariants or Dehn fillings.
---

<!-- agent-workbench: managed portable-skill -->

# Query SnapPy

Use the skill's route in the Agent Guide and resolve it through the active platform binding.

Use an existing project Python with SnapPy or an existing SageMath environment that imports SnapPy when certification is needed. Check the SnapPy and census data versions where package metadata is available. Report missing packages or coverage before proposing project-local setup. Keep computations local. [SnapPy census documentation](https://snappy.computop.org/censuses.html)

```python
from importlib.metadata import version
import snappy

print(snappy.__version__, version("snappy_manifolds"))
manifold = snappy.Manifold("m004")
print(manifold.identify(), manifold.solution_type())
print(manifold.homology(), manifold.volume())

filled = manifold.copy()
filled.dehn_fill((5, 1), 0)
print(filled.solution_type(), filled.homology(), filled.volume())
```

- Resolve input to a documented census identifier or a validated DT code, braid or triangulation signature. Build a braid link with `snappy.Link(braid_closure=[1, -2, 1, -2]).exterior()` and record the convention. SnapPy also accepts filenames, so use a file only when the user intends to open it. Do not evaluate supplied expressions.
- Use `identify()` for candidates, `identify(extends_to_link=True)` when checking an isometry should carry the meridians to meridians, or `isometry_signature(verified=True)` in SageMath where supported. Treat a failed search as inconclusive. Use `snappy.OrientableCuspedCensus(cusps=1)` or the relevant installed census with documented filters and bounded slices. Report the census and filter scope.
- Compute requested topological invariants such as homology and a fundamental group presentation. For symmetries, use `symmetry_group()` when supported and report any verification. Label ordinary volume, cusp shapes and Chern–Simons output numerical. Check the solution type before interpreting volume. For certified hyperbolicity or volume in SageMath use `verify_hyperbolicity()` and `volume(verified=True)`, and report failures or unavailability.
- For Dehn filling, record each slope, cusp index and peripheral basis. Keep the unfilled manifold available by copying it. For short slopes use `short_slopes(length=6, verified=True)` in SageMath. A verified list may include slopes longer than six. Interpret it using the 6-Theorem only after confirming the hypotheses. [Manifold API](https://snappy.computop.org/manifold.html) [Verified computations](https://snappy.computop.org/verify.html)

Cite SnapPy and the relevant census authors. Give the input and matched identifiers, versions, numerical precision or verification status, and filling conventions.

Adapted from the [SAIR SnapPy skill](https://skills.openmathmodel.org/_versions/snappy-query/19bd40a03a8850afa885d1162013a89c30415bd10e82cafa623bdf712503f6ee/SKILL.md). This adaptation uses the native Python interface and omits the wrapper. [Apache-2.0 license](LICENSE)
