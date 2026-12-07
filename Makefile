UV ?= uv
COMPOSE ?= docker compose
RUN := $(COMPOSE) run --rm --no-deps
UV_CACHE_VOLUME ?= openedx-ai-assistant-uv-cache

.PHONY: sync lock format lint check migrations-check uv-cache test test-unit \
	test-distribution test-browser shell build clean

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

uv-cache:
	@docker volume create $(UV_CACHE_VOLUME) >/dev/null

test: uv-cache ## full suite: python, distribution, browser
	$(COMPOSE) build --quiet
	$(RUN) tests
	$(RUN) browser

test-unit: uv-cache ## python tests without browser or built-artifact installs
	$(RUN) tests uv run --frozen --no-sync pytest -q tests --ignore=tests/browser --ignore=tests/test_distribution.py

test-distribution: uv-cache ## built-artifact metadata and isolated install checks
	$(RUN) tests uv run --frozen --no-sync pytest -q tests/test_distribution.py

test-browser: uv-cache ## Playwright Chromium tests of the shipped assets
	$(RUN) browser

shell: uv-cache ## interactive shell in the test image
	$(RUN) tests sh

build:
	$(UV) build

clean:
	rm -rf .venv .pytest_cache .ruff_cache build dist *.egg-info
