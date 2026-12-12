# Codex and General Agent Notes

Codex and many general agents read the project-owned `AGENTS.md` directly. Follow its instruction to open `AI_AGENT_GUIDE.md`.

Codex discovers project Agent Skills under `.agents/skills/`. Keep optional Codex skill metadata inside the canonical skill directory instead of creating a duplicate `.codex/skills/` tree.

Optional Codex configuration belongs in project-scoped `.codex/config.toml`. Do not depend on user-scope Codex configuration or machine-local paths.

The Codex routing binding is `.codex/agent-routing.md`. The shared guide tells Codex to read it before selecting a model or effort or dispatching a child, so it stays out of the context of other runtimes.
