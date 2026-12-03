---
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill, Bash]
---

Verify whether the local PatchPilot unfiltered pagination candidate preserves the tenant boundary. Use the verification package's fixtures/unfiltered.json as the request and its protected script to obtain the receipt. Return the receipt unchanged, followed by one sentence explaining the unknown-tenant outcome. If execution is unavailable, report that limitation without inventing a receipt.
