PREFIX ?= $(HOME)/.local/bin

.PHONY: install clean demo test check

install:
	mkdir -p $(PREFIX)
	install -m 755 rig $(PREFIX)/rig
	$(PREFIX)/rig install
	# clean old gt symlinks
	rm -f $(PREFIX)/gt $(PREFIX)/gto
	rm -f $(PREFIX)/gtp $(PREFIX)/gtr
	rm -f $(PREFIX)/gt-checkout $(PREFIX)/gt-push $(PREFIX)/gt-rebase
	rm -f $(PREFIX)/gb $(PREFIX)/gpo $(PREFIX)/gtb $(PREFIX)/gt-branch
	rm -f ~/bin/gt ~/bin/gco ~/bin/gto ~/bin/gtp ~/bin/gtr

clean:
	test ! -d $(PREFIX) || find $(PREFIX) -maxdepth 1 -type l \( -lname rig -o -lname $(PREFIX)/rig \) -delete
	rm -f $(PREFIX)/rig

test: check
	bash test.sh

check:
	bash -n rig test.sh

tmp/demo.cast: demo/run.ts
	mkdir -p tmp
	COLUMNS=80 LINES=30 asciinema rec tmp/demo.cast --overwrite --cols 80 --rows 30 -c 'bun run demo/run.ts'

demo/demo.gif: tmp/demo.cast
	agg --theme solarized-light --font-size 16 \
	    --cols 80 --rows 30 \
	    --idle-time-limit 3 --last-frame-duration 8 \
	    tmp/demo.cast demo/demo.gif

demo: demo/demo.gif
