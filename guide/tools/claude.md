# Claude Code Notes

[Claude Code v2.1.277 and later](https://code.claude.com/docs/en/memory#agentsmd) can read the shared `AGENTS.md` directly. By default, a project `CLAUDE.md`, `.claude/CLAUDE.md`, or `CLAUDE.local.md` in the working directory or an ancestor takes precedence. If you maintain a separate Claude entrypoint, include `@AGENTS.md` there to keep the shared instructions in effect.

Claude Code discovers project skills under `.claude/skills/` and does not load instructions or discover skills from `.agents/`. When the Claude target is enabled, mirror each registered canonical skill directory into `.claude/skills/` without changing its contents. Treat the mirror as generated output.

The Claude routing binding is `.claude/rules/agent-routing.md`, which Claude Code loads at session start. Each workload tier has a subagent in `.claude/agents/` with an exact model ID and default effort. The binding specifies when to override effort for an individual dispatch.

Do not require Claude Marketplace, Claude plugins, or user-scope Claude settings for a consumer project to receive the guide. Those mechanisms may exist as optional legacy tooling, but they are not the primary distribution path.
