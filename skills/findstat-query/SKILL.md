---
name: findstat-query
description: Identify a candidate combinatorial statistic or map with FindStat using a collection, an entry ID, a name or sample object-value pairs.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query FindStat

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/findstat.py collections
python -X utf8 scripts/findstat.py names inversions
python -X utf8 scripts/findstat.py show St000018
python -X utf8 scripts/findstat.py show Mp00062
python -X utf8 scripts/findstat.py values St000105 --count 20
python -X utf8 scripts/findstat.py identify Permutations data.txt
```

- Confirm the collection and object serialization with `values`. For
  `identify`, replace `data.txt` with the path to a file containing one
  `object => integer` pair per line. Include
  every object of each chosen size if possible. Inspect any maps used to
  match and compare additional values independently. Agreement on the
  sample supports a conjecture.
- Report collection and entry IDs, links, definitions and any authors or
  sources given by FindStat. Preserve
  [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) terms when
  reusing attributed FindStat content. Inspect any displayed Sage code before
  using it.
- Identification sends the supplied objects and values to FindStat. Use only
  public or approved input. Report which requests failed if some data could
  not be retrieved.

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/findstat-query/8b3f7c3471a14b7473bd3686bc1bc5caae0d80948dc48e4bce99da80fdcd2a28/SKILL.md).
