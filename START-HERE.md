# Start here (no terminal needed)

1. [Download the latest ZIP](https://github.com/trackukraine/t3-captain-starter-kit/releases/latest/download/t3-captain-starter-kit.zip) (or clone the [repo](https://github.com/trackukraine/t3-captain-starter-kit)). Unzip it into a normal folder with no spaces in the path (for example `~/t3-captain-starter-kit`; avoid spaces so shell snippets do not break, and note macOS may ask for permission if left in `~/Downloads`).
2. Open **T3 Code**, enable the providers you use (Claude, Codex, Antigravity, etc.) in Settings, and open a fresh thread inside your main project folder (not a Scratch thread if you want project-scoped skills).
3. Use default or full-access runtime mode (narrower modes pause for approval on every write and block `t3_mcp_server_update`).
4. Paste the message below into that thread, replacing the path with where you unzipped this folder:

```text
Read `/path/to/t3-captain-starter-kit` (start with `README.md`, `T3-CHEATSHEET.md`, and `PROMPTS.md`).

Help me set up T3 Code in three steps:
1. Inspect my setup (`orchestrator_capabilities`, `t3_project_list`, `t3_mcp_servers_read`) without changing anything yet.
2. Ask me the short setup questions from Prompt 1 (projects, builder vs. reviewer models, project vs. global skill install, escalation rules, sidebar thread groups, and whether this is a UI project that needs `DESIGN.md`).
3. Once I answer, check for existing instruction/skill/hook collisions (preserving customizations and asking before replacing anything), install the skills for my enabled providers, create or merge `AGENTS.md` plus short `CLAUDE.md` and `GEMINI.md` pointers, copy the templates (`tasks/MISTAKES.md`, `scripts/hygiene_gate.py`, and optional `scripts/careful_guard.py` PreToolUse hook for Antigravity and Claude Code only, not Codex), verify the installation in a fresh session, and walk me into Prompt 2 (MCP servers) and Prompt 3 (existing workstreams).
```

Your T3 agent will handle the file layout, provider links, project registration, and MCP setup for you. On Windows without Developer Mode enabled, copy skill folders instead of symlinking them (and note that `hygiene_gate.py --self-test` will skip and report symlink checks if Windows symlink privileges are unavailable). Note on `careful_guard.py`: it guards POSIX shells (`bash`/`sh`/`zsh` on macOS, Linux, WSL, and Git Bash) for Antigravity (`.agents/hooks.json`; Antigravity ignores workspace hook execution errors fail-open, so verify `python3` is on `PATH` and `--self-test` passes) and Claude Code (`.claude/settings.json`). Do not wire it for native Windows PowerShell/`cmd.exe` or Codex `.codex/hooks.json` (where `permissionDecision: "ask"` is currently unsupported).

Want a quick overview before you paste? Skim [T3-CHEATSHEET.md](./T3-CHEATSHEET.md).
