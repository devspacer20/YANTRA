# ytop — convenience targets. No build step needed (pure Python).
PY ?= python3

.PHONY: run test once once-json help install lint

run:            ## Run the TUI in your terminal
	$(PY) -m ytop

once:           ## One plain-text snapshot (no TUI)
	$(PY) -m ytop --once

once-json:      ## One JSON snapshot
	$(PY) -m ytop --once-json

test:           ## Run the test suite (stdlib unittest)
	$(PY) -m unittest discover -s tests

install:        ## pip install this package
	$(PY) -m pip install .

lint:           ## byte-compile check
	$(PY) -m py_compile ytop/*.py

help:           ## Show targets
	@grep -hE '^[a-zA-Z_-]+:.*?##' $(MAKEFILE_LIST) | sed 's/:.*##/  /'
