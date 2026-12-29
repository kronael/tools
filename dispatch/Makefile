.PHONY: install clean test check

PREFIX ?= $(HOME)/.local/bin
IS_OURS = grep -qsF 'dispatch models [model...]'

install:
	mkdir -p "$(PREFIX)"
	test ! -e "$(PREFIX)/dispatch" -a ! -L "$(PREFIX)/dispatch" || $(IS_OURS) "$(PREFIX)/dispatch" \
		|| { echo "Refused: $(PREFIX)/dispatch is another program" >&2; exit 1; }
	install -m 755 dispatch "$(PREFIX)/dispatch"
	"$(PREFIX)/dispatch" install

clean:
	! $(IS_OURS) "$(PREFIX)/dispatch" || { \
		models=$$(bash dispatch models) || exit 1; \
		printf '%s\n' "$$models" | cut -f1,2 | while IFS='	' read -r name command; do \
			[ "$$name" = "$$command" ] || [ "$$(readlink "$(PREFIX)/$$name")" != dispatch ] \
				|| rm -f "$(PREFIX)/$$name"; \
		done; \
		rm -f "$(PREFIX)/dispatch"; }

test: check
	bash test.sh

check:
	bash -n dispatch
	bash -n test.sh
