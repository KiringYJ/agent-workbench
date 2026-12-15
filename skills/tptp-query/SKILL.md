---
name: tptp-query
description: Find automated theorem proving benchmark problems and axiom files in TPTP and inspect release-specific status, ratings and TSTP solution records.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query TPTP

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/tptp.py search pelletier 55
python -X utf8 scripts/tptp.py search --domain PUZ --form FOF --status Theorem
python -X utf8 scripts/tptp.py show PUZ001+1 --header
python -X utf8 scripts/tptp.py solutions PUZ001+1
```

- Read the header for status and rating history. Use `get NAME --dir DIR`
  to save a problem and its axioms verbatim. For a blind attempt, read the
  formulae and included axioms only, and disclose any extra clues.
- Cite the TPTP release, problem link, status and rating. A rating measures
  ATP performance for a release. Give the solution filename and system for
  a TSTP result, and validate its proof or model before relying on it.
- Cached search filters stay local, while fetching a problem sends its name
  or path. Redistribute TPTP files verbatim with attribution and obtain
  permission for redistribution of modified material.

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/tptp-query/04bac7569d190bc8ada4cae4b645746ccff77c8ac7b9680862fc1fc5d16e0184/SKILL.md).
