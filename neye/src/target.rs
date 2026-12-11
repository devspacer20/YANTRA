//! Target parsing and expansion: IPs, CIDR blocks, ranges and hostnames.

use std::collections::HashSet;
use std::net::{IpAddr, Ipv4Addr, Ipv6Addr};

use anyhow::{Context, Result, bail};
use ipnet::IpNet;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum TargetSpec {
    Ip(IpAddr),
    Cidr(IpNet),
    Range(IpAddr, IpAddr),
    Hostname(String),
}

impl TargetSpec {
    pub fn parse(input: &str) -> Result<Self> {
        let s = input.trim();
        if s.is_empty() {
            bail!("empty target");
        }
        if let Ok(ip) = s.parse::<IpAddr>() {
            return Ok(Self::Ip(ip));
        }
        if let Ok(net) = s.parse::<IpNet>() {
            return Ok(Self::Cidr(net));
        }
        if let Some((left, right)) = s.split_once('-') {
            let start = left
                .trim()
                .parse::<IpAddr>()
                .with_context(|| format!("invalid range start in target '{s}'"))?;
            let end = match right.trim().parse::<IpAddr>() {
                Ok(ip) => ip,
                Err(_) => shorthand_end(start, right.trim())?,
            };
            if ip_to_u128(start) > ip_to_u128(end) {
                bail!("range start is after range end in target '{s}'");
            }
            return Ok(Self::Range(start, end));
        }
        if s.chars().any(char::is_whitespace) || s.contains('/') {
            bail!("invalid target '{s}'");
        }
        Ok(Self::Hostname(s.to_string()))
    }

    /// Whether an address belongs to this target spec (hostnames never match).
    pub fn contains(&self, ip: IpAddr) -> bool {
        match self {
            Self::Ip(target) => *target == ip,
            Self::Cidr(net) => net.contains(&ip),
            Self::Range(start, end) => {
                ip_to_u128(*start) <= ip_to_u128(ip) && ip_to_u128(ip) <= ip_to_u128(*end)
            }
            Self::Hostname(_) => false,
        }
    }
}

fn shorthand_end(start: IpAddr, right: &str) -> Result<IpAddr> {
    match start {
        IpAddr::V4(v4) => {
            let last: u8 = right
                .parse()
                .with_context(|| format!("invalid IPv4 range end '{right}'"))?;
            let o = v4.octets();
            Ok(IpAddr::V4(Ipv4Addr::new(o[0], o[1], o[2], last)))
        }
        IpAddr::V6(_) => bail!("IPv6 ranges need a full end address"),
    }
}

pub fn ip_to_u128(ip: IpAddr) -> u128 {
    match ip {
        IpAddr::V4(v4) => u128::from(u32::from(v4)),
        IpAddr::V6(v6) => u128::from(v6),
    }
}

/// Resolve hostnames and expand every spec into a deduplicated address list.
pub async fn expand(specs: &[TargetSpec], max_hosts: usize) -> Result<Vec<IpAddr>> {
    let mut hosts = Vec::new();
    let mut seen = HashSet::new();
    for spec in specs {
        match spec {
            TargetSpec::Hostname(name) => {
                let addrs = tokio::net::lookup_host((name.as_str(), 0))
                    .await
                    .with_context(|| format!("could not resolve hostname '{name}'"))?;
                for addr in addrs {
                    push_unique(&mut hosts, &mut seen, addr.ip(), max_hosts)?;
                }
            }
            _ => {
                for ip in expand_spec(spec, max_hosts)? {
                    push_unique(&mut hosts, &mut seen, ip, max_hosts)?;
                }
            }
        }
    }
    if hosts.is_empty() {
        bail!("no targets to scan");
    }
    Ok(hosts)
}

fn push_unique(
    hosts: &mut Vec<IpAddr>,
    seen: &mut HashSet<IpAddr>,
    ip: IpAddr,
    max_hosts: usize,
) -> Result<()> {
    if seen.insert(ip) {
        if hosts.len() >= max_hosts {
            bail!("target list exceeds --max-hosts ({max_hosts})");
        }
        hosts.push(ip);
    }
    Ok(())
}

fn expand_spec(spec: &TargetSpec, max_hosts: usize) -> Result<Vec<IpAddr>> {
    match spec {
        TargetSpec::Ip(ip) => Ok(vec![*ip]),
        TargetSpec::Range(start, end) => {
            let (lo, hi) = (ip_to_u128(*start), ip_to_u128(*end));
            let count = hi - lo + 1;
            if count > max_hosts as u128 {
                bail!(
                    "target range expands to {count} hosts (limit {max_hosts}); raise --max-hosts"
                );
            }
            let v4 = matches!(start, IpAddr::V4(_));
            let mut out = Vec::with_capacity(count as usize);
            for n in lo..=hi {
                out.push(if v4 {
                    IpAddr::V4(Ipv4Addr::from(n as u32))
                } else {
                    IpAddr::V6(Ipv6Addr::from(n))
                });
            }
            Ok(out)
        }
        TargetSpec::Cidr(net) => {
            let count: u128 = match net {
                IpNet::V4(v4) => {
                    let prefix = v4.prefix_len();
                    if prefix <= 30 {
                        (1u128 << (32 - prefix)) - 2
                    } else {
                        1u128 << (32 - prefix)
                    }
                }
                IpNet::V6(v6) => {
                    let prefix = v6.prefix_len();
                    if prefix < 128 {
                        1u128 << (128 - prefix)
                    } else {
                        1
                    }
                }
            };
            if count > max_hosts as u128 {
                bail!(
                    "target {net} expands to {count} hosts (limit {max_hosts}); raise --max-hosts"
                );
            }
            let mut out = Vec::with_capacity(count as usize);
            match net {
                IpNet::V4(v4) => {
                    let base = u32::from(v4.network());
                    let broadcast = u32::from(v4.broadcast());
                    if v4.prefix_len() <= 30 {
                        for n in (base + 1)..broadcast {
                            out.push(IpAddr::V4(Ipv4Addr::from(n)));
                        }
                    } else {
                        for n in base..=broadcast {
                            out.push(IpAddr::V4(Ipv4Addr::from(n)));
                        }
                    }
                }
                IpNet::V6(v6) => {
                    let base = u128::from(v6.network());
                    for i in 0..count {
                        out.push(IpAddr::V6(Ipv6Addr::from(base + i)));
                    }
                }
            }
            Ok(out)
        }
        TargetSpec::Hostname(_) => unreachable!("hostnames are resolved before expansion"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ip(s: &str) -> IpAddr {
        s.parse().unwrap()
    }

    #[test]
    fn parses_single_ip() {
        assert_eq!(
            TargetSpec::parse("192.168.1.10").unwrap(),
            TargetSpec::Ip(ip("192.168.1.10"))
        );
        assert_eq!(TargetSpec::parse("::1").unwrap(), TargetSpec::Ip(ip("::1")));
    }

    #[test]
    fn parses_cidr() {
        match TargetSpec::parse("10.0.0.0/24").unwrap() {
            TargetSpec::Cidr(net) => assert_eq!(net.to_string(), "10.0.0.0/24"),
            other => panic!("expected cidr, got {other:?}"),
        }
    }

    #[test]
    fn parses_range() {
        assert_eq!(
            TargetSpec::parse("10.0.0.1-10.0.0.5").unwrap(),
            TargetSpec::Range(ip("10.0.0.1"), ip("10.0.0.5"))
        );
        assert_eq!(
            TargetSpec::parse("10.0.0.1-5").unwrap(),
            TargetSpec::Range(ip("10.0.0.1"), ip("10.0.0.5"))
        );
    }

    #[test]
    fn rejects_bad_range() {
        assert!(TargetSpec::parse("10.0.0.5-10.0.0.1").is_err());
        assert!(TargetSpec::parse("10.0.0.1-999").is_err());
    }

    #[test]
    fn parses_hostname() {
        assert_eq!(
            TargetSpec::parse("example.com").unwrap(),
            TargetSpec::Hostname("example.com".to_string())
        );
    }

    #[tokio::test]
    async fn expands_cidr_without_network_or_broadcast() {
        let specs = [TargetSpec::parse("192.168.1.0/30").unwrap()];
        let hosts = expand(&specs, 100).await.unwrap();
        assert_eq!(hosts, vec![ip("192.168.1.1"), ip("192.168.1.2")]);
    }

    #[tokio::test]
    async fn expands_range_shorthand() {
        let specs = [TargetSpec::parse("10.0.0.1-3").unwrap()];
        let hosts = expand(&specs, 100).await.unwrap();
        assert_eq!(hosts, vec![ip("10.0.0.1"), ip("10.0.0.2"), ip("10.0.0.3")]);
    }

    #[tokio::test]
    async fn dedupes_and_respects_limit() {
        let specs = [
            TargetSpec::parse("10.0.0.1").unwrap(),
            TargetSpec::parse("10.0.0.0/30").unwrap(),
        ];
        let hosts = expand(&specs, 100).await.unwrap();
        assert_eq!(hosts, vec![ip("10.0.0.1"), ip("10.0.0.2")]);

        let specs = [TargetSpec::parse("10.0.0.0/24").unwrap()];
        assert!(expand(&specs, 10).await.is_err());
    }

    #[test]
    fn spec_contains() {
        let spec = TargetSpec::parse("10.0.0.0/24").unwrap();
        assert!(spec.contains(ip("10.0.0.77")));
        assert!(!spec.contains(ip("10.0.1.1")));
        let range = TargetSpec::parse("10.0.0.1-5").unwrap();
        assert!(range.contains(ip("10.0.0.3")));
        assert!(!range.contains(ip("10.0.0.6")));
    }
}
