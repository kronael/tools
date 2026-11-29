.PHONY: test install clean

test:
	uv run --locked python -m pytest -q

install:
	uv tool install --reinstall .

clean:
	rm -rf .pytest_cache .ship
