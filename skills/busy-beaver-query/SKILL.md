---
name: busy-beaver-query
description: Look up Busy Beaver Challenge machine IDs, decider records, champions and holdouts, or simulate a Turing machine for a bounded number of steps.
---

<!-- agent-workbench: managed portable-skill -->
<!-- Modified for Agent Workbench: adapted the upstream entrypoint for portable installation. -->

# Query the Busy Beaver Challenge

Resolve the workload tier through the active platform binding. Run from this
skill's directory with Python 3.11 or newer and the standard library.

```sh
python -X utf8 scripts/bbchallenge.py machine 7410754
python -X utf8 scripts/bbchallenge.py search antihydra
python -X utf8 scripts/bbchallenge.py page "BB(6)"
python -X utf8 scripts/bbchallenge.py simulate 1RB1LB_1LA1RZ --steps 100
```

- Use `machine` for an ID or machine code. Report the ID, code, status and
  decider run with its date and link. A seed lookup can normalize state labels
  and mirror images. A miss is inconclusive.
- Use `page` for the cited wiki revision and follow its references when
  reporting proved bounds. A step-limited simulation reports what happened
  within that run. Interpret nonhalting against a separately proved bound.
- The simulation runs locally. Network lookups send codes or words to the
  challenge API or wiki and reuse fresh cached responses. Send only public or
  approved text. Credit the seed database and wiki contributors and retain
  the reported license, normally [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

[Upstream SAIR skill](https://skills.openmathmodel.org/_versions/busy-beaver-query/fb7eb8687fe24170e4f8974415defcbedfd5d2327ee00b80535dff709a1c79d7/SKILL.md).
