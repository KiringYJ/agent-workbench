---
name: ljcr-query
description: Look up covering design bounds, difference sets, signed or relative difference sets, and circulant weighing matrices in the La Jolla Combinatorics Repository.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query the La Jolla Combinatorics Repository

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/ljcr.py cover 49 6 3
python -X utf8 scripts/ljcr.py ds 16 6 2 --sets
python -X utf8 scripts/ljcr.py rds 7 2 4 1 --sets
python -X utf8 scripts/ljcr.py find covers k=6 t=3 "v<=30"
python -X utf8 scripts/ljcr.py source
```

- Use `cover` for lower and upper bounds and their history. Equal bounds give
  an exact value. Use `blocks` to locate the separately archived covering
  blocks. Use `ds`, `rds`, `sds` or `cwm` for the other object types.
- Report parameters and any group representation, recorded status, credited
  construction and dataset version or DOI from `source`. Check an example's
  scope before claiming a classification. An absent record only describes the
  pinned data. Attribute reused data under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- The helper verifies pinned files from Zenodo or GitHub on first use.
  Queries run locally against the dataset cache in SQLite.

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/ljcr-query/5f57166d9999119ea9e8ba7415b4534a9ceb4ab7159d31e518c058b900ad9414/SKILL.md).
