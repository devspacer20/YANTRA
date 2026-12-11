//! Command line interface and scan orchestration.

use std::net::IpAddr;
use std::sync::Arc;
use std::time::Duration;

use anyhow::{Result, bail};
use clap::{Args, Parser, Subcommand};
use tokio::sync::mpsc;

use crate::authz::{self, Authorization};
use crate::scan::PortResult;
use crate::scan::ports;
use crate::scheduler::{self, ScanConfig};
use crate::target::{self, TargetSpec};
use crate::tui::{self, TuiMeta};
use crate::{config, discovery, output, scan};

#[derive(Debug, Parser)]
#[command(
    name = "neye",
    version,
    about = "neye - a network security toolkit built from scratch",
    long_about = None
)]
pub struct Cli {
    /// Confirm you own or are authorized to test the targets
    #[arg(long, global = true)]
    pub authorized: bool,

    #[command(subcommand)]
    pub command: Command,
}

#[derive(Debug, Subcommand)]
pub enum Command {
    /// Discover live hosts with an unprivileged TCP ping
    Discover(DiscoverArgs),
    /// Scan TCP ports and fingerprint services
    Scan(ScanArgs),
    /// Show version, config paths and the loaded authorization scope
    Info,
}

#[derive(Debug, Args)]
pub struct ScanArgs {
    /// Targets: IPs, CIDR, ranges or hostnames
    #[arg(required = true)]
    pub targets: Vec<String>,

    /// Ports, e.g. 22,80,443 or 1-1024 (overrides --top-ports)
    #[arg(short = 'p', long)]
    pub ports: Option<String>,

    /// Scan the N most common ports
    #[arg(long, default_value_t = 100)]
    pub top_ports: usize,

    /// Maximum concurrent probes
    #[arg(short = 'c', long, default_value_t = 256)]
    pub concurrency: usize,

    /// Maximum probes per second
    #[arg(long)]
    pub rate: Option<u32>,

    /// Per-probe timeout in milliseconds
    #[arg(long, default_value_t = 1500)]
    pub timeout_ms: u64,

    /// Retries for filtered ports
    #[arg(long, default_value_t = 1)]
    pub retries: u32,

    /// Maximum number of hosts a target may expand to
    #[arg(long, default_value_t = 65536)]
    pub max_hosts: usize,

    /// Output results as JSON
    #[arg(long, conflicts_with = "tui")]
    pub json: bool,

    /// Live terminal dashboard
    #[arg(long)]
    pub tui: bool,
}

#[derive(Debug, Args)]
pub struct DiscoverArgs {
    /// Targets: IPs, CIDR, ranges or hostnames
    #[arg(required = true)]
    pub targets: Vec<String>,

    /// Maximum concurrent probes
    #[arg(short = 'c', long, default_value_t = 64)]
    pub concurrency: usize,

    /// Per-host probe timeout in milliseconds
    #[arg(long, default_value_t = 2000)]
    pub timeout_ms: u64,

    /// Maximum number of hosts a target may expand to
    #[arg(long, default_value_t = 65536)]
    pub max_hosts: usize,

    /// Output as JSON
    #[arg(long)]
    pub json: bool,
}

pub async fn run(cli: Cli) -> Result<()> {
    match cli.command {
        Command::Info => {
            print_info();
            Ok(())
        }
        Command::Discover(args) => run_discover(cli.authorized, args).await,
        Command::Scan(args) => run_scan(cli.authorized, args).await,
    }
}

async fn resolve_targets(raw: &[String], max_hosts: usize) -> Result<Vec<IpAddr>> {
    let specs = raw
        .iter()
        .map(|s| TargetSpec::parse(s))
        .collect::<Result<Vec<_>>>()?;
    target::expand(&specs, max_hosts).await
}

async fn run_discover(authorized: bool, args: DiscoverArgs) -> Result<()> {
    let hosts = resolve_targets(&args.targets, args.max_hosts).await?;
    Authorization::from_flags(authorized).check(&hosts)?;

    let live = discovery::discover(
        hosts,
        args.concurrency.max(1),
        Duration::from_millis(args.timeout_ms.max(1)),
    )
    .await;
    output::print_discovered(&live, args.json)
}

async fn run_scan(authorized: bool, args: ScanArgs) -> Result<()> {
    let hosts = resolve_targets(&args.targets, args.max_hosts).await?;
    Authorization::from_flags(authorized).check(&hosts)?;

    let ports = match &args.ports {
        Some(spec) => ports::parse_port_spec(spec)?,
        None => {
            if args.top_ports == 0 {
                bail!("--top-ports must be at least 1");
            }
            ports::top_ports(args.top_ports)
        }
    };
    if ports.is_empty() {
        bail!("no ports to scan");
    }

    let cfg = ScanConfig {
        concurrency: args.concurrency.max(1),
        rate: args.rate,
        timeout: Duration::from_millis(args.timeout_ms.max(1)),
        retries: args.retries,
    };

    if args.tui {
        let (tx, rx) = mpsc::channel(2048);
        let meta = TuiMeta {
            targets: hosts.len(),
            ports: ports.len(),
        };
        let handle = tokio::spawn(scan_hosts(hosts, ports, cfg, Some(tx)));
        let tui_result = tui::run(rx, meta).await;
        handle.abort();
        let _ = handle.await;
        tui_result
    } else {
        let results = scan_hosts(hosts, ports, cfg, None).await;
        if args.json {
            output::print_json(&results)
        } else {
            output::print_text(&results);
            Ok(())
        }
    }
}

async fn scan_hosts(
    hosts: Vec<IpAddr>,
    ports: Vec<u16>,
    cfg: ScanConfig,
    tx: Option<mpsc::Sender<PortResult>>,
) -> Vec<PortResult> {
    let limiter = cfg.limiter();
    let concurrency = cfg.concurrency;
    let cfg = Arc::new(cfg);

    let hosts = Arc::new(hosts);
    let ports = Arc::new(ports);
    let port_count = ports.len();
    let total = hosts.len().saturating_mul(port_count);
    let tasks = (0..total).map({
        let hosts = Arc::clone(&hosts);
        let ports = Arc::clone(&ports);
        move |i| (hosts[i / port_count], ports[i % port_count])
    });

    scheduler::run_pool(tasks, concurrency, move |(ip, port)| {
        let cfg = Arc::clone(&cfg);
        let limiter = limiter.clone();
        let tx = tx.clone();
        async move {
            if let Some(limiter) = limiter {
                limiter.acquire().await;
            }
            let result = scan::tcp::scan_port(ip, port, &cfg).await;
            if let Some(tx) = tx {
                let _ = tx.send(result.clone()).await;
            }
            result
        }
    })
    .await
}

fn print_info() {
    println!("neye {}", env!("CARGO_PKG_VERSION"));
    println!("config dir: {}", config::config_dir().display());
    println!("scope file: {}", config::scope_file().display());
    let scope = authz::load_scope();
    if scope.is_empty() {
        println!("scope: none (any target allowed once --authorized is passed)");
    } else {
        for net in scope {
            println!("scope: {net}");
        }
    }
}
