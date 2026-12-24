# agent-workbench

`agent-workbench` reproducibly assembles AI coding-agent policy for different kinds of projects from reusable modules and composable profiles.

It publishes one shared guide and standard Agent Skills for Claude Code, Codex, Antigravity, OpenCode, and other agents, with only the small loader or discovery shims each runtime actually needs.

> Historical note: this repository may still appear as `claude-workbench` in some checkouts, but the project is now vendor-neutral.

## What it gives your project

A sync creates a small set of agent instruction files in your project:

- `AI_AGENT_GUIDE.md` — shared generated guidance for agents.
- `AGENTS.md` — your project instructions and the shared entrypoint for Codex, Claude Code, [Antigravity](https://antigravity.google/docs/customization-discovery/), OpenCode, and other compatible agents.
- Three management prompts for sync, audit and repair under `.agents/prompts/` and canonical Agent Skills under `.agents/skills/`.
- Generated `.claude/skills/` discovery mirrors when the Claude target is enabled; Codex, Antigravity, and OpenCode use `.agents/skills/` directly.
- Platform bindings for the five workload tiers. Codex uses `.codex/agent-routing.md`. Claude Code uses `.claude/rules/agent-routing.md` with tier subagents in `.claude/agents/`. Antigravity uses `.agents/rules/antigravity-routing.md`.
- `.agent-workbench.lock.json` — an agent-owned provenance ledger that records the last successful sync baseline.

By default, those files are repository-tracked project configuration. Keep them in normal branch history so a clone receives the complete workspace and `main` remains the single source of truth for both product code and shared agent/editor setup.

It does **not** require marketplace installs, global configuration, git submodules, plugins, or machine-local paths.

The base profile draws on OpenAI's [GPT-6.3 Astra prompting guidance](https://developers.openai.com/api/docs/guides/latest-model/gpt-6.3-astra.md#prompting-best-practices), reviewed on 2026-12-15. It covers independent judgment, task completion, progress updates and writing for the intended audience. The frontend profile adds motion checks for animation work.

Codex chooses roles by capability and keeps the parent's settings. It preserves each child setting supplied by OMX, the role or the runtime's child configuration. Where the host permits, the Pareto fallback supplies only the missing model or reasoning effort. For example, a role that specifies only a model keeps that model and can receive a compatible effort for the task. Mathematical reasoning and independent review requirements still apply.

## Quick start

Open your target project in an AI coding agent, then ask it to run the sync prompt:

```text
Follow the agent-workbench sync prompt at:
https://raw.githubusercontent.com/KiringYJ/agent-workbench/main/prompts/sync-agent-workbench.md

Run a full sync. Inspect the project and choose the most appropriate available profile.
If .agent-workbench.yaml already specifies a profile, keep using it.
Track agent/editor workspace files in normal branch history so they are included on `main`.
Do not modify application source code.
Do not install dependencies, plugins, marketplaces, global config, or submodules.
```

The example delegates profile selection to the agent when the project has no saved profile. Without a selection or delegation, a new project defaults to `base`.

| Profile | Use when |
| --- | --- |
| `base` | You want general agent guidance without language-specific rules. |
| `research` | You need rigorous, source-backed research with explicit evidence, citation, uncertainty, and reproducibility standards. |
| `tex` | You work on TeX/LaTeX manuscripts and want the `research` profile plus source, bibliography, compile, log, and render checks. |
| `rust` | The project is primarily Rust. |
| `python` | The project is primarily Python. |
| `typescript` | The project is primarily TypeScript or JavaScript. |
| `frontend` | The project is a TypeScript/JavaScript browser UI and needs component, accessibility, responsive-input, service, and visual-verification guidance. |
| `vue` | The frontend uses Vue 3 and needs Vue-specific component, reactivity, lifecycle, and verification guidance without assuming a UI library. |
| `vue-vuetify` | The project uses Vue 3 and Vuetify and needs Vuetify-first, theme-aware, exact-version component guidance, including active use of `vuetify-mcp` when available. |

`research` extends `base`, and `tex` extends `research`. The language profiles extend `base`; `frontend` extends `typescript`, `vue` extends `frontend`, and `vue-vuetify` extends `vue`.

Profiles are convenience compositions of independently registered modules. A non-Vue browser UI can select `frontend`, a Vue project without Vuetify can select `vue`, and only a project that actually uses Vuetify should select `vue-vuetify` or explicitly add the `frameworks/vuetify` module in `.agent-workbench.yaml`.

### Customize a profile

The selected profile supplies the defaults. In `.agent-workbench.yaml`, list extra modules, optional skill packs and target overrides. For example, this project includes Playwright MCP setup guidance and disables Claude outputs.

```yaml
source:
  repo: KiringYJ/agent-workbench
  branch: main
profile: frontend
modules:
  - tools/playwright
targets:
  claude: false
```

Sync preserves module order from parent to child to project, keeping the first occurrence. Target overrides apply by key, including explicit `false` values. The starter uses `modules: []` and `targets: {}` to inherit everything. Existing expanded configurations remain valid and keep their explicit choices.

Install is the first sync: the same workflow creates missing files, writes `.agent-workbench.yaml` as human-owned desired configuration, and writes `.agent-workbench.lock.json` as the agent-owned sync baseline. After the first sync, fill in `AGENTS.md` with your project's architecture, build commands, test commands, important files, domain terms, and project-specific constraints.

### Choose optional skill packs

Projects with portable skills enabled receive the [core skills](manifest.yaml). An omitted or empty `skill_packs` list adds nothing. Projects that previously received `math-pdf-reader` through `core` should select `math-research` to keep receiving updates. To reproduce papers and check formalizations, add this top-level setting to `.agent-workbench.yaml` and request a full sync from the matching workbench revision.

```yaml
skill_packs: [math-research, lean, math-databases, number-theory]
```

| Pack | Adds |
| --- | --- |
| `review` | `linus-review` for a strict maintainer review |
| `math-research` | Mathematical PDF reading, proof search and review with a claims ledger, paper reproduction |
| `lean` | Lean proof development, statement audits, project architecture and profiling |
| `math-databases` | Database selection and cross-references, zbMATH Open and OEIS |
| `number-theory` | LMFDB lookups and read-only queries |
| `combinatorics` | Erdős problems, FindStat, graph catalogs, HOPS, La Jolla designs and optimization constants |
| `algebra` | GAP group libraries, character tables and DaRT |
| `geometry-topology` | KnotInfo, π-Base, polyDB and SnapPy |
| `computation` | Busy Beaver, CSPLib, Error Correction Zoo and TPTP |
| `collaboration` | Prove2Me and Tau Ceti contribution workflows |
| `mcp` | Project-scoped MCP connections and diagnostics |

When upgrading from a pre-pack installation, include `review` to keep receiving updates to `linus-review`. The shared guide retains its general code review checklist for all profiles.

Packs combine in [manifest](manifest.yaml) order. Each works independently. Removing a pack stops future syncs for its exclusive skills. Existing files remain discoverable until you approve removal. Setting `targets.portable_skills: false` disables skill sync entirely. Use the current sync prompt and helpers together, since older tools can interpret every registered skill as enabled.

Sync copies reviewed local files. It does not contact the Open Math OS catalog, install software, connect services or publish contributions. Query scripts use Python's standard library. Specialized workflows may need an existing Lean toolchain, GAP, SnapPy or MCP support. Check each skill's data terms before sharing results.

## Common tasks

### Run a portable workflow

Ask for `commit-workflow`, `loop-until-done`, `guardrail-authoring` or `skill-authoring`, or open `.agents/skills/<name>/SKILL.md` directly. Follow the entrypoint's links when a stage requires additional evidence or instructions.

### Audit repository knowledge and code

Both core workflows default to a read-only report. In a source checkout, open the linked skill directly. In a synced project, ask the agent by name.

- [knowledge-audit](skills/knowledge-audit/SKILL.md) — “Check our runbooks, comments and configuration for conflicting requirements and missing rationale.” Use `--scope instructions` to focus on agent guidance.
- [codebase-gardening](skills/codebase-gardening/SKILL.md) — “Trace apparently unused helpers and identify past bugs that lack regression tests.”

Request `evaluate`, `enforce`, `prune` or `full` explicitly for work beyond inspection. These are agent instructions, not shell commands. For managed file drift use the workbench sync audit.

### Integrate a linked ChatGPT conversation

After sync, ask the agent to use `integrate-chatgpt-conversation` with your conversation mention or exact ChatGPT URL and the result you want. The skill retrieves the current accessible conversation, checks pagination and truncation, reconciles it with the live project, and completes authorized downstream synthesis, review, file updates, and validation. Retrieval needs a compatible native conversation reader or an authenticated browser available in the active environment; downstream stages are routed by their actual substance.

### Use OpenAI API credits

After syncing portable skills, use [openai-api-credits](skills/openai-api-credits/SKILL.md)
for bounded work through the Responses API. Configure `CODEX_API_KEY` in the
project's locally Git-ignored `.env`. To use the runner by default for eligible
tasks, opt in from `AGENTS.md`. The runner takes an explicit API model and
an optional reasoning effort. Its CLI fallback reuses those selections.

### Update an already-synced project

Use the current upstream sync prompt for the first upgrade. It reads both compact and older manifests. Old copies of the five workflow prompts may appear as removal candidates. Sync preserves them until you confirm deletion. The original upstream URLs point to the skills. If `portable_skills` is disabled, confirm you have a replacement before retiring local prompts.

A full sync also migrates `AI_AGENT_PROJECT.md` into `AGENTS.md`. Sync preserves the original file until you approve its removal. If both files contain custom instructions, sync reports the overlap for review. Future syncs leave your `AGENTS.md` intact.

Google support now targets Antigravity. Full sync renames `targets.gemini` to `targets.antigravity`, preserving an explicit opt-out. Review any old `GEMINI.md` and `.gemini/agent-routing.md` before approving removal. Antigravity can still read an existing `GEMINI.md` alongside `AGENTS.md`.

[Claude Code v2.1.277 and later](https://code.claude.com/docs/en/memory#agentsmd) can load `AGENTS.md` directly. Sync no longer creates `CLAUDE.md`. If sync identifies an old generated copy, review it before approving removal. A project `CLAUDE.md`, `.claude/CLAUDE.md`, or `CLAUDE.local.md` in the working directory or an ancestor takes precedence by default. Keep custom instructions and import `@AGENTS.md` there if needed.

```text
Follow the agent-workbench sync prompt at:
https://raw.githubusercontent.com/KiringYJ/agent-workbench/main/prompts/sync-agent-workbench.md

Run a full sync using the existing .agent-workbench.yaml profile.
Preserve project instructions and marked manual blocks.
Use .agent-workbench.lock.json to detect upstream-removed managed artifacts and ask before deleting anything.
Do not modify application source code.
```

### Audit without changing files

```text
Follow the agent-workbench audit prompt at:
https://raw.githubusercontent.com/KiringYJ/agent-workbench/main/prompts/audit-agent-workbench.md

Audit this repository for agent-workbench compliance.
Do not modify files.
```

### Repair missing or malformed instruction files

```text
Follow the agent-workbench repair prompt at:
https://raw.githubusercontent.com/KiringYJ/agent-workbench/main/prompts/repair-agent-workbench.md

Repair missing or malformed agent instruction files.
Preserve project-specific content.
Do not modify application source code.
```

## What sync is allowed to change

Sync is intentionally narrow. It may update agent instruction files, project-scoped agent configuration, `.agent-workbench.lock.json`, and registered portable workflows. It must not change application source code, dependencies, global/user configuration, marketplace/plugin installation state, or git submodules.

In Git repositories, sync should keep managed workspace paths visible to normal Git status and version them, including `.agent-workbench.lock.json`, in the repository's ordinary branch history. It should remove exact stale ignore entries left by the retired orphan-branch workflow, especially entries in `.git/info/exclude`, but it must not stage, commit, or push unless the user requested that Git action.

Edit `AGENTS.md` by hand. Sync regenerates `AI_AGENT_GUIDE.md` from the selected modules and preserved manual blocks. Sync may report **confirmed upstream removal**, **confirmed removal with local edits**, **suspected legacy removal**, **deselected by local config**, **source changed / migration required**, or **local unmanaged** findings. It must ask before deleting downstream artifacts and should record kept obsolete artifacts in `retainedRemovals`.

## For maintainers of this repository

Most users do not need the repository internals. If you are changing the workbench itself, start with:

- `AGENTS.md` for project architecture and verification expectations.
- `manifest.yaml` for registered modules, profiles, templates, prompts, and skills.
- `guide/`, `profiles/`, `templates/`, `prompts/`, and `skills/` for the source content used by sync.

The [sync prompt](prompts/sync-agent-workbench.md#manifest-resolution) defines how registered names resolve to files. Keep explicit paths for templates. The Ruby helpers share `managed_paths.rb` and must travel together. `legacy_prompts` is migration metadata, excluded from new installs.

Preview a project's selection without writing files with `ruby skills/sync-agent-workbench/scripts/verify_skill_mirror.rb . <consumer-root> --list`. Omit `--list` to verify an installed selection, or use `--claude` to check both copies. See [upstream sources and maintenance](skills/SOURCES.md) before updating an imported skill.

Verify changes with Ruby and Python 3.11 or newer; no third-party packages are required. The contract suite includes fixture-driven v1 ledger migration and managed-skill mirror checks:

```bash
ruby -Itest test/contracts_test.rb
git diff --check
git status --short
git diff --stat
```

When changing the OpenAI credit runner, run its offline regression checks with
`pwsh -NoProfile -File test/openai_api_credits_test.ps1`.

For prompt changes, use the [behavior comparison cases](test/prompt-evaluation.md) to evaluate responses separately from the structural contract suite.

## License

The workbench's original material uses the [MIT license](LICENSE). Imported skills and fixtures retain their individual [licenses and notices](skills/SOURCES.md).
