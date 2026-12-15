---
name: oeis-query
description: Identify candidate integer sequences by terms or keywords and inspect their A-numbers, offsets, formulas and b-file terms in the OEIS.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query the OEIS

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/oeis.py search 1,2,5,14,42,132,429
python -X utf8 scripts/oeis.py search "catalan triangulations"
python -X utf8 scripts/oeis.py show A000108
python -X utf8 scripts/oeis.py terms A000108 --count 20
```

- Supply several terms. Narrow broad queries with more terms or keywords.
  For each candidate, read the definition and offset. Compute extra terms
  independently and compare against the b-file.
- Report the A-number, link, offset and verified range of agreement.
  Distinguish proved formulas from conjectures and empirical matches. Credit
  the entry and retain its [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
  terms when reusing attributed text.
- Searches send terms to the public OEIS service. Send only public or
  approved terms. Make one request at a time and use the b-file for bulk terms.

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/oeis-query/d21bc3882d2c5eb9cf16fc99347d46e51e3041f3e9e2d1d02e2192aa89a757da/SKILL.md).
