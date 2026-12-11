UV := uv
VENV := .venv
PYTHON := $(if $(wildcard $(VENV)/bin/python),$(VENV)/bin/python,python3)
FLAKE8 := $(if $(wildcard $(VENV)/bin/flake8),$(VENV)/bin/flake8,flake8)
MYPY := $(if $(wildcard $(VENV)/bin/mypy),$(VENV)/bin/mypy,mypy)
PYTEST := $(if $(wildcard $(VENV)/bin/pytest),$(VENV)/bin/pytest,pytest)

MAIN := main.py
MAP ?= maps/easy/01_linear_path.txt
ARGS ?=

MYPY_FLAGS := --warn-return-any --warn-unused-ignores --ignore-missing-imports \
	--disallow-untyped-defs --check-untyped-defs

.PHONY: install run debug clean lint lint-strict test

install:
	$(UV) sync

run:
	$(PYTHON) $(MAIN) $(MAP) $(ARGS)

debug:
	$(PYTHON) -m pdb $(MAIN) $(MAP) $(ARGS)

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	rm -rf .mypy_cache .pytest_cache .ruff_cache .coverage htmlcov

lint:
	$(FLAKE8) .
	$(MYPY) . $(MYPY_FLAGS)

lint-strict:
	$(FLAKE8) .
	$(MYPY) . --strict

test:
	$(PYTEST) -v
