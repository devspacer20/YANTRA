//! Human and machine readable scan output.

use std::net::IpAddr;

use anyhow::Result;

use crate::scan::{PortResult, PortState};

pub fn print_text(results: &[PortResult]) {
    let mut open: Vec<&PortResult> = results.iter().filter(|r| r.is_open()).collect();
    open.sort_by_key(|r| (r.ip, r.port));

    if open.is_empty() {
        println!("no open ports found ({} probes)", results.len());
        return;
    }

    println!(
        "{:<24} {:>6}  {:<13} {:<16} VERSION",
        "HOST", "PORT", "SERVICE", "PRODUCT"
    );
    for result in &open {
        let service = result.service.as_ref();
        println!(
            "{:<24} {:>6}  {:<13} {:<16} {}",
            result.ip,
            result.port,
            service.map(|s| s.name.as_str()).unwrap_or("-"),
            service.and_then(|s| s.product.as_deref()).unwrap_or("-"),
            service.and_then(|s| s.version.as_deref()).unwrap_or("")
        );
    }

    let closed = results
        .iter()
        .filter(|r| r.state == PortState::Closed)
        .count();
    let filtered = results
        .iter()
        .filter(|r| r.state == PortState::Filtered)
        .count();
    println!(
        "\n{} open, {} closed, {} filtered ({} probes)",
        open.len(),
        closed,
        filtered,
        results.len()
    );
}

pub fn print_json(results: &[PortResult]) -> Result<()> {
    println!("{}", serde_json::to_string_pretty(results)?);
    Ok(())
}

pub fn print_discovered(hosts: &[IpAddr], json: bool) -> Result<()> {
    if json {
        println!("{}", serde_json::to_string_pretty(hosts)?);
    } else {
        for ip in hosts {
            println!("{ip}");
        }
        println!("\n{} host(s) up", hosts.len());
    }
    Ok(())
}
