SHELL := /usr/bin/env bash
outdir ?= $(CURDIR)/dist

.PHONY: srpm

srpm:
	@set -euo pipefail; \
	VERSION="$$(./scripts/get-version.sh)"; \
	if [ "$$VERSION" = "0.0.0" ]; then \
	  VERSION="$$(awk '/^Version:/ {print $$2; exit}' unmusic.spec)"; \
	fi; \
	TOPDIR="$$(mktemp -d)"; \
	trap 'rm -rf "$$TOPDIR"' EXIT; \
	mkdir -p "$$TOPDIR/SOURCES" "$$TOPDIR/SPECS" "$$TOPDIR/SRPMS" "$(outdir)"; \
	tar --exclude=.git --exclude=dist --exclude=.venv --exclude=models \
	    --transform="s,^\.,unmusic-$$VERSION," \
	    -czf "$$TOPDIR/SOURCES/unmusic-$$VERSION.tar.gz" .; \
	sed "s/^Version:.*/Version:        $$VERSION/" unmusic.spec > "$$TOPDIR/SPECS/unmusic.spec"; \
	rpmbuild --define "_topdir $$TOPDIR" -bs "$$TOPDIR/SPECS/unmusic.spec"; \
	cp "$$TOPDIR/SRPMS/"*.src.rpm "$(outdir)/"
