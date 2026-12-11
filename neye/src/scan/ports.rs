//! Port lists and port-spec parsing (`22,80,8000-8100`).

use std::collections::BTreeSet;

use anyhow::{Result, anyhow, bail};

pub struct PortEntry {
    pub port: u16,
    pub service: &'static str,
}

/// Most commonly exposed TCP ports, roughly ordered by how often they show up.
pub const TOP_PORTS: &[PortEntry] = &[
    PortEntry {
        port: 80,
        service: "http",
    },
    PortEntry {
        port: 443,
        service: "https",
    },
    PortEntry {
        port: 22,
        service: "ssh",
    },
    PortEntry {
        port: 21,
        service: "ftp",
    },
    PortEntry {
        port: 25,
        service: "smtp",
    },
    PortEntry {
        port: 53,
        service: "dns",
    },
    PortEntry {
        port: 3389,
        service: "rdp",
    },
    PortEntry {
        port: 445,
        service: "microsoft-ds",
    },
    PortEntry {
        port: 139,
        service: "netbios-ssn",
    },
    PortEntry {
        port: 135,
        service: "msrpc",
    },
    PortEntry {
        port: 8080,
        service: "http-proxy",
    },
    PortEntry {
        port: 23,
        service: "telnet",
    },
    PortEntry {
        port: 110,
        service: "pop3",
    },
    PortEntry {
        port: 143,
        service: "imap",
    },
    PortEntry {
        port: 993,
        service: "imaps",
    },
    PortEntry {
        port: 995,
        service: "pop3s",
    },
    PortEntry {
        port: 587,
        service: "submission",
    },
    PortEntry {
        port: 465,
        service: "smtps",
    },
    PortEntry {
        port: 3306,
        service: "mysql",
    },
    PortEntry {
        port: 5432,
        service: "postgresql",
    },
    PortEntry {
        port: 6379,
        service: "redis",
    },
    PortEntry {
        port: 27017,
        service: "mongodb",
    },
    PortEntry {
        port: 9200,
        service: "elasticsearch",
    },
    PortEntry {
        port: 11211,
        service: "memcached",
    },
    PortEntry {
        port: 5900,
        service: "vnc",
    },
    PortEntry {
        port: 1433,
        service: "mssql",
    },
    PortEntry {
        port: 1521,
        service: "oracle",
    },
    PortEntry {
        port: 2375,
        service: "docker",
    },
    PortEntry {
        port: 5000,
        service: "upnp",
    },
    PortEntry {
        port: 8000,
        service: "http-alt",
    },
    PortEntry {
        port: 8443,
        service: "https-alt",
    },
    PortEntry {
        port: 8888,
        service: "http-alt",
    },
    PortEntry {
        port: 9000,
        service: "http-alt",
    },
    PortEntry {
        port: 9090,
        service: "http-alt",
    },
    PortEntry {
        port: 3000,
        service: "node",
    },
    PortEntry {
        port: 7001,
        service: "weblogic",
    },
    PortEntry {
        port: 8081,
        service: "http-alt",
    },
    PortEntry {
        port: 8088,
        service: "http-alt",
    },
    PortEntry {
        port: 8090,
        service: "http-alt",
    },
    PortEntry {
        port: 9443,
        service: "https-alt",
    },
    PortEntry {
        port: 10000,
        service: "webmin",
    },
    PortEntry {
        port: 50000,
        service: "sap",
    },
    PortEntry {
        port: 50070,
        service: "hadoop",
    },
    PortEntry {
        port: 5984,
        service: "couchdb",
    },
    PortEntry {
        port: 5672,
        service: "amqp",
    },
    PortEntry {
        port: 4369,
        service: "epmd",
    },
    PortEntry {
        port: 161,
        service: "snmp",
    },
    PortEntry {
        port: 162,
        service: "snmptrap",
    },
    PortEntry {
        port: 389,
        service: "ldap",
    },
    PortEntry {
        port: 636,
        service: "ldaps",
    },
    PortEntry {
        port: 3268,
        service: "ldap",
    },
    PortEntry {
        port: 88,
        service: "kerberos",
    },
    PortEntry {
        port: 464,
        service: "kpasswd",
    },
    PortEntry {
        port: 749,
        service: "kerberos",
    },
    PortEntry {
        port: 1080,
        service: "socks",
    },
    PortEntry {
        port: 1723,
        service: "pptp",
    },
    PortEntry {
        port: 2049,
        service: "nfs",
    },
    PortEntry {
        port: 111,
        service: "rpcbind",
    },
    PortEntry {
        port: 512,
        service: "exec",
    },
    PortEntry {
        port: 513,
        service: "login",
    },
    PortEntry {
        port: 514,
        service: "shell",
    },
    PortEntry {
        port: 873,
        service: "rsync",
    },
    PortEntry {
        port: 990,
        service: "ftps",
    },
    PortEntry {
        port: 2082,
        service: "cpanel",
    },
    PortEntry {
        port: 2083,
        service: "cpanel",
    },
    PortEntry {
        port: 2086,
        service: "whm",
    },
    PortEntry {
        port: 2087,
        service: "whm",
    },
    PortEntry {
        port: 2095,
        service: "webmail",
    },
    PortEntry {
        port: 2096,
        service: "webmail",
    },
    PortEntry {
        port: 3128,
        service: "squid",
    },
    PortEntry {
        port: 3690,
        service: "svn",
    },
    PortEntry {
        port: 5601,
        service: "kibana",
    },
    PortEntry {
        port: 6443,
        service: "kubernetes",
    },
    PortEntry {
        port: 10250,
        service: "kubelet",
    },
    PortEntry {
        port: 8500,
        service: "consul",
    },
    PortEntry {
        port: 8200,
        service: "vault",
    },
    PortEntry {
        port: 2181,
        service: "zookeeper",
    },
    PortEntry {
        port: 6667,
        service: "irc",
    },
    PortEntry {
        port: 6697,
        service: "ircs",
    },
    PortEntry {
        port: 5060,
        service: "sip",
    },
    PortEntry {
        port: 5061,
        service: "sips",
    },
    PortEntry {
        port: 554,
        service: "rtsp",
    },
    PortEntry {
        port: 631,
        service: "ipp",
    },
    PortEntry {
        port: 119,
        service: "nntp",
    },
    PortEntry {
        port: 515,
        service: "printer",
    },
    PortEntry {
        port: 548,
        service: "afp",
    },
    PortEntry {
        port: 860,
        service: "iscsi",
    },
    PortEntry {
        port: 989,
        service: "ftps-data",
    },
    PortEntry {
        port: 991,
        service: "msft-gc",
    },
    PortEntry {
        port: 1194,
        service: "openvpn",
    },
    PortEntry {
        port: 5353,
        service: "mdns",
    },
    PortEntry {
        port: 1900,
        service: "upnp",
    },
    PortEntry {
        port: 67,
        service: "dhcp",
    },
    PortEntry {
        port: 69,
        service: "tftp",
    },
    PortEntry {
        port: 123,
        service: "ntp",
    },
    PortEntry {
        port: 137,
        service: "netbios-ns",
    },
    PortEntry {
        port: 138,
        service: "netbios-dgm",
    },
    PortEntry {
        port: 500,
        service: "isakmp",
    },
    PortEntry {
        port: 4500,
        service: "ipsec-nat",
    },
    PortEntry {
        port: 5901,
        service: "vnc",
    },
];

pub fn top_ports(n: usize) -> Vec<u16> {
    TOP_PORTS
        .iter()
        .take(n.min(TOP_PORTS.len()))
        .map(|p| p.port)
        .collect()
}

pub fn service_name(port: u16) -> &'static str {
    TOP_PORTS
        .iter()
        .find(|p| p.port == port)
        .map(|p| p.service)
        .unwrap_or("unknown")
}

pub fn parse_port_spec(spec: &str) -> Result<Vec<u16>> {
    let mut set = BTreeSet::new();
    for part in spec.split(',') {
        let part = part.trim();
        if part.is_empty() {
            continue;
        }
        if let Some((start, end)) = part.split_once('-') {
            let start: u16 = start
                .trim()
                .parse()
                .map_err(|_| anyhow!("invalid port '{}'", start.trim()))?;
            let end: u16 = end
                .trim()
                .parse()
                .map_err(|_| anyhow!("invalid port '{}'", end.trim()))?;
            if start == 0 || end == 0 || start > end {
                bail!("invalid port range '{part}'");
            }
            for p in start..=end {
                set.insert(p);
            }
        } else {
            let p: u16 = part.parse().map_err(|_| anyhow!("invalid port '{part}'"))?;
            if p == 0 {
                bail!("invalid port 0");
            }
            set.insert(p);
        }
    }
    if set.is_empty() {
        bail!("no ports given");
    }
    Ok(set.into_iter().collect())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_port_list() {
        assert_eq!(parse_port_spec("80,22,443").unwrap(), vec![22, 80, 443]);
    }

    #[test]
    fn parses_port_ranges_and_dedupes() {
        assert_eq!(
            parse_port_spec("8000-8002,8001,80").unwrap(),
            vec![80, 8000, 8001, 8002]
        );
    }

    #[test]
    fn rejects_bad_ports() {
        assert!(parse_port_spec("0").is_err());
        assert!(parse_port_spec("90-80").is_err());
        assert!(parse_port_spec("abc").is_err());
        assert!(parse_port_spec("").is_err());
    }

    #[test]
    fn top_ports_are_unique() {
        let mut seen = std::collections::HashSet::new();
        for entry in TOP_PORTS {
            assert!(seen.insert(entry.port), "duplicate top port {}", entry.port);
        }
    }

    #[test]
    fn service_lookup() {
        assert_eq!(service_name(22), "ssh");
        assert_eq!(service_name(443), "https");
        assert_eq!(service_name(65000), "unknown");
    }
}
