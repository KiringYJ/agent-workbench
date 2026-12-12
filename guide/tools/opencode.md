# OpenCode Notes

OpenCode automatically discovers `AGENTS.md`. Add the generated guide to `opencode.json` so OpenCode also loads it:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "instructions": [
    "AI_AGENT_GUIDE.md"
  ]
}
```

If a project already has `opencode.json`, add the guide to the existing `instructions` array and preserve unrelated instructions and settings.

OpenCode discovers project Agent Skills under `.agents/skills/`. Do not create a separate `.opencode/skills/` mirror solely for discovery.
