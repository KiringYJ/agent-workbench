# Playwright MCP

When a project enables Playwright MCP, set these launch arguments in its project-scoped MCP configuration. [Playwright MCP configuration](https://github.com/microsoft/playwright-mcp#configuration)

- **Browser updates.** Use `--browser=chrome` to select installed Google Chrome. Keep Chrome on a supported, security-patched release. Check `chrome://settings/help` or the host package manager, then restart the MCP browser and verify the version it launches. [Chrome update instructions](https://support.google.com/chrome/answer/95414)
- **Process sandbox.** Set `--sandbox` explicitly. If Chrome fails to start with the sandbox enabled, fix the launch environment before proceeding.
- **Browser profile.** Set `--isolated` to start each session with fresh browser state. Keep personal profiles and saved sign-ins out of sessions that visit untrusted sites.

For untrusted sites, run the MCP server and browser in a separate environment without development credentials or access to personal browser sessions.
