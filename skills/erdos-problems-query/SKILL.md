---
name: erdos-problems-query
description: Look up numbered Erdős problems, filter them by status or tag, and find their statements, Lean links, OEIS links and references.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query Erdős Problems

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/erdos.py show 30
python -X utf8 scripts/erdos.py find tag:sidon status:open
python -X utf8 scripts/erdos.py oeis A003022
python -X utf8 scripts/erdos.py stats
```

- Start with the problem number or search filters. Use `show` to check the
  precise statement, variants and the site's recorded status. Follow problem
  page references before relying on a proof or recent status claim.
- Report the problem number, link, recorded status and data citation printed
  by the helper. Treat a Lean link as a lead until you have checked the
  exact formal statement and proof status.
- The helper fetches the catalog from GitHub, and `show` can also fetch the
  public problem page. Use a cached snapshot if available and report its
  provenance and any unavailable page details.

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/erdos-problems-query/96a7296c0248dad4d0a629a82aee090561247c818b8b64aed11cd90fb2d4d078/SKILL.md).
