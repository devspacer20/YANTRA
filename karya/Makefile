PY ?= python3

.PHONY: run test once install lint help

run:            ## Run the karya TUI in your terminal
	$(PY) -m karya

test:           ## Run the test suite (stdlib unittest)
	$(PY) -m unittest discover -s tests

install:        ## pip install this package
	$(PY) -m pip install .

lint:           ## byte-compile check
	$(PY) -m py_compile karya/*.py

help:           ## Show targets
	@grep -hE '^[a-zA-Z_-]+:.*?##' $(MAKEFILE_LIST) | sed 's/:.*##/  /'
