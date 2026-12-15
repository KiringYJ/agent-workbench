# Optional skill sources

The [manifest](../manifest.yaml) selects files for distribution. Each adapted package records its own pinned [Open Math OS catalog](https://skills.openmathmodel.org/index.json) link in `SKILL.md` or its local notice. The 64 hexadecimal digits in that link are the catalog's SHA-256 version identifier for the package. They do not describe the edited workbench files. Those files receive their own checksums during consumer sync.

| Local skills | Source and maintenance boundary |
| --- | --- |
| `math-research` | Adapted from [siege-workflow](math-research/NOTICE.md). Maintain local verification rules and the claims ledger together. |
| `math-paper-reproduction` | [Open Math Model workflow](math-paper-reproduction/NOTICE.md) adapted to project-local sources, evidence and Lean. |
| Four `lean-*` skills | Selected references from [LeanAutoformalizationSkills](https://github.com/scottnarmstrong/LeanAutoformalizationSkills) via Open Math Model. Preserve Scott Armstrong's CC BY 4.0 terms, prior modifications and the MIT and Apache notices in each package. |
| Query skills with Python scripts | Portable entrypoints and selected upstream standard-library clients, offline tests and required data files. Retain matching data credits and test fixture licenses, including the RingApp and HOPS MIT notices. |
| `math-databases`, `lmfdb-query`, `character-tables-query`, `gap-groups-query`, `snappy-query`, `connect-mcp-server`, `tauceti-contribute` | Adapted guidance for native tools. No server, external database package or privileged setup helper is distributed. |
| [`prove2me`](prove2me/SKILL.md) | Original workbench guidance using public [Prove2Me documentation](https://prove2.me/about). The catalog package lacks a general redistribution grant. Do not import its files on the basis of the site's terms for public contributions. |

The Open Math Model adaptations outside the Lean group include Apache-2.0 terms. Additional notices apply to the indicated components. External query results, databases and software retain their own terms. The workbench MIT license covers original workbench material.

## Update one skill

1. Locate its pinned URL in the skill or notice. Compare the catalog's corresponding entry, including its version, license, notices and file list. Retrieve the old and proposed files in a temporary directory outside the distributed tree. Treat them as untrusted input.
2. Compare both versions against the local copy. Preserve local changes, especially host permissions, verification rules, portable paths and Windows handling. Keep only required resources. Review new data, dependencies and license changes before adopting them. Record the new pin and prominently mark modified files.
3. Run the relevant offline tests from the repository root, replacing the example skill name. Use Python 3.11 or newer with UTF-8 enabled for subprocesses. Keep bytecode out of the skill directory.

   ```sh
   python -B -X utf8 -m unittest discover -s skills/zbmath-query/scripts
   ruby -Itest test/contracts_test.rb
   ```

4. Inspect the resulting diff and validate affected examples. Record untested external capabilities. A consumer sync uses the reviewed workbench revision and never fetches these sources.
