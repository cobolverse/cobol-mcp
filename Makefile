# The one interface for humans, agents and CI. `make help` lists it.
# Every target an agent needs is also in project.yaml (commands), and CI
# runs these same targets, so "passes locally" and "passes in CI" agree.

PYTHON ?= python3

.DEFAULT_GOAL := help
.PHONY: help setup build test unit e2e container e2e-container lint format format-check \
        check-architecture check-project check-specs check-standard \
        check-workflows check-tools docs site validate eval-list \
        eval-selfcheck report clean sync-agents

help: ## list the targets
	@grep -hE '^[a-z0-9-]+( [a-z0-9-]+)*:.*## ' $(MAKEFILE_LIST) | \
	  awk -F':.*## ' '{printf "  make %-22s %s\n", $$1, $$2}'

setup: ## check the toolchain, install what's missing (idempotent)
	@scripts/setup.sh

build: ## check that the server compiles and starts
	@$(PYTHON) -m compileall -q cobol_mcp
	@$(PYTHON) -m cobol_mcp --version

test unit: ## the unit tests: no COBOL, offline, seconds
	@scripts/test.sh unit

e2e: ## the real tools on examples/ (needs cobc and Rust; fetches tools once)
	@$(PYTHON) -m cobol_mcp setup
	@scripts/test.sh e2e

container: ## build the container, with all four compilers
	docker build -t cobol-mcp .

e2e-container: ## the same end-to-end tests, against that container
	@COBOL_MCP_COMMAND="docker run -i --rm --network none -v $(CURDIR)/examples:/work:ro cobol-mcp" \
	  COBOL_MCP_EXPECT="gnucobol gcobol cobol2rust ferrobol" \
	  scripts/test.sh e2e

lint: ## house style, project.yaml, workflows, shellcheck
	@scripts/lint.sh

format: ## rewrite sources into the house format
	@$(PYTHON) tools/house_style.py --format

format-check: ## fail if make format would change anything
	@$(PYTHON) tools/house_style.py --check

check-project: ## project.yaml matches its schema and the tree
	@$(PYTHON) tools/project.py

check-architecture: ## the import graph obeys project.yaml
	@mkdir -p build
	@$(PYTHON) tools/check_architecture.py --json build/architecture.json

check-specs: ## every spec test case has a test
	@$(PYTHON) tools/check_specs.py

check-standard: ## the repo meets STANDARD.md (standard.yaml)
	@$(PYTHON) tools/check_standard.py

check-workflows: ## actions pinned to SHAs, least-privilege permissions
	@$(PYTHON) tools/check_workflows.py

check-tools: ## the checks' own tests
	@$(PYTHON) -m unittest discover -s tools/tests -t . -q

docs: ## regenerate generated docs (docs/architecture.mmd)
	@$(PYTHON) tools/check_architecture.py --write-docs

site: ## build the website into build/site (with real answers)
	@$(PYTHON) site/build.py

sync-agents: ## regenerate .claude/skills and .claude/agents from their sources
	@$(PYTHON) tools/sync_agents.py

validate: ## every required check, in CI's order; run before every PR
	@scripts/validate.sh

eval-list: ## the agent evaluation tasks
	@$(PYTHON) tools/eval.py list

eval-selfcheck: ## each eval fails before its fix and passes after it
	@$(PYTHON) tools/eval.py selfcheck

report: ## write an agent run report: make report AGENT=... MODEL=... TASK=...
	@$(PYTHON) tools/agent_report.py write

clean: ## remove build output
	rm -rf build
