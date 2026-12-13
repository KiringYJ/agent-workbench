# Repository-Tracked Workspace Configuration

Track shared instructions, editor settings, prompts and automation on normal development branches. Keep `main` authoritative so a clone includes the shared workspace. Never hide shared paths in `.git/info/exclude` or broad `.gitignore` rules.

Track `AGENTS.md`, `AI_AGENT_GUIDE.md`, `.agent-workbench.yaml`, `.agent-workbench.lock.json` and shared files in `.agents/`, `.codex/`, `.claude/` and `opencode.json` when present. Review optional paths individually. Exclude personal settings, caches, secrets, absolute machine paths and runtime state such as `CLAUDE.local.md`, `.claude/settings.local.json` and `.claude/worktrees/`.

Inspect Git status and the managed diff before staging. For the retired `workspace-config` module or orphan branch, use **Forced migration from the retired branch layout** in the sync prompt. Preserve newer project files. Never merge unrelated histories wholesale or remove a branch without explicit authorization.
