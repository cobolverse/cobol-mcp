# Agent observability

Not surveillance: when an autonomous change goes wrong, you need to know what
the agent did. Every agent PR carries a run report in `agent-runs/`.

## The report

`make report AGENT="Claude Code" MODEL=claude-opus-5-6 TASK="fix the drifting reduction"`
writes `agent-runs/<date>-<slug>.json`, valid against
`schemas/agent-run.schema.json`:

| Field | What | From |
|---|---|---|
| `agent.name`, `agent.model`, `agent.role` | who did it | `AGENT`, `MODEL`, `ROLE` |
| `agent.session` | link to the transcript, if any | `SESSION` |
| `task.summary`, `task.spec`, `task.issue`, `task.requested_by` | what was asked | `TASK`, `SPEC`, `ISSUE`, `REQUESTED_BY` |
| `started_from`, `head_at_report` | commits | git |
| `files_modified` | every file changed or added | git |
| `commands` | every shell command, in order | `build/agent-commands.jsonl` (Claude Code hook) |
| `checks.validate`, `checks.tests` | what ran and the results | `build/` |
| `permissions` | elevated permissions used | `COB_ALLOW_PROTECTED` |
| `approvals` | human approvals relied on | `APPROVALS="@iladin: change ci.yml"` |
| `limitations` | what wasn't done or checked | `LIMITATIONS="a; b"` |

The final commit is the one that adds the report (`git log -- agent-runs/<file>`).

## Where commands come from

Claude Code: `.claude/hooks/log_command.py` (a PostToolUse hook) appends each
shell command to `build/agent-commands.jsonl`, so the list is recorded by the
harness, not remembered by the model (`commands_source: hook-log`). Other
agents can write the same JSON lines file, or the report says
`commands_source: none`.

## What CI checks

The `pull-request` job validates every report a PR adds against the schema.
It can't prove a report is complete; it makes a missing or malformed one
visible. Reviewers compare `files_modified` with the diff and
`checks.validate` with CI's own run.
