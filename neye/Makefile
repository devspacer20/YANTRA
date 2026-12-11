BIN := target/release/neye
PREFIX ?= /usr/local

.PHONY: build release test fmt clippy run install clean

build:
	cargo build

release:
	cargo build --release

test:
	cargo test

fmt:
	cargo fmt

clippy:
	cargo clippy --all-targets -- -D warnings

run:
	cargo run --

install: release
	install -Dm755 $(BIN) $(DESTDIR)$(PREFIX)/bin/neye

clean:
	cargo clean
