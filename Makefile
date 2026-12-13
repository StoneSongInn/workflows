# make lint    check this repository, its scripts and its workflows (needs uv)
# make test    the tools' unit tests
# make plan    what would change on GitHub; changes nothing (needs gh)

PYTHON ?= python3
export PYTHONDONTWRITEBYTECODE := 1

.PHONY: lint test plan

lint:
	$(PYTHON) tools/check.py repo . --repo workflows
	uvx --from actionlint-py==1.7.12.24 actionlint .github/workflows/*.yml
	uvx ruff@0.17.6 check --config 'line-length=160' tools tests

test:
	$(PYTHON) -m unittest discover -s tests -v

plan:
	$(PYTHON) tools/settings.py plan
