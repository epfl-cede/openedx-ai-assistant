UV ?= uv

.PHONY: sync lock format lint check migrations-check test test-distribution build clean

sync:
	$(UV) sync --extra test

lock:
	$(UV) lock

format:
	$(UV) run --frozen ruff check --select I --fix .
	$(UV) run --frozen ruff format .

lint:
	$(UV) run --frozen ruff check .
	$(UV) run --frozen ruff format --check .

migrations-check:
	$(UV) run --frozen python manage.py makemigrations openedx_ai_assistant --check --dry-run

check: lint migrations-check

test:
	./scripts/test.sh

test-distribution:
	./scripts/test-distribution.sh

build:
	$(UV) build

clean:
	rm -rf .venv .pytest_cache .ruff_cache build dist *.egg-info
