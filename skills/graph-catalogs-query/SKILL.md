---
name: graph-catalogs-query
description: Find, decode, count and cite small graphs, trees and digraphs in McKay's combinatorial catalogs and the census of vertex-transitive graphs.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query graph catalogs

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/graphcat.py collections tournament
python -X utf8 scripts/graphcat.py files ramsey n=13
python -X utf8 scripts/graphcat.py graphs alltrans16_k=06 srg=16,6,2,2
python -X utf8 scripts/graphcat.py count graph8c "girth>=5"
python -X utf8 scripts/graphcat.py cite graph8c
```

- Choose a file using its order, record count and scope. Use `graphs` to
  inspect encodings and invariants and `count` for the exact number in that
  file. Use `lines` for other combinatorial objects in text files.
- Report the filename, record positions, filters and completeness claims from
  the source. A count applies to the selected file. Cite the author and version
  with `cite` and follow each file's terms. See [NOTICE](NOTICE.md) for the
  sources of the bundled metadata.
- Lookups of the bundled metadata are local. File names or byte ranges are
  sent to the source for uncached data, while filters stay local. The default
  download limit is 25 MB.

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/graph-catalogs-query/e108fd2ee941fbb034e60b1467a6682d0dfa5eb7b258eda83c5e552c01c000bf/SKILL.md).
