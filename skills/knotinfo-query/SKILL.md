---
name: knotinfo-query
description: Look up knots and oriented links by name or search KnotInfo and LinkInfo by crossing number, signature, genus and other recorded invariants.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query KnotInfo and LinkInfo

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/knotinfo.py show 8_19 signature three_genus
python -X utf8 scripts/knotinfo.py show "L2a1{1}"
python -X utf8 scripts/knotinfo.py columns genus
python -X utf8 scripts/knotinfo.py find crossing_number=8 alternating=N --columns signature
python -X utf8 scripts/knotinfo.py version
```

- Check the column's definition and conventions for mirrors and orientations.
  Keep blank, unknown, bounded and exact invariant values distinct.
- Report names exactly as printed, the source links, filters, data release and
  original references. A count covers the selected table and filters. Check the
  data source's reuse terms before redistribution.
- The helper fetches and verifies the public database-knotinfo data wheel
  from PyPI and reads tables without installation. Search filters stay local.

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/knotinfo-query/9d806afac7e06ad08beb21f347bcde3ff12e5a0e46fd6312d2b87d94a9d9b34a/SKILL.md).
