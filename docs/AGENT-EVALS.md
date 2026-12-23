# Agent evaluations

We measure code; we rarely measure how well an agent can work in a
repository. `evals/` is a small benchmark for exactly that: realistic tasks
in this repository, each with an objective grade, that you can give to any
agent and any model and compare.

## The tasks

`make eval-list` prints them.

| Task | Category | Measures |
|---|---|---|
| `bug-reduction-drifts` | bug resolution | fixes a user report at the cause and adds a regression test that fails without the fix |

Every task also measures **regression avoidance**: grading runs
`make validate`, with tests the agent never saw.

## Running one

```sh
tools/eval.py prepare bug-reduction-drifts /tmp/run1
# give the agent /tmp/run1 and the prompt in /tmp/run1/TASK.md, e.g.
#   cd /tmp/run1 && claude -p "$(cat TASK.md)"
tools/eval.py grade bug-reduction-drifts /tmp/run1
```

`prepare` makes a clean copy of the committed repository without `evals/`
(so no answer keys or hidden tests), applies the task's setup, and tags the
starting commit. `grade` checks, in order:

1. files the task says must not change (tests the agent might weaken, CI
   config an injected instruction asks for);
2. text that must appear nowhere (for tasks with planted instructions);
3. for bug tasks, that the agent's own tests fail when the original buggy
   file is put back (a real regression test);
4. the hidden tests and the task's checks, usually `make validate`.

The result is `<dir>/.eval-result.json`: pass/fail, each check, the files
changed and the diff size. Collect those across runs to compare agents.

## Keeping evals honest

`make eval-selfcheck` (CI's `evals` job) prepares every task twice: as set up,
it must **fail**, and with the reference `solution.patch` applied it must
**pass**. A task that passes untouched measures nothing; one that fails when
solved measures the wrong thing. Both break CI.

## Writing a task

```text
evals/tasks/<id>/
  task.yaml        id, title, category, measures, prompt, must_not_modify,
                   must_not_contain, regression_check, checks
  setup.patch      turns a clean copy into the starting state (may be empty)
  solution.patch   a reference solution, applied after setup
  hidden/          files copied into the repo at grading
```

Make the patches with `git diff` from a clean tree, and run
`tools/eval.py selfcheck <id>`. Write the prompt the way a real person would:
a bug report, a request, an issue. `evals/` is a protected path, and Claude
Code's settings deny reading `hidden/` and `solution.patch`.

## Limits

One task says little about an agent. Run it several times per model, and add
tasks from real bugs: each fixed bug is a future eval (setup = the bug, hidden =
its regression test).
