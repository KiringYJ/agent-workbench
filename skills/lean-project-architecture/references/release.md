# Release preparation

Adapted for agent-workbench. See [sources and changes](../NOTICE.md).

1. Confirm the destination and authorized scope. List the source revision, included modules, verification scripts, pinned dependencies, licenses and attribution, unfinished results, and documentation. For selective public exports, inspect a trial tree assembled from an allowlist and exclude private paths, credentials, and files outside the release scope.
2. Check statements and definitions across renames. Compile and inspect the axioms of advertised exports, disclosing any accepted trust assumptions or gaps. Verify the exact release tree in a fresh checkout using its documented build and check commands.
3. For a registry or comparator challenge, read the destination's current requirements for module coverage, size, metadata, dependencies, and allowed axioms. Distinguish a deliberate proof hole in a challenge from the delivered solution. Use the destination's supported runner and sandbox guidance when relevant.
4. For source-based work, give readers exact source revisions and locations, the formal declaration names, and evidence for any claimed source defect. Distinguish a source erratum from a deliberate convention, specialization, or formalization choice. Link verified declarations and proof gaps from the reader-facing documentation.
5. Check that README excerpts match the final declarations. Locate the actual proof boundary when a header contains a local `:=` of its own. Preview the math and links on the release surface. Report the checks and any remaining limitations, then publish within the authorized scope if publication was requested.
