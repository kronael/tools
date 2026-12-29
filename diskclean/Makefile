name = diskclean
PREFIX ?= $(HOME)/.local/bin

.PHONY: test check install clean

test: check
	bash test.sh

check:
	bash -n $(name)
	bash -n test.sh

install:
	mkdir -p $(PREFIX)
	install -m 755 $(name) $(PREFIX)/$(name)

clean:
