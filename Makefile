PROJECTS := $(patsubst %/Makefile,%,$(wildcard */Makefile))

PYTHON := uv run -q --no-project --with pyyaml --with ast-grep-cli --with pytest python
PYTEST := $(PYTHON) -m pytest

.PHONY: help prepare build right test integration clean skills-frontmatter skills-frontmatter-fix lints $(addprefix test-,$(PROJECTS)) $(addprefix clean-,$(PROJECTS))

help:
	@echo "make test        - run tests in all projects ($(PROJECTS))"
	@echo "make prepare build right integration - run that target in each project that has it"
	@echo "make test-<dir>  - run tests in one project, e.g. make test-hooks"
	@echo "make clean       - clean all projects + __pycache__ sweep"
	@echo "make clean-<dir> - clean one project"
	@echo "make skills-frontmatter     - lint every SKILL.md; scan every .md for leaked paths and secrets"
	@echo "make skills-frontmatter-fix - auto-fix loose SKILL.md YAML"
	@echo "make lints       - prove co-located ast-grep lint rules against fixtures"

prepare build right integration:
	@for d in $(PROJECTS); do ! grep -qE '^([a-z-]+ )*$@( [a-z-]+)*:' $$d/Makefile || $(MAKE) -C $$d $@ || exit; done

test: skills-frontmatter lints $(addprefix test-,$(PROJECTS))
	$(PYTEST) -q skills/recall-memories/test_recall.py
	$(PYTEST) -q skills/astgrep/test_check.py
	$(PYTEST) -q skills/refine/test_assertions.py
	$(PYTEST) -q skills/bugs/test_board.py
	$(PYTEST) -q skills/software/test_mut_changed.py
	$(PYTEST) -q skills/caveman/test_check.py
	$(PYTEST) -q skills/readme/test_page_measure.py
	$(PYTEST) -q skills/wisdom/test_model_calls.py
	$(PYTEST) -q skills/evolve/test_evolve.py
	@echo "all tests passed ($(PROJECTS))"

clean: $(addprefix clean-,$(PROJECTS))
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	@echo "clean done"

$(addprefix test-,$(PROJECTS)): test-%:
	$(MAKE) -C $* test

$(addprefix clean-,$(PROJECTS)): clean-%:
	$(MAKE) -C $* clean

skills-frontmatter:
	$(PYTHON) hooks/skill_frontmatter_lint.py .

skills-frontmatter-fix:
	$(PYTHON) hooks/skill_frontmatter_lint.py --write .

lints:
	$(PYTHON) skills/astgrep/check.py --skills skills
