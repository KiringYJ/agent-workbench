---
name: lmfdb-query
description: Look up LMFDB records by label, compare modular forms, curves and L-functions, or compute reproducible counts and export data from the LMFDB mirror.
---

<!-- agent-workbench: managed portable-skill -->

# Query the LMFDB

Resolve the skill's tier through the active platform binding. Keep live connections with the parent. Route mathematical claims beyond the returned data by their proof requirements.

## Choose access

Use an available LMFDB connector. For a public record, the [LMFDB](https://www.lmfdb.org/) object page or [API](https://www.lmfdb.org/api/) can suffice. For SQL, the [read-only MCP server](https://github.com/AndrewVSutherland/lmfdb-mcp) uses Streamable HTTP at `https://mcp.lmfdb.org/mcp`. Use the host's supported connection method when authorized. Do not require global configuration, credentials or a local database. Never submit confidential inputs to a public service.

## Check the object before counting

1. Identify the object type, exact label and scope. Distinguish an individual elliptic curve from its isogeny class, and a newform orbit from a particular embedding. Preserve punctuation and compare the invariants on the object page.
2. With MCP, use `overview` and `list_tables`, then `describe_table` and `search_knowls` to confirm keys, definitions and normalizations. Inspect a few rows with `sample_rows` if needed.
3. For example, to count newform orbits of a given weight and level, check the unit of a row and character restrictions first. Compare a small filtered sample with the web search before running `count_rows` or a bounded aggregate via `run_sql`. Check join multiplicities against the original count before interpreting a distribution.
4. For a requested large result use `export_query` when available. Save only to an authorized destination and record the query, data date, format and row count. Keep temporary download links private.
5. Return the labels, object links, exact public filters or SQL, retrieval date, range, truncation and relevant conventions. Identify mirror lag, unavailable fields and failed queries. A finite sample or a missing record cannot settle a universal claim.

Adapted from the [Open Math Model skill](https://skills.openmathmodel.org/_versions/lmfdb-query/6e3920b801009386ffec833e5f6855f3f04184678623fe57ddbb692279c32124/SKILL.md) under [Apache-2.0](LICENSE). Workbench replaced session-specific setup with native access and added object and coverage checks.
