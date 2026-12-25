# Hydra DNS documentation

Start with [Architecture](explanation/architecture.md) to understand it, or [Setup](getting-started/setup.md) to run it.

## Getting started

| Page | Covers |
|---|---|
| [Setup](getting-started/setup.md) | Requirements, server, DNS, dashboard, registry, monitors |
| [Development](getting-started/development.md) | Running locally, checks, tests, contributing |

## Guides

| Page | Covers |
|---|---|
| [Accounts](guides/accounts.md) | Adding, removing and disabling AdGuard accounts |
| [Devices](guides/devices.md) | Adding and connecting devices, QR setup, traffic counts |
| [Filtering](guides/filtering.md) | Per-device rules, pausing, schedules, safe search |
| [Blocklists](guides/blocklists.md) | Hydra's blocklists, cloaked trackers, app blocking |
| [Monitoring](guides/monitoring.md) | Warnings, alerts, digests, audit, tokens, metrics |
| [Backup and data](guides/backup-and-data.md) | Backup, restore, policy history, exports |
| [Operations](guides/operations.md) | Day-to-day use, upgrading, troubleshooting |

## Reference

| Page | Covers |
|---|---|
| [Configuration](reference/configuration.md) | Every environment variable |
| [HTTP API](reference/api.md) | Every route |
| [Server runbook](../deploy/README.md) | The installer, firewalls, state on disk |

## Explanation

| Page | Covers |
|---|---|
| [Architecture](explanation/architecture.md) | The problem, components, design rules, limitations |
| [Pooling](explanation/pooling.md) | Balancing accounts, running dry, device budgets |
| [DNS behaviour](explanation/dns-behaviour.md) | How a query is decided and answered |
| [Query analysis](explanation/query-analysis.md) | New names, query logs, cost on a small host |
| [Dashboard](explanation/dashboard.md) | Interface design and its tests |
| [Security](explanation/security.md) | Tokens, sessions, stored secrets, the service sandbox |
