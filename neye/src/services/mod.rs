//! Service fingerprinting: grab a banner, then match it against our own
//! signature set to recover product and version.

use std::net::IpAddr;
use std::sync::LazyLock;
use std::time::Duration;

use regex::Regex;
use serde::Serialize;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::TcpStream;
use tokio::time::timeout;

use crate::scan::ports::service_name;

static SSH_RE: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^SSH-([0-9.]+)-(\S+)").expect("valid ssh regex"));
static SERVER_RE: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?im)^server:\s*([^\r\n]+)").expect("valid server regex"));
static TITLE_RE: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?is)<title[^>]*>(.*?)</title>").expect("valid title regex"));

#[derive(Debug, Clone, Default, Serialize)]
pub struct ServiceInfo {
    pub name: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub product: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub version: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub banner: Option<String>,
}

pub async fn probe(stream: &mut TcpStream, ip: IpAddr, port: u16) -> ServiceInfo {
    let mut banner = read_banner(stream, 700).await;

    if banner.is_none() && is_http_like(port) {
        let request = format!(
            "GET / HTTP/1.0\r\nHost: {ip}\r\nUser-Agent: neye/{}\r\nConnection: close\r\n\r\n",
            env!("CARGO_PKG_VERSION")
        );
        if stream.write_all(request.as_bytes()).await.is_ok() {
            banner = read_banner(stream, 1500).await;
        }
    }

    if banner.is_none() && port == 6379 && stream.write_all(b"PING\r\n").await.is_ok() {
        banner = read_banner(stream, 700).await;
    }

    match banner {
        Some(text) => {
            let mut info = fingerprint(port, &text);
            info.banner = Some(truncate_clean(&text, 256));
            info
        }
        None => ServiceInfo {
            name: service_name(port).to_string(),
            ..Default::default()
        },
    }
}

async fn read_banner(stream: &mut TcpStream, ms: u64) -> Option<String> {
    let mut buf = [0u8; 1024];
    match timeout(Duration::from_millis(ms), stream.read(&mut buf)).await {
        Ok(Ok(n)) if n > 0 => Some(String::from_utf8_lossy(&buf[..n]).to_string()),
        _ => None,
    }
}

fn is_http_like(port: u16) -> bool {
    matches!(
        port,
        80 | 3000
            | 5000
            | 7001
            | 8000
            | 8008
            | 8080
            | 8081
            | 8082
            | 8088
            | 8090
            | 8888
            | 9000
            | 9090
            | 9200
            | 10000
    )
}

fn truncate_clean(text: &str, max: usize) -> String {
    let cleaned: String = text
        .chars()
        .map(|c| {
            if c.is_control() && c != '\n' && c != '\t' {
                '.'
            } else {
                c
            }
        })
        .take(max)
        .collect();
    cleaned.trim().to_string()
}

/// Match a banner against the signature set. Pure, so it is easy to test.
pub fn fingerprint(port: u16, banner: &str) -> ServiceInfo {
    let mut info = ServiceInfo {
        name: service_name(port).to_string(),
        ..Default::default()
    };
    let text = banner
        .trim_matches(|c: char| c == '\0' || c.is_whitespace())
        .to_string();
    if text.is_empty() {
        return info;
    }

    if let Some(caps) = SSH_RE.captures(&text) {
        info.name = "ssh".to_string();
        info.version = Some(caps[1].to_string());
        let software = caps[2].to_string();
        match software.split_once('_') {
            Some((product, version)) => {
                info.product = Some(product.to_string());
                info.version = Some(
                    version
                        .split_whitespace()
                        .next()
                        .unwrap_or(version)
                        .to_string(),
                );
            }
            None => info.product = Some(software),
        }
        return info;
    }

    if text.starts_with("HTTP/") {
        info.name = "http".to_string();
        if let Some(caps) = SERVER_RE.captures(&text) {
            let (product, version) = product_version(&caps[1]);
            info.product = product;
            info.version = version;
        }
        if let Some(caps) = TITLE_RE.captures(&text) {
            info.banner = Some(format!("title: {}", caps[1].trim()));
        }
        return info;
    }

    if text.starts_with("+PONG")
        || text.starts_with("-NOAUTH")
        || (port == 6379 && text.starts_with("-ERR"))
    {
        info.name = "redis".to_string();
        return info;
    }

    if text.starts_with("220") {
        let lower = text.to_ascii_lowercase();
        if lower.contains("ftp") {
            info.name = "ftp".to_string();
        } else if lower.contains("smtp") || lower.contains("esmtp") {
            info.name = "smtp".to_string();
        }
        let (product, version) = product_version(text.trim_start_matches("220").trim());
        if info.product.is_none() {
            info.product = product;
        }
        if info.version.is_none() {
            info.version = version;
        }
        return info;
    }

    if text.starts_with("+OK") {
        info.name = "pop3".to_string();
        return info;
    }

    if text.starts_with("* OK") {
        info.name = "imap".to_string();
        return info;
    }

    if text.to_ascii_lowercase().contains("mysql") {
        info.name = "mysql".to_string();
    }

    info
}

fn product_version(raw: &str) -> (Option<String>, Option<String>) {
    let raw = raw.trim();
    if raw.is_empty() {
        return (None, None);
    }
    if let Some((product, version)) = raw.split_once('/') {
        let version = version.split_whitespace().next().unwrap_or(version).trim();
        return (Some(product.trim().to_string()), Some(version.to_string()));
    }
    let mut parts = raw.split_whitespace();
    let product = parts.next().unwrap_or(raw).to_string();
    let rest = parts.collect::<Vec<_>>().join(" ");
    if rest.is_empty() {
        (Some(product), None)
    } else {
        (Some(product), Some(rest))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fingerprints_ssh() {
        let info = fingerprint(22, "SSH-2.0-OpenSSH_9.6p1 Ubuntu-3ubuntu13\r\n");
        assert_eq!(info.name, "ssh");
        assert_eq!(info.product.as_deref(), Some("OpenSSH"));
        assert_eq!(info.version.as_deref(), Some("9.6p1"));
    }

    #[test]
    fn fingerprints_http() {
        let banner = "HTTP/1.1 200 OK\r\nServer: nginx/1.24.0 (Ubuntu)\r\n\r\n<html><title>Welcome</title></html>";
        let info = fingerprint(80, banner);
        assert_eq!(info.name, "http");
        assert_eq!(info.product.as_deref(), Some("nginx"));
        assert_eq!(info.version.as_deref(), Some("1.24.0"));
        assert_eq!(info.banner.as_deref(), Some("title: Welcome"));
    }

    #[test]
    fn fingerprints_redis() {
        assert_eq!(fingerprint(6379, "+PONG\r\n").name, "redis");
        assert_eq!(
            fingerprint(6379, "-NOAUTH Authentication required.\r\n").name,
            "redis"
        );
    }

    #[test]
    fn fingerprints_ftp() {
        let info = fingerprint(21, "220 (vsFTPd 3.0.5)\r\n");
        assert_eq!(info.name, "ftp");
        assert_eq!(info.product.as_deref(), Some("(vsFTPd"));
        assert_eq!(info.version.as_deref(), Some("3.0.5)"));
    }

    #[test]
    fn falls_back_to_well_known_name() {
        let info = fingerprint(443, "some opaque bytes");
        assert_eq!(info.name, "https");
        assert!(info.product.is_none());
    }
}
