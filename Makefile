MAIN := main.py
MAP ?= maps/easy/01_linear_path.txt
ARGS ?=

MYPY_FLAGS := --warn-return-any --warn-unused-ignores \
	--ignore-missing-imports --disallow-untyped-defs --check-untyped-defs

UV := $(shell command -v uv 2>/dev/null)
ifneq ($(UV),)
	PYTHON := uv run python3
	FLAKE8 := uv run flake8
	MYPY := uv run mypy
else ifneq ($(wildcard .venv/bin/python3),)
	PYTHON := .venv/bin/python3
	FLAKE8 := .venv/bin/python3 -m flake8
	MYPY := .venv/bin/python3 -m mypy
else
	PYTHON := python3
	FLAKE8 := flake8
	MYPY := mypy
endif

.PHONY: install run debug clean lint lint-strict test

install:
	@if command -v uv >/dev/null 2>&1; then \
		uv sync; \
	else \
		python3 -m venv --system-site-packages .venv; \
		.venv/bin/pip install flake8 mypy; \
	fi

run:
	$(PYTHON) $(MAIN) $(MAP) $(ARGS)

debug:
	$(PYTHON) -m pdb $(MAIN) $(MAP) $(ARGS)

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	rm -rf .mypy_cache .pytest_cache

lint:
	$(FLAKE8) .
	$(MYPY) . $(MYPY_FLAGS)

lint-strict:
	$(FLAKE8) .
	$(MYPY) . --strict

test:
	$(PYTHON) -m unittest discover -s tests -v
