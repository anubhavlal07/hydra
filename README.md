# Hydra DNS

**Pool several free AdGuard DNS accounts behind one private resolver, and manage every device
and filtering rule from one dashboard.**

![Hydra DNS dashboard: pooled quota, adding a device with a QR code, the live query log, and one policy across every account](docs/demo.gif)

A free AdGuard DNS account gives you a monthly query allowance and a few device slots. Several
accounts would be plenty, but nothing spreads traffic across them, each dashboard only shows its
own slice, and every filter rule has to be typed into each account by hand.

Hydra sits in front of all of them. Your devices talk to Hydra over DoH, DoT or DoQ. Hydra
answers from its own cache where it can, forwards the rest to whichever account has the most
allowance left, and writes one filtering policy to every account.

## Features

- **Account pooling.** *n* free accounts give you *n* times the monthly allowance, balanced so
  they all run out on the same day.
- **DoH, DoT and DoQ** with one token per device, so every query is attributed to its device.
- **A cache that saves allowance,** with coalescing, prefetching and a snapshot that survives a
  restart.
- **It degrades instead of failing.** If every account is spent or unreachable, a fallback
  resolver keeps devices resolving and the dashboard says so.
- **Filtering:** one pooled policy, per-device rules, schedules, safe search, Hydra's own
  blocklists and app blocking by name.
- **A dashboard** that works on phone and desktop: QR setup, merged query logs, alerts, a weekly
  digest, audit log, backup and Prometheus metrics.

## Quick start

To try it on your own machine (Linux or macOS; see [Development](docs/getting-started/development.md)
for Windows and the dashboard):

```bash
git clone https://github.com/anubhavlal07/hydra.git && cd hydra
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env    # then add your AdGuard accounts, password and secrets
PYTHONPATH=src python -m hydra_dns.serve    # http://localhost:8080
```

To run it for your devices, follow [Setup](docs/getting-started/setup.md). You need a small Linux
server, a domain and two or more AdGuard DNS accounts with two-factor authentication off.

## Documentation

| Page | Covers |
|---|---|
| [Setup](docs/getting-started/setup.md) | Deploying your own, from accounts to the first device |
| [Devices](docs/guides/devices.md) | Connecting phones, computers and routers |
| [Operations](docs/guides/operations.md) | Day-to-day use, upgrading, troubleshooting |
| [Architecture](docs/explanation/architecture.md) | How it works and why |
| [Configuration](docs/reference/configuration.md) | Every environment variable |
| [HTTP API](docs/reference/api.md) | Every route |
| [Server runbook](deploy/README.md) | Running the server |

The [documentation index](docs/README.md) lists every page.

## Limitations

- AdGuard sees your server's IP, not your devices', so its per-client rules and per-device
  statistics do not apply. Hydra's own replace them.
- AdGuard accounts with two-factor authentication cannot be pooled.
- Run one instance: the cache, counters and rate limits live in memory.
- Using several free accounts is your decision. Read AdGuard DNS's terms of service and make sure
  your use complies with them.

## Security

To report a vulnerability, open a private security advisory on GitHub rather than a public issue.
The [security model](docs/explanation/security.md) describes what protects your devices and
accounts.

## Contributing

Issues and pull requests are welcome. Read [Development](docs/getting-started/development.md#contributing)
first.

## License

[MIT](LICENSE)
