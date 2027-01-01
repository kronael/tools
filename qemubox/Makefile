name = qemubox
PREFIX ?= $(HOME)/.local/bin

.PHONY: test test-native image install install-launcher clean

test:
	bash -n $(name)
	bash -n guest-init
	sh -n initrd-init
	sh -n qemubox-codex-bridge
	bash -n firebox-session
	bash -n test-native.sh
	bash test.sh

test-native:
	timeout --foreground 1800 bash test-native.sh

image:
	QEMUBOX_SOURCE="$(abspath ..)" bash ./$(name) build-base

ifneq ($(filter install,$(MAKECMDGOALS)),)
image: | install-launcher
endif

install: install-launcher image

install-launcher:
	$(MAKE) -C ../dispatch install PREFIX="$(abspath $(PREFIX))"
	install -Dm755 $(name) "$(PREFIX)/$(name)"
	ln -sf $(name) "$(PREFIX)/firebox"

clean:
	rm -f "$(PREFIX)/$(name)" "$(PREFIX)/firebox"
