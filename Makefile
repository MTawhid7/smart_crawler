.PHONY: check lint typecheck test docs-check

check: lint typecheck test docs-check

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy

test:
	uv run pytest

docs-check:
	uv run python scripts/check_docs_links.py
