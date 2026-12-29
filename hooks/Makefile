.DEFAULT_GOAL := help
.PHONY: help test test-all integration clean

# uvx supplies PyYAML, which a uv-tool pytest lacks.
PYTEST := $(shell command -v uvx >/dev/null 2>&1 && echo uvx --with pyyaml pytest || command -v pytest 2>/dev/null || echo $(HOME)/.local/bin/pytest)

# Explicit list, not the directory: a new test_*.py runs only once it is added
# here, and the suite stays green while silently skipping it.
TEST_FILES := test_pretool_nudge.py test_local.py test_gh_text_lint.py test_prompt_nudge.py test_codex_hook.py test_stop.py test_memory_nudge.py test_skill_frontmatter_lint.py test_statusline.py test_caveman.py test_agy_hook.py

help:
	@echo "make test     - run bundled pytest cases ($(TEST_FILES))"
	@echo "make test-all - same as test, but verbose"
	@echo "make integration - the same cases on Python 3.9, then the pi extension tests (Node 22.18 or newer)"
	@echo "make clean    - remove __pycache__"

test:
	$(PYTEST) -q $(TEST_FILES)

test-all:
	$(PYTEST) -v $(TEST_FILES)

integration:
	UV_PYTHON=3.9 $(MAKE) test
	cd pi-claude-hooks && node --test 'test/**/*.test.ts'

clean:
	rm -rf __pycache__
