//! TCP connect scanning.

use std::net::{IpAddr, SocketAddr};
use std::time::Duration;

use tokio::net::TcpStream;
use tokio::time::timeout;

use crate::scan::{PortResult, PortState};
use crate::scheduler::ScanConfig;
use crate::services;

pub async fn scan_port(ip: IpAddr, port: u16, cfg: &ScanConfig) -> PortResult {
    let addr = SocketAddr::new(ip, port);
    let mut state = PortState::Filtered;

    for attempt in 0..=cfg.retries {
        match timeout(cfg.timeout, TcpStream::connect(addr)).await {
            Ok(Ok(mut stream)) => {
                let service = services::probe(&mut stream, ip, port).await;
                return PortResult {
                    ip,
                    port,
                    state: PortState::Open,
                    service: Some(service),
                };
            }
            Ok(Err(err)) => {
                state = match err.kind() {
                    std::io::ErrorKind::ConnectionRefused => PortState::Closed,
                    _ => PortState::Filtered,
                };
                if state == PortState::Closed {
                    break;
                }
            }
            Err(_) => state = PortState::Filtered,
        }
        if attempt < cfg.retries {
            tokio::time::sleep(Duration::from_millis(50)).await;
        }
    }

    PortResult {
        ip,
        port,
        state,
        service: None,
    }
}
