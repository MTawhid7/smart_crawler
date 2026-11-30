.PHONY: check lint typecheck test docs-check readiness

check: lint typecheck test docs-check readiness

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy

test:
	uv run pytest

docs-check:
	uv run python scripts/check_docs_links.py

readiness:
	uv run python scripts/check_public_readiness.py
