---
name: polydb-query
description: List collections and find, count or inspect polytopes, matroids, triangulated manifolds and tropical objects in polyDB.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query polyDB

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/polydb.py collections matroid
python -X utf8 scripts/polydb.py info SmoothReflexive
python -X utf8 scripts/polydb.py fields SmoothReflexive
python -X utf8 scripts/polydb.py count SmoothReflexive DIM=4 "N_VERTICES>=10"
python -X utf8 scripts/polydb.py find SmoothReflexive DIM=4 --fields N_VERTICES,F_VECTOR --limit 20
```

- Read `info` for the collection's scope and coverage. Inspect sample field
  shapes with `fields`, narrow the query and verify individual records with
  `get`. In MongoDB, `!=` also matches missing fields. Use an explicit JSON
  query with `--query` when field presence matters.
- Report the collection and object IDs, filters, counts and collection references.
  Check collection-specific reuse terms before redistribution.
- The public REST API receives the filters. Send only public or approved
  queries. A cached collection catalog can remain available offline.

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/polydb-query/f859a39f8c18ffdff164e3b3f8119623c5ca38223d0a29987bb205602d380325/SKILL.md).
