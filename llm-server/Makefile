export UV_LOCK_TIMEOUT ?= 120

.PHONY: prepare check right test integration build install clean

prepare:
	uv sync

check:
	uv run ruff check .
	uv run ruff format --check .

right:
	uv run pyright

test:
	uv run python -m pytest -q

integration:
	@true

build:
	uv build

install:
	uv tool install --force .

clean:
	find . -type f \( -name '*.pyc' -o -path './dist/*' \) -delete
