---
name: hops-query
description: Find graph classes and parameters in the Hierarchy of Parameterized Sets (HOPS) and inspect inclusions, bounds and their cited sources.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query HOPS

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/hops.py find width
python -X utf8 scripts/hops.py show treewidth
python -X utf8 scripts/hops.py relation treewidth clique-width
python -X utf8 scripts/hops.py bounds twin-width
```

- Resolve each set to its exact name or ID. Read both directions of a relation
  and distinguish a class inclusion from boundedness of a graph parameter.
  Separate directly cited results from chains and record the sources for each
  step. Missing results describe the HOPS snapshot.
- Give the HOPS links, data commit, date and original references. Attribute
  reused HOPS material and preserve the [MIT notice](LICENSES/HOPS-MIT.txt).
- Search runs locally after the content download from GitHub. Report the
  cached commit or failed refresh when relevant.

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/hops-query/525cc66004eba4f9b202f7ad6b3cdda6c62d27fde3d4cde1880648dfd6c56292/SKILL.md).
