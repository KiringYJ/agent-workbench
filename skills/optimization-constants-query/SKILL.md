---
name: optimization-constants-query
description: Find definitions, bounds, references and proposed improvements in the Optimization Constants database and distinguish verified bounds from open claims.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query Optimization Constants

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/optconst.py search "cap set"
python -X utf8 scripts/optconst.py show 9a
python -X utf8 scripts/optconst.py cite 9a
python -X utf8 scripts/optconst.py propose 9a
```

- Check the exact definition and normalization with `show`. Give upper and
  lower bounds with their verification status, papers and the dataset
  revision. Report a gap or missing bound as a property of the snapshot.
- Use `propose` to read the upstream contribution rules for a potential
  improvement. Check its proof, novelty, hypotheses and normalization before
  preparing a public contribution.
- Search terms stay local. The helper fetches the public GitHub snapshot
  and can use a cached copy. Preserve the source and Apache-2.0 terms for
  reused upstream repository text.

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/optimization-constants-query/fe9642634b2305d0cee994e6e9ee636ee49ecb31228f930fafc7544786242188/SKILL.md).
