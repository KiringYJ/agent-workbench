---
name: zbmath-query
description: Search zbMATH Open for mathematical papers, reviews, authors and MSC 2020 codes, and retrieve record identifiers, venues, DOIs and classifications.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query zbMATH Open

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/zbmath.py search 'au:Wiles ti:Fermat'
python -X utf8 scripts/zbmath.py authors 'ln:Wiles fn:Andrew'
python -X utf8 scripts/zbmath.py show 0823.11029
python -X utf8 scripts/zbmath.py msc 11G05
```

- Use `authors` to resolve namesakes, then search by exact author code with
  `ai:`. Read each cited record with `show`. Check title, authors and venue
  when a DOI or arXiv ID yields multiple matches.
- Report the reference, record link, DOI, and query date for counts. Distinguish
  signed reviews from summaries and respect reviews withheld by the API.
  Attribute reused reviews to the reviewer and zbMATH Open and retain
  [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) or the
  specific terms printed in the record.
- The public API receives query strings. Send only public or approved text.
  Make requests sequentially and observe the
  [API terms](https://api.zbmath.org/static/terms-and-conditions.html).

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/zbmath-query/a8b126522690a42696f5126ddf842eed2a707a1f862dff45ce00fb08cc64dff4/SKILL.md).
