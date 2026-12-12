# Antigravity Notes

[Antigravity](https://antigravity.google/docs/customization-discovery/) reads the shared `AGENTS.md` and discovers project skills under `.agents/skills/`. Follow the pointer to `AI_AGENT_GUIDE.md` directly. A plain `@filename` references a file in Antigravity without inlining its contents.

The [workspace rule](https://antigravity.google/docs/rules/) at `.agents/rules/antigravity-routing.md` uses `trigger: always_on`. Keep the YAML frontmatter first so Antigravity loads the rule. Keep model preferences in the binding and verify the effective settings when dispatching.
