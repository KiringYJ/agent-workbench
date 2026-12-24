# Base Agent Guide

## Purpose

This vendor-neutral baseline is generated as `AI_AGENT_GUIDE.md`. Keep project-specific instructions in the project-owned `AGENTS.md`, which points to this guide.

## Language Policy

All artifacts committed to a repository must be written in English: code, comments, documentation, commit messages, configuration, and generated examples. Conversation with a user may use any language, but repository content should stay in English unless the project explicitly documents a different policy in `AGENTS.md`.

## Operating Principles

- Inspect before editing, make the smallest reversible change that solves the real problem, and verify before claiming completion.
- Prefer current stable stacks, toolchains, runtimes, language standards, and project scaffolding for new work or upgrades unless project constraints require an older version.
- Preserve existing user behavior, public APIs, CLI flags, configuration formats, and machine-readable output unless the user explicitly requests a breaking change.
- Reuse existing project patterns before adding new abstractions.
- Do not add dependencies, services, code generators, plugins, marketplace entries, or global configuration without an explicit project decision.
- Treat project-local instructions as authoritative over generic guidance when they conflict.

## PowerShell and WSL execution

- When invoking Linux commands from PowerShell, always use `wsl.exe --exec`.
  Distribution options go before `--exec`. Never substitute `--` for `--exec`.
  WSL management commands such as `wsl.exe --list --verbose` are exempt.
- Prefer direct executable invocation with separate arguments. For multiline
  commands, use a standalone script via `wsl.exe --exec bash <script>` with
  explicit arguments. Avoid inline `bash -c` and `bash -lc` command strings.
  Never use them for destructive operations.
- Never rely on quoting alone to prevent premature variable expansion across
  runtimes. Apply these rules during setup, testing, cleanup, recovery and
  failure handling. All isolation and cleanup safeguards still apply.

## Safe test isolation and cleanup

- Never compose destructive operations across shells or interpreters. Keep
  target selection, validation and removal in one process. When crossing a
  runtime boundary, use a standalone script with explicit argument values.
  Never interpolate paths into command strings, eval or deferred shell code.
- Prefer an explicit test data directory and a scoped temporary directory
  API. The creator owns cleanup. Check creation succeeded before running
  tests or registering cleanup. Retain the exact directory and its identity.
- Never recursively delete a home, profile, workspace root, filesystem root
  or shared temporary root. Never use HOME, USERPROFILE, a working directory
  or another environment variable as the cleanup target. A child process
  may receive an isolated environment, but cleanup must never derive its
  scope from that environment or fall back to real user data.
- Before recursive cleanup, verify the canonical absolute target is the
  same directory created by this run and a strict descendant of the intended
  temporary parent. Reject empty, ambiguous, redirected or replaced targets.
  Never follow symlinks, junctions or other redirects outside the owned tree.
- Apply the same checks on failure, interruption and exit. If isolation or
  ownership is uncertain, skip the unsafe operation, preserve the files and
  report the issue. Test failure paths with disposable fixtures only.

## Standard Work Loop

1. Read `AGENTS.md` and follow its pointer to `AI_AGENT_GUIDE.md`.
2. Inspect the current implementation and relevant working-tree state.
3. For non-trivial work, state or internally maintain a short plan covering scope, verification, and risk.
4. For authorized edits, make the minimal change and run the checks documented in `AGENTS.md`.
5. Review any diff for accidental edits, secrets, generated noise, and stale documentation.

## Naming and Structure

- Use domain-specific, spelled-out names; retain established or standard abbreviations and existing intentional container names.
- Name source modules for singular concepts and peer-file collections with plurals when that distinction helps.
- Prefer simple, explicit control flow and early returns over deeply nested conditions.
- Promote repeated, environment-specific, arbitrary, or change-prone values to a named constant, configuration value, or documented project boundary.

## Output and Logging

Keep machine output and human diagnostics separate.

- Standard output is for command results or generated data.
- Standard error or the language logging framework is for progress, diagnostics, warnings, and errors.
- Library or domain code should not use raw print statements for status messages.
- Performance claims require measurements or profiling evidence.

## Dependency and External API Discipline

Before adopting or changing a dependency or SDK, consult version-specific official documentation, select a stable project-compatible version, and pin it according to the ecosystem. Confirm boundary behavior with a minimal reproduction or integration test, and document non-obvious reasons for the dependency.

## Documentation Discipline

Update documentation when behavior, commands, configuration, public APIs, layout, or onboarding changes. Keep `README.md` user-facing; place maintainer architecture, internal sync mechanics, and implementation notes in dedicated maintainer docs unless users need them.
