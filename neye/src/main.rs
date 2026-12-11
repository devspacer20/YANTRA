use clap::Parser;

use neye::cli::{self, Cli};

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    if std::env::var_os("RUST_LOG").is_some() {
        let _ = tracing_subscriber::fmt().try_init();
    }
    let cli = Cli::parse();
    cli::run(cli).await
}
