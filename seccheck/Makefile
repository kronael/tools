.PHONY: install clean test check integration

PREFIX ?= $(HOME)/.local/bin

install:
	mkdir -p "$(PREFIX)"
	install -m 755 seccheck "$(PREFIX)/seccheck"

clean:
	rm -f "$(PREFIX)/seccheck"

test: check
	bash test.sh

check:
	bash -n seccheck
	bash -n test.sh
	bash -n integration.sh

integration:
	bash integration.sh
