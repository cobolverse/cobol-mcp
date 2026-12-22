# CLAUDE.md

@AGENTS.md

## Claude Code specifics

- Skills: `.claude/skills/` is generated from `.agents/skills/` (`make sync-agents`),
  and subagents in `.claude/agents/` from `.github/agents/`. Edit the sources.
- `.claude/settings.json` allows the make targets and read-only git without
  prompting, and denies reading `.env*` files, keys, the evals' hidden tests
  and solutions, force-pushes and pushes to `main`.
- `.claude/hooks/guard.py` refuses edits to protected paths (project.yaml:
  protected_paths) unless the person has set `COB_ALLOW_PROTECTED=1` for the
  session. If it blocks you, stop and ask; don't route around it.
- `.claude/hooks/log_command.py` logs every shell command you run to
  `build/agent-commands.jsonl` for your run report (`make report`).
- The Stop hook asks you, once, to run `make validate` and `make report` if
  files changed since validate last passed.
