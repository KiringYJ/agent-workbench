---
name: pi-base-query
description: Check implications between topological properties, find examples and counterexamples, and trace proofs or deductions in π-Base.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query π-Base

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/pibase.py property hausdorff
python -X utf8 scripts/pibase.py implies compact hausdorff then "sequentially compact"
python -X utf8 scripts/pibase.py find compact hausdorff "not sequentially compact"
python -X utf8 scripts/pibase.py why S000108 "sequentially compact"
```

- Resolve ambiguous properties by ID and use `then` as the separator for
  implications. Check the exact definitions, including any separation axioms.
  Read the cited space's description or the complete deduction before using it.
- Distinguish proved and refuted implications, listed counterexamples,
  inconsistent premises and implications unresolved within the bundle.
  Include the bundle revision, space and property links, and theorem IDs.
- The helper searches the cached bundle locally. Credit π-Base contributors
  and preserve [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
  terms when reusing descriptions.

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/pi-base-query/d1132f12c1af805e8d915bfb5f770b1ebc3d446aaf5b26bbc04e6a178ffa8771/SKILL.md).
