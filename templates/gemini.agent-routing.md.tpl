<!-- agent-workbench: managed platform-binding -->

# Gemini Agent Routing

`GEMINI.md` imports this binding for Gemini CLI. Classify each stage using
**Skill Model and Reasoning Routing** in `AI_AGENT_GUIDE.md`. Explicit user
choices take precedence.

## Tier binding

| Tier | Model | Thinking level |
| --- | --- | --- |
| `peripheral` | `gemini-4-hydrogen` | `low` |
| `technical` | `gemini-4-neon` | `low` |
| `mixed` | `gemini-4-neon` | `medium` |
| `research-math` | `gemini-4-neon` | `high` |
| `critical-proof` | `gemini-4-neon` | `xhigh` |

Use Neon xhigh directly for main-theorem decisions and potentially fatal
gaps. Preserve independent reviews and verify mathematical claims separately.

## Dispatch

Select an eligible child only when its effective model and thinking level
match the table. [Gemini CLI subagents](https://geminicli.com/docs/core/subagents/)
can specify a model in frontmatter. Check the host's model configuration
for the thinking level, including any overrides scoped to that subagent.
Importing this file alone does not set either parameter.

Keep the active parent and project settings unchanged. If a pair is unavailable
or cannot be verified, follow the shared guide's fallback and report the
requested and observed settings separately. Mark unknown settings explicitly.
A missing required independent reviewer still blocks completion.

## Pareto evidence

On 2026-12-12, eight of 17 distinct [Gemini configurations](https://artificialanalysis.ai/providers/google)
with complete Intelligence Index v5.0.2 data were non-dominated on higher
score, lower cost per task, and shorter time per task. For duplicate
endpoints, use AI Studio. Neon medium gains 3.92 points over Hydrogen high
for 1.7% more cost and 9% less time. Neon xhigh beats Carbon high on all
three measures. Check actual usage and verified outcomes separately.

See the model guides for [Hydrogen](https://aistudio.google.com/docs/models/gemini-4-hydrogen)
and [Neon](https://aistudio.google.com/docs/models/gemini-4-neon).
