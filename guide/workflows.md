# Portable Agent Workflows

Use project-local Agent Skills at `.agents/skills/<name>/SKILL.md` and their bundled resources. Prefer compatible native implementations and retain the portable fallback. Claude's `.claude/skills/` discovery copies must match registered files byte for byte. Keep canonical edits in the shared tree. Use vendor-specific files only for actual runtime requirements. Keep guardrails in `.agents/guardrails/`.

For installation, sync, audit, repair or migration, follow `.agents/prompts/sync-agent-workbench.md` or upstream `prompts/sync-agent-workbench.md` at the selected source. It owns mode, write and deletion limits, migrations and verification. Use `manifest.yaml` as the sole registry.

## Skill Model and Reasoning Routing

### Workload tiers

Classify each stage by substance, starting with the highest applicable tier. A skill default applies only to its first eligible stage. Respect explicit user settings.

| Tier | Selection rule |
| --- | --- |
| `peripheral` | Repository search, metadata, bulk reading, notation/LaTeX formatting, routine refactoring with established semantics, Lean boilerplate, and running existing proofs/tests. |
| `technical` | Nontrivial implementation, large-codebase understanding, technical debugging, and translating an established argument into code. |
| `mixed` | Difficult engineering or math/code integration that consumes established mathematical facts and does not decide a new mathematical claim. |
| `research-math` | Theorem truth, sufficient hypotheses, well-defined maps, generalizations, obstructions, proof gaps, counterexamples, and theorem-statement faithfulness. |
| `critical-proof` | Important main theorems, fatal gaps, long cross-lemma arguments, new formal proof search, adversarial proof audits, or unusually high failure-cost obligations. |

Go directly to mathematical or critical work when warranted. Escalate a genuine mathematical impasse after adequate research to `critical-proof`. A repository, extension or task label alone never sets the tier. Separate mechanical Lean or environment failures from questions of mathematical truth. Preserve distinctions between proofs, heuristics and open obligations.

### Platform bindings

Load only the executing runtime's binding. It defines dispatch mechanics and environment-specific skill assignments. It may use runtime and role defaults, specify settings or supply fallbacks for missing values. Record project deviations in `AGENTS.md`.

| Runtime | Binding | Loading |
| --- | --- | --- |
| Claude Code | `.claude/rules/agent-routing.md`, with tier subagents in `.claude/agents/` | Loaded automatically at session start. |
| Codex | `.codex/agent-routing.md` | Read it before choosing a role or dispatching a child. |
| Antigravity | `.agents/rules/antigravity-routing.md` | Loaded as an always-on workspace rule. |

### Dispatch rules

- Look up exact skill names then explicit aliases here and in the active binding. Use the enabled catalog for availability. Classify and report unmapped skills. Read the original `SKILL.md` and required references before relevant work. Follow its escalation, evidence and ordering rules.
- Keep the parent's settings. Leader workflows retain orchestration and decisions there. Parent-bound tools retain live sessions and authority there. A bounded child may take an independent, reviewable slice. Never launch a CLI workflow or create a task merely to route a skill.
- When a binding requires specific settings that a fixed role cannot express, use an eligible generic child with the original specialist instructions if the host permits it. A binding may supply one child per tier when needed. Avoid per-skill agents. If dispatch is unavailable, report the capability gap and retain eligible work with the parent. Distinguish requested settings from verified settings. Tools select their own image models.
- Preserve required independent reviews. Missing reviewers or a missing required runtime block the affected stage. Do not substitute self-review, an obsolete alias or another execution engine. Continue independent authorized work.

### Skill assignments

Apply these defaults only to installed skills. A routing entry does not enable a pack. Escalate database interpretation, new proofs and verification according to the actual task.

| Skill | Tier | Delivery |
| --- | --- | --- |
| `commit-workflow` | `peripheral` | Parent-bound tool |
| `guardrail-authoring` | `mixed` | Leader workflow |
| `knowledge-audit` | `mixed` | Leader workflow |
| `codebase-gardening` | `mixed` | Leader workflow |
| `linus-review` | `mixed` | Bounded child |
| `loop-until-done` | `technical` | Leader workflow |
| `integrate-chatgpt-conversation` | `mixed` | Parent-bound tool |
| `math-pdf-reader` | `research-math` | Bounded child |
| `openai-api-credits` | `technical` | Parent-bound tool |
| `skill-authoring` | `technical` | Bounded child |
| `sync-agent-workbench` | `peripheral` | Leader workflow |
| `math-research`, `math-paper-reproduction` | `research-math` | Leader workflow |
| `lean-workflow` | `technical` | Bounded child |
| `lean-statement-audit` | `research-math` | Bounded child |
| `lean-project-architecture`, `lean-elaboration` | `technical` | Bounded child |
| `math-databases` | `technical` | Leader workflow |
| `lmfdb-query`, `connect-mcp-server`, `prove2me`, `tauceti-contribute` | `technical` | Parent-bound tool |
| `zbmath-query`, `oeis-query` | `peripheral` | Bounded child |
| `erdos-problems-query`, `findstat-query`, `graph-catalogs-query`, `hops-query`, `ljcr-query`, `optimization-constants-query` | `peripheral` | Bounded child |
| `character-tables-query`, `dart-query`, `gap-groups-query` | `peripheral` | Bounded child |
| `knotinfo-query`, `pi-base-query`, `polydb-query`, `snappy-query` | `peripheral` | Bounded child |
| `busy-beaver-query`, `csplib-query`, `eczoo-query`, `tptp-query` | `peripheral` | Bounded child |
