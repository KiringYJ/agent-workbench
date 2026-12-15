---
name: csplib-query
description: Find CSPLib constraint programming benchmark problems by topic or language and inspect their specifications, models, reference data and citations.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query CSPLib

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/csplib.py search "social golfer"
python -X utf8 scripts/csplib.py list --category scheduling --language minizinc
python -X utf8 scripts/csplib.py show 6
python -X utf8 scripts/csplib.py files 6 models
python -X utf8 scripts/csplib.py get 6 models/golomb.mzn
```

- Use `show` for the problem specification and BibTeX. Check the model
  against that specification before interpreting any solver result. Use
  `get` to read a named file, or give it a new destination with `--out DIR`.
  Review models and dependencies before any local execution.
- Report the problem number, named contributors, CSPLib link and index commit.
  Report the pinned file link when using a model or dataset. CSPLib uses
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and contributed
  files can carry separate terms. Preserve their notices and credit changes.
- Search words stay in the local index. Index builds and uncached file lookups
  need GitHub access. Report the cached revision and any unavailable files.

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/csplib-query/95d654620ed193e71be3cdf7b8a9dab9d90494e078228bc18afc05465d2f9f98/SKILL.md).
