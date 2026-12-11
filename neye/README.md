# neye

**neye** is a network security toolkit written from scratch in Rust.
No nmap, no metasploit under the hood: targets are expanded, probes are sent,
and responses are fingerprinted by neye itself.

Part of **YANTRA**.

## Status

Working today:

- **Target parsing** - IPv4/IPv6 addresses, CIDR blocks, ranges (`10.0.0.1-50`),
  hostnames; deduplicated and capped by `--max-hosts`.
- **Host discovery** - unprivileged TCP ping across common ports.
- **TCP connect scanning** - concurrent, rate-limited, timeout + retry control.
- **Service fingerprinting** - banner grabbing plus HTTP/SSH/FTP/SMTP/POP3/
  IMAP/Redis/MySQL signatures, product and version extraction.
- **Output** - human-readable table or JSON.
- **Live TUI dashboard** - ratatui/crossterm, progress gauge, scrollable open
  port table (`--tui`).
- **Authorization gate** - refuses to scan without `--authorized`, and can
  enforce an engagement scope file.

Planned (see roadmap): raw SYN/ACK/UDP scanning, OS fingerprinting, TLS
inspection, a vulnerability layer, and a module console.

## Getting started from a fresh clone

Requires a Rust toolchain ([rustup](https://rustup.rs) recommended):

```sh
git clone <repo-url> neye
cd neye

# build the release binary
cargo build --release      # or: make release

# run it
./target/release/neye --help
```

Or run it straight from cargo while hacking on it:

```sh
cargo run -- --help        # or: make run
```

To use `neye` from anywhere in your terminal:

```sh
# user-local install (no sudo; relies on ~/.local/bin being in PATH)
cp target/release/neye ~/.local/bin/

# or system-wide install
sudo make install          # installs to /usr/local/bin
```

## Usage

```sh
# Scan the 100 most common ports on one host
neye scan 192.168.1.10 --authorized

# Specific ports, JSON output
neye scan 192.168.1.0/24 -p 22,80,443,8000-8100 --authorized --json

# Live dashboard
neye scan 10.0.0.5 --tui --authorized

# Host discovery
neye discover 192.168.1.0/24 --authorized

# Where does neye keep config / scope?
neye info
```

Useful flags:

```
-c, --concurrency <N>   max probes in flight (default 256)
    --rate <N>          max probes per second
    --timeout-ms <N>    per-probe timeout (default 1500)
    --retries <N>       retries for filtered ports (default 1)
    --top-ports <N>     scan the N most common ports (default 100)
-p, --ports <SPEC>      explicit ports, e.g. 22,80,443 or 1-1024
    --max-hosts <N>     cap on expanded targets (default 65536)
    --json / --tui      output mode
```

## Authorization

neye only sends traffic after `--authorized` is passed, confirming you own or
have permission to test the targets. For engagements you can additionally pin
the allowed networks in `~/.config/neye/scope.txt`:

```
# only these networks may be scanned
10.10.0.0/16
192.168.50.0/24
```

When the scope file is non-empty, every expanded target must fall inside it or
neye refuses to run.

**Only scan systems you are allowed to test.**

## Layout

```
src/
  main.rs        entry point
  cli.rs         clap CLI + scan orchestration
  target.rs      target parsing/expansion
  authz.rs       authorization + scope enforcement
  scheduler.rs   concurrency pool and rate limiter
  discovery.rs   host discovery
  scan/          port lists, TCP connect engine, result types
  services/      banner grabbing and signature matching
  output.rs      text/JSON output
  tui/           live dashboard
```

## Tests

```sh
cargo test
# or: make test
```

## License

MIT - see [LICENSE](LICENSE).
