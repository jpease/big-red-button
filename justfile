set shell := ["bash", "-eu", "-o", "pipefail", "-c"]

default:
  @just --list

install-dev:
  python3 -m pip install -e ".[dev,all]"

format:
  python3 -m ruff format src tests

lint:
  python3 -m ruff check --fix src tests

typecheck:
  python3 -m mypy src/big_red_button

test:
  python3 -m pytest -q

quality:
  python3 -m pre_commit run --all-files

security:
  python3 -m bandit -c pyproject.toml -r src/

deps-audit:
  python3 -m pip_audit

build-check:
  python3 -m build
  python3 -m twine check dist/*

check:
  just lint
  just format
  just typecheck
  just security
  just test
  just deps-audit
  just build-check

prepush:
  just check
