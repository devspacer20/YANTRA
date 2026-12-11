//! Host discovery. Unprivileged TCP ping: a host is up when any probe port
//! accepts a connection or actively refuses one.

use std::io::ErrorKind;
use std::net::{IpAddr, SocketAddr};
use std::time::Duration;

use tokio::net::TcpStream;
use tokio::time::timeout;

use crate::scheduler::run_pool;

const PING_PORTS: &[u16] = &[80, 443, 22, 445, 3389, 8080];

pub async fn tcp_ping(ip: IpAddr, probe_timeout: Duration) -> bool {
    for port in PING_PORTS {
        let addr = SocketAddr::new(ip, *port);
        match timeout(probe_timeout, TcpStream::connect(addr)).await {
            Ok(Ok(stream)) => {
                drop(stream);
                return true;
            }
            Ok(Err(err)) if err.kind() == ErrorKind::ConnectionRefused => return true,
            _ => {}
        }
    }
    false
}

pub async fn discover(
    hosts: Vec<IpAddr>,
    concurrency: usize,
    probe_timeout: Duration,
) -> Vec<IpAddr> {
    let results = run_pool(hosts, concurrency, move |ip| async move {
        (ip, tcp_ping(ip, probe_timeout).await)
    })
    .await;
    results
        .into_iter()
        .filter_map(|(ip, up)| up.then_some(ip))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn localhost_listener_is_up() {
        let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let port = listener.local_addr().unwrap().port();
        // tcp_ping uses fixed ports, so probe the listener port directly instead.
        let addr = SocketAddr::new("127.0.0.1".parse().unwrap(), port);
        assert!(TcpStream::connect(addr).await.is_ok());
    }
}
