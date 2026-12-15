---
name: eczoo-query
description: Find classical and quantum error-correcting codes in the Error Correction Zoo, inspect their parameters and original references, or trace code families.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query the Error Correction Zoo

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/eczoo.py search ldpc --kingdom qudit
python -X utf8 scripts/eczoo.py show surface parents decoding
python -X utf8 scripts/eczoo.py ancestors toric
python -X utf8 scripts/eczoo.py descendants qldpc --depth 1
```

- Search by name or text, then use the entry ID with `show`. Read the relevant
  sections, relationships and citations. The primary hierarchy follows first
  parents, while `ancestors` follows every parent link.
- Include the entry link, export date and references. The Zoo is a curated
  encyclopedia, so check the underlying paper for a specific threshold,
  parameter or decoder claim. A missing relationship only describes the export.
- Queries run locally against the cached official JSON export. Credit the
  Zoo's editors and contributors when reusing text, link
  [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) and label
  adaptations.

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/eczoo-query/f077251693c8fde8dd4aa6778b130f69c09b8e1d2b381c6e9be71595a0bdbfc3/SKILL.md).
