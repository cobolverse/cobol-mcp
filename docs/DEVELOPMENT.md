# Development

## Get a working environment

**Devcontainer (recommended).** Open the repository in VS Code with the Dev
Containers extension, or in a GitHub Codespace.

**Your own machine (Ubuntu/Debian/WSL).**

```sh
make setup                              # what the offline checks need
python3 -m cobol_mcp setup --system     # GnuCOBOL, Rust and the tools, for make e2e
make validate                           # should pass on a fresh clone
```

macOS: `brew install python make shellcheck`, `pip install pyyaml jsonschema`,
then `python3 -m cobol_mcp setup --system`.

## The loop

```sh
make test                      # no COBOL, seconds
make e2e                       # the real tools, about a minute
make container e2e-container   # the same with gcobol and ferrobol
make validate                  # before every push
```

To try your checkout in Claude Code:

```sh
claude mcp add cobol-dev -e PYTHONPATH="$PWD" -- python3 -m cobol_mcp
```

## Taking a newer corn.py

Copy `corn.py` from cobolverse/corn, change nothing in it, and update the commit
in `docs/ARCHITECTURE.md`. Then `make e2e` and `make container e2e-container`.

## The site

`make site` calls the tools on `examples/` and writes `build/site`. Then
`python3 -m http.server -d build/site`.

## Branches, commits, PRs

- Work on a branch; `main` only changes through PRs (the ruleset enforces it).
- Conventional Commits for commit messages and PR titles (CI checks titles).
- Fill in the PR template. Agents attach their run report (`make report`).

## Releasing

`.agents/skills/release-management/SKILL.md`. A person pushes the tag. The
container is published from `main` as `latest`, and from each tag.
