# Gemini Notes

Gemini can use `GEMINI.md` as a thin entrypoint that imports `AI_AGENT_GUIDE.md`, `AI_AGENT_PROJECT.md`, and the routing binding in `.gemini/agent-routing.md`.

Gemini CLI discovers project Agent Skills under `.agents/skills/`. Do not create a `.gemini/skills/` mirror solely for discovery. Keep `GEMINI.md` limited to imports or genuinely Gemini-specific loader behavior.
