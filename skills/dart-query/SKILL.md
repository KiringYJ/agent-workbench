---
name: dart-query
description: Find examples and counterexamples in the Database of Ring Theory (DaRT), including sided ring properties, their reasons and references.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query DaRT

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/dart.py properties Noetherian
python -X utf8 scripts/dart.py find "right Noetherian" "not left Noetherian"
python -X utf8 scripts/dart.py ring RING_000019
python -X utf8 scripts/dart.py why RING_000019 Noetherian
python -X utf8 scripts/dart.py logic Noetherian
```

- Resolve name ambiguities by ID. Specify left or right for sided properties.
  Name the opposite ring explicitly when using a mirror result. Treat
  unrecorded properties as unknown and name any restriction to commutative rings.
- Cite each ring and property by name, ID and link. Include the recorded reason,
  references and dataset commit. Attribute DaRT text to the Database of Ring
  Theory Community and indicate changes under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- Queries stay local. The helper fetches the dataset from GitHub and reports the
  usable revision. Use `--data DIR` for a local `dart_data` checkout.

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/dart-query/d98b3960fa91882fda565137668c700081e189f85b41721e4cd23077bddb3a83/SKILL.md).
