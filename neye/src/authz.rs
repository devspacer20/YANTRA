//! Authorization gates. Neye refuses to send traffic unless the operator
//! confirms they own or are allowed to test the targets, and optionally
//! enforces an engagement scope file.

use std::fs;
use std::net::IpAddr;

use anyhow::{Result, bail};
use ipnet::{IpNet, Ipv4Net, Ipv6Net};

use crate::config;

#[derive(Debug, Clone, Default)]
pub struct Authorization {
    pub authorized: bool,
    pub scope: Vec<IpNet>,
}

impl Authorization {
    pub fn from_flags(authorized: bool) -> Self {
        Self {
            authorized,
            scope: load_scope(),
        }
    }

    pub fn check(&self, targets: &[IpAddr]) -> Result<()> {
        if !self.authorized {
            bail!(
                "refusing to scan: pass --authorized to confirm you own or have \
                 permission to test these targets"
            );
        }
        if self.scope.is_empty() {
            return Ok(());
        }
        let outside: Vec<IpAddr> = targets
            .iter()
            .copied()
            .filter(|ip| !self.scope.iter().any(|net| net.contains(ip)))
            .collect();
        if !outside.is_empty() {
            let sample = outside
                .iter()
                .take(5)
                .map(|ip| ip.to_string())
                .collect::<Vec<_>>()
                .join(", ");
            bail!(
                "{} target(s) outside the authorized scope in {} (e.g. {sample})",
                outside.len(),
                config::scope_file().display()
            );
        }
        Ok(())
    }
}

/// Read allowed networks from the scope file, one CIDR/IP per line, `#` comments.
pub fn load_scope() -> Vec<IpNet> {
    let Ok(text) = fs::read_to_string(config::scope_file()) else {
        return Vec::new();
    };
    let mut nets = Vec::new();
    for line in text.lines() {
        let line = line.split('#').next().unwrap_or("").trim();
        if line.is_empty() {
            continue;
        }
        if let Ok(net) = line.parse::<IpNet>() {
            nets.push(net);
        } else if let Ok(ip) = line.parse::<IpAddr>() {
            match ip {
                IpAddr::V4(v4) => nets.push(IpNet::V4(Ipv4Net::new(v4, 32).expect("valid prefix"))),
                IpAddr::V6(v6) => {
                    nets.push(IpNet::V6(Ipv6Net::new(v6, 128).expect("valid prefix")))
                }
            }
        }
    }
    nets
}

#[cfg(test)]
mod tests {
    use super::*;

    fn scope(cidr: &str) -> IpNet {
        cidr.parse().unwrap()
    }

    fn ip(s: &str) -> IpAddr {
        s.parse().unwrap()
    }

    #[test]
    fn requires_authorization_flag() {
        let auth = Authorization::default();
        assert!(auth.check(&[ip("127.0.0.1")]).is_err());
    }

    #[test]
    fn accepts_when_authorized_without_scope() {
        let auth = Authorization {
            authorized: true,
            scope: vec![],
        };
        assert!(auth.check(&[ip("127.0.0.1")]).is_ok());
    }

    #[test]
    fn enforces_scope() {
        let auth = Authorization {
            authorized: true,
            scope: vec![scope("10.0.0.0/8")],
        };
        assert!(auth.check(&[ip("10.1.2.3")]).is_ok());
        assert!(auth.check(&[ip("192.168.1.1")]).is_err());
        assert!(auth.check(&[ip("10.1.2.3"), ip("192.168.1.1")]).is_err());
    }
}
