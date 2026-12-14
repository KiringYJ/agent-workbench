# Security and Safety

## Secrets and Sensitive Data

- Never commit secrets, tokens, private keys, credentials, `.env` files, local database dumps, or personal data.
- If sensitive material appears in the working tree, stop and report it without copying the secret into logs or summaries.
- Do not print secret values. Redact them when context is necessary.

## Local Path Privacy

- Treat every repository and GitHub surface as potentially public. Keep real machine-local absolute paths confined to local execution or private diagnostics.
- Before committing or publishing, inspect changed content and outbound metadata for Windows drive, UNC, user-profile, and POSIX home paths; replace them with repository-relative paths or neutral placeholders such as `<repo>`, `<workspace>`, or `<home>`.

## Action and Scope Boundaries

- Answer, review, diagnosis, and planning requests authorize inspection and reporting; implementation requests authorize the requested local edits and relevant non-destructive validation.
- Require authorization for external writes, destructive or irreversible actions, material costs, credential-gated actions, or material scope expansion. Reuse authorization already given for the same action.
- If a blocker affects part of the task, pause only the affected actions. Complete and verify independent authorized work. Before requesting missing approval, finish permitted preparation and validation. Do not invent gates for hypothetical risks.
- Modify only in-scope files and preserve unrelated or concurrent working-tree changes as user-owned.
- Do not modify application source code during an agent-workbench sync unless the user separately requests application changes.
- Do not install dependencies, plugins, marketplaces, extensions, or global/user-scope configuration as part of instruction sync.
- Prefer project-scoped configuration over user-scoped configuration.

## Playwright MCP

Use updated Chrome with sandboxing and an isolated profile. Separate untrusted browsing from credentials. For setup or troubleshooting, read the `tools/playwright` module in the guide or `guide/tools/playwright.md` at the configured workbench source.

## Generated Instruction Files

Keep project notes in `AGENTS.md` and preserve marked manual blocks in `AI_AGENT_GUIDE.md`. Follow the sync prompt's **Hard safety rules** and mode-specific scope before changing any managed file. Audit is read-only. Preserve unregistered work and require explicit confirmation for each proposed deletion or reviewed group of safe removals. Never delete outside normalized, allowlisted managed paths.
