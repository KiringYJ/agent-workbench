<!-- agent-workbench: managed platform-binding -->

# Codex Agent Routing

This binding resolves the workload tiers in `AI_AGENT_GUIDE.md` (**Skill Model
and Reasoning Routing**) to Codex models, reasoning effort, and dispatch
mechanics, and assigns tiers to Codex-environment skills. Codex reads it before
selecting a model or effort or dispatching a child; other runtimes ignore it.

## Tier binding

Optimize Codex allowance per successfully completed, verified unit of work.
The defaults below use the 2026-12-11 benchmark snapshot and workload-specific
quality requirements.

| Tier | Model | Effort |
| --- | --- | --- |
| `peripheral` | `gpt-6.1-terra` | `low` |
| `technical` | `gpt-6.2-sol` | `medium` |
| `mixed` | `gpt-6.2-sol` | `high` |
| `research-math` | `gpt-6.2-astra` | `medium` |
| `critical-proof` | `gpt-6.2-astra` | `xhigh` |

## Workload-specific model choices

Classify the stage first. The following choices apply within its tier.

| Tier | Model | Effort | When to use it |
| --- | --- | --- | --- |
| `peripheral` | `gpt-6-luna` | `low` | Bounded mechanical work with independently checkable output, such as file inventories, literal transcription, or running an established check. |
| `peripheral` | `gpt-6.1-terra` | `medium` | Visual review of PDFs, charts, screenshots, or layouts that requires interpretation, or synthesis from verified sources or an established argument. |
| `peripheral` | `gpt-6.2-sol` | `low` | Evidence-dense cross-file reading or extraction where omissions cause rework and the requested output stays within the peripheral tier. |
| `mixed` | `gpt-6.2-astra` | `high` | Start here when correctness depends on an invariant shared by multiple subsystems, such as keeping writes consistent across concurrent retries. |
| `critical-proof` | `gpt-6.2-astra` | `max` | Start here when deciding a main theorem's validity, investigating a potentially fatal gap, or assessing a proof obligation with comparably high failure cost. Use it also when a concrete proof obligation requires escalation after `xhigh`. |

Keep short lookups with the parent. When dispatching a peripheral batch, apply
the matching choice above and use the tier default for other peripheral work.
Ordinary cross-file engineering uses the technical or mixed default. Route
questions about whether a mathematical claim holds directly to `research-math`
or `critical-proof`.

Explicit user choices take precedence. Preserve the skill's instructions,
independent reviews, and parent-bound sessions and authority. The active parent
keeps its settings. If the runtime cannot honor a selection, report the recommended
and actual settings separately.

## Pareto evidence

Compare model and effort pairs available to the Codex runtime. A pair is
dominated on the measured axes if another scores at least as high, costs at
most as much per task, and takes at most as long, with a strict improvement on
at least one axis. Check the unrounded score for apparent ties. Select a point
that meets the stage's quality and verification requirements, then weigh cost,
time, and the cost of rework.

On 2026-12-11, Artificial Analysis Intelligence Index v5.0.2 had complete
measurements for 32 standard API pairs across eight Codex-selectable model
families. Of these, 15 are non-dominated on score and cost, and 17 when time is
included. Selected pairs are shown below. Times are benchmark estimates in minutes.

| Model | Effort | Index | USD per task | Minutes per task |
| --- | --- | ---: | ---: | ---: |
| GPT-6 Luna | low | 9.7 | 0.0051 | 0.5 |
| GPT-6.1 Terra | low | 29.4 | 0.0713 | 1.3 |
| GPT-6.1 Terra | medium | 38.1 | 0.17 | 3.0 |
| GPT-6.2 Sol | low | 40.6 | 0.18 | 1.8 |
| GPT-6.2 Sol | medium | 52.4 | 0.41 | 3.9 |
| GPT-6.2 Sol | high | 54.8 | 0.56 | 6.0 |
| GPT-6.2 Sol | max | 57.3 | 1.01 | 11.7 |
| GPT-6.2 Astra | medium | 57.0 | 1.62 | 5.8 |
| GPT-6.2 Astra | high | 60.3 | 2.07 | 8.0 |
| GPT-6.2 Astra | xhigh | 61.8 | 2.52 | 9.6 |
| GPT-6.2 Astra | max | 62.2 | 4.00 | 17.3 |

Terra low covers routine work at about 40% of Sol low's benchmark cost. Astra
medium earns its place on the three-axis frontier through time per task. Astra
max gains about 0.4 Index points over xhigh at about 59% more cost and 80% more
time. The composite measures knowledge work, coding, science, and general
capability. Use proof-specific evidence and verification for research-math
decisions, and visual task evidence for visual work. [Index methodology](https://artificialanalysis.ai/methodology/intelligence-benchmarking)
[OpenAI data](https://artificialanalysis.ai/providers/openai)
[Astra and Sol subscores](https://artificialanalysis.ai/models/comparisons/gpt-6-2-astra-vs-gpt-6-2-sol)

Use the benchmark's API cost and time as proxies for relative tradeoffs.
Evaluate actual allocations using verified outcomes, correction effort, elapsed
time, and attributable host-reported allowance. [OpenAI usage guidance](https://learn.chatgpt.com/docs/pricing)

## Dispatch

When the native generic child surface supports overrides, dispatch its explicit
`model` and `reasoning_effort` fields separately, with `fork_turns` set to
`none` or a bounded recent history as the task needs. Keep model and effort
independent. Do not create fixed-combination agents or an agent definition for
each pair.

## OMX workflow compatibility

Ordinary scoped work stays direct; durable multi-goal execution uses Ultragoal.
Team is optional coordinated parallel work, not an automatic extra stage.

Explicit Autopilot preserves `deep-interview -> ralplan -> ultragoal`, durable
planning artifacts, sequential Architect/Critic reviews, and the session-bound
execution handoff. Ordinary progression does not require a host-issued consensus
receipt. Conductor-specific caller/parent/target proof applies only to an actual
Conductor operation; it must not become a blanket Autopilot prerequisite.

For Ultragoal finalization, the cleaner and independent code-reviewer/architect
lanes remain mandatory. Run the cleaner on the changed files and inspect its
result and diff. Reuse an accepted successful verification only when it covers
the current goal and final behavior, and its relevant source, tests,
configuration, dependencies, execution environment, and evidence validity are
unchanged. A no-change cleaner result alone does not establish that coverage.
Rerun affected checks for changed, uncovered, uncertain or time-sensitive inputs.
Record the actual verification run and validity basis in the required quality
gate evidence; do not fabricate a newer run. Complete the independent final
reviews after cleanup, and repeat affected review if later edits invalidate a
verdict. Preserve fresh goal snapshots, checkpoint receipts and all final gates.
This reuse rule never substitutes for the journal pipeline's source-bound
whole-manuscript final reviews.

## Codex skill assignments

These rows cover Codex-environment skills. The portable workbench skills are
assigned in `AI_AGENT_GUIDE.md`.

| Exact skill or explicit alias group | Tier | Delivery | Stage or escalation |
| --- | --- | --- | --- |
| `imagegen` | `peripheral` | Parent-bound tool | Prompt/edit planning only; the image tool controls its model. Complex implementation: `technical`; mathematical validity in a diagram: `research-math`. |
| `openai-docs` | `peripheral` | Bounded child | Source lookup and extraction. Nontrivial API implementation: `technical`; difficult integration or compatibility analysis: `mixed`. |
| `plugin-creator` | `peripheral` | Bounded child | Routine scaffolding and manifest updates. Nontrivial implementation: `technical`; cross-runtime architecture: `mixed`. |
| `skill-creator`, `skill-creator:skill-creator` | `technical` | Bounded child | Routine wording/metadata edits: `peripheral`; workflow design: `technical`; conflicting policies or specialist boundaries: `mixed`. |
| `skill-installer`, `plugin-management:plugin-management` | `peripheral` | Parent-bound tool | Known-source installation and listing. Substantive failure diagnosis: `technical`; complex reconciliation: `mixed`. Preserve action authorization. |
| `ai-slop-cleaner`, `oh-my-codex:ai-slop-cleaner` | `peripheral` | Leader workflow | Behaviour-preserving cleanup with established tests: `peripheral`; nontrivial refactor: `technical`; contract/architecture decisions: `mixed`. Mathematical semantics use the workload override. |
| `analyze`, `oh-my-codex:analyze` | `technical` | Bounded child | Gather repository evidence with `peripheral`; complex causal analysis: `mixed`. Theorem validity or proof-gap analysis goes directly to `research-math`. |
| `autopilot`, `oh-my-codex:autopilot` | `technical` | Leader workflow | Parent coordinates. Peripheral work: `peripheral`; implementation: `technical`; difficult technical review: `mixed`. Classify each child stage; mathematical content uses `research-math` or `critical-proof` directly. |
| `claude-code-setup:claude-automation-recommender` | `technical` | Bounded child | Inventory: `peripheral`; capability recommendations: `technical`; cross-project architecture: `mixed`. |
| `claude-md-management:claude-md-improver`, `claude-md-management:source-command-revise-claude-md` | `peripheral` | Bounded child | Grounded documentation updates. Conflicting project policies: `technical`; complex authority or architectural decisions: `mixed`. |
| `code-review`, `oh-my-codex:code-review` | `mixed` | Leader workflow | Independent code/spec and architect lanes: `mixed`. Mathematical claims: `research-math`; main-theorem, formal-proof, or adversarial proof audit: `critical-proof`. Preserve both independent outputs and the unavailable-review gate. |
| `computer-use:computer-use` | `peripheral` | Parent-bound tool | Routine UI operations and extraction. Multi-system technical troubleshooting: `technical`. Preserve the active session; interpret mathematical content using the workload override. |
| `deep-interview`, `oh-my-codex:deep-interview` | `mixed` | Leader workflow | Parent owns questions and answers. Ordinary requirements use `mixed`; resolving mathematical hypotheses or problem formulation uses `research-math`, without a cheap-first requirement. |
| `deep-research-work:deep-research` | `mixed` | Bounded child | Literature retrieval/metadata: `peripheral`; non-mathematical synthesis: `mixed`; mathematical substance: `research-math`; main-theorem, proof search, or adversarial proof audit: `critical-proof`. |
| `doctor`, `oh-my-codex:doctor` | `technical` | Parent-bound tool | Routine inspection: `peripheral`; technical diagnosis: `technical`; complex runtime interactions: `mixed`. If a formalization failure may be mathematical, classify that question as `research-math`. |
| `documents:documents`, `pdf:pdf`, `presentations:Presentations`, `spreadsheets:Spreadsheets` | `peripheral` | Parent-bound tool | Formatting, extraction, and writing an already-established argument: `peripheral`; nontrivial artifact code: `technical`. Evaluating the mathematical argument itself uses `research-math` or `critical-proof`. Preserve visual QA. |
| `help`, `oh-my-codex:hud`, `oh-my-codex:cancel`, `ralph-loop:source-command-help`, `ralph-loop:source-command-cancel-ralph` | `peripheral` | Parent-bound tool | Status, help, and requested control operations. Substantive diagnosis follows its own skill row. |
| `hookify:source-command-configure`, `hookify:writing-hookify-rules` | `peripheral` | Parent-bound tool | Routine rule/configuration edits. Enforcement logic: `technical`; difficult trust-boundary interactions: `mixed`. |
| `hookify:source-command-list` | `peripheral` | Parent-bound tool | Read-only listing and concise explanation. |
| `oh-my-codex:ask` | `peripheral` | Parent-bound tool | Prepare the grounded advisor question; the external advisor has its own configuration. Evaluate technical claims with `mixed`, mathematical claims with `research-math`, and critical proofs with `critical-proof`. |
| `oh-my-codex:autoresearch` | `mixed` | Leader workflow | Parent owns evaluator gates. Routine experiments: `technical`; mathematical research: `research-math`; new formal proof search or high-failure-cost proof obligations: `critical-proof`. |
| `oh-my-codex:best-practice-research` | `peripheral` | Bounded child | Official-source retrieval and comparison. Implementation implications: `technical`; material technical tradeoffs: `mixed`; mathematical validity: `research-math`. |
| `oh-my-codex:configure-notifications` | `peripheral` | Parent-bound tool | Requested configuration/status. Nontrivial provider failures: `technical`. |
| `oh-my-codex:design` | `technical` | Leader workflow | Product/UI design: `technical`; complex engineering tradeoffs: `mixed`. Mathematical modeling decisions use `research-math`. |
| `oh-my-codex:omx-setup`, `omx-setup` | `peripheral` | Parent-bound tool | Routine setup and configuration inspection. Technical diagnosis: `technical`; difficult cross-runtime interactions: `mixed`. |
| `oh-my-codex:performance-goal` | `mixed` | Leader workflow | Parent owns measurements and evaluator gates. Bounded implementation: `technical`; difficult engineering: `mixed`; mathematical correctness of an algorithm/model: `research-math`. Preserve measured acceptance criteria. |
| `oh-my-codex:ultragoal`, `oh-my-codex:ultraqa`, `ultraqa` | `technical` | Leader workflow | Parent owns lifecycle state. Peripheral tasks: `peripheral`; nontrivial implementation: `technical`; difficult integration: `mixed`. Mathematical or critical-proof stages use `research-math` or `critical-proof` directly. |
| `oh-my-codex:plan`, `plan`, `oh-my-codex:ralplan`, `ralplan` | `technical` | Leader workflow | Technical planning: `technical`; difficult engineering criticism: `mixed`. Research-math planning: `research-math`; critical proof strategy or a long lemma chain: `critical-proof`. |
| `oh-my-codex:skill` | `peripheral` | Parent-bound tool | Inspect/manage skills; installation and authoring use their respective rows. |
| `oh-my-codex:team`, `team` | `technical` | Leader workflow | Parent coordinates; classify worker stages separately. Peripheral: `peripheral`; technical: `technical`; difficult integration: `mixed`; mathematics: `research-math`; critical proof: `critical-proof`. Host settings govern actual workers. |
| `oh-my-codex:visual-ralph` | `mixed` | Leader workflow | Visual iteration and nontrivial technical comparison: `mixed`; routine visual fixes: `peripheral`. Preserve evidence and state; mathematical semantics follow the workload override. |
| `oh-my-codex:wiki` | `peripheral` | Parent-bound tool | Grounded summaries and updates. Taxonomy design: `technical`; validation of new mathematical connections: `research-math`. |
| `oh-my-codex:worker` | `peripheral` | Bounded child | Peripheral worker default. Technical implementation: `technical`; difficult math/code integration using established results: `mixed`; mathematical substance: `research-math`; critical proof: `critical-proof`. The Team host assigns actual settings. |
| `security-review` | `mixed` | Bounded child | Independent technical security review: `mixed`. A critical adversarial audit with unusually high failure cost may start directly at `critical-proof`. |
| `sites:sites-building` | `technical` | Parent-bound tool | Routine scaffolding/content: `peripheral`; nontrivial site implementation: `technical`; complex architecture: `mixed`. Preserve the Sites session. |
| `sites:sites-hosting` | `peripheral` | Parent-bound tool | Routine authorized deployment/status. Technical failure diagnosis: `technical`; complex infrastructure interactions: `mixed`. |
| `spreadsheets:excel-live-control` | `peripheral` | Parent-bound tool | Routine edits and established formulas: `peripheral`; complex workbook code/integration: `technical`. Mathematical model validity: `research-math`. Preserve the live Excel session. |
| `template-creator:template-creator` | `peripheral` | Bounded child | Routine reusable artifact production and QA. Nontrivial generation logic: `technical`; difficult technical integration: `mixed`. |
| `visualize:visualize` | `peripheral` | Parent-bound tool | Explanatory visuals for established content: `peripheral`; simulation implementation: `technical`; validity of the mathematical model or argument: `research-math`. |
| `web-clone` | `technical` | Leader workflow | Parent owns browser evidence. Routine markup/styles: `peripheral`; nontrivial behaviour: `technical`; difficult cross-system debugging: `mixed`. |
