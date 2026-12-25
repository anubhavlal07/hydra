# Backup and data

Back up and restore Hydra DNS, undo policy changes, manage devices in bulk, export or delete rows, and renew the certificate without a restart.

Related: [Accounts](accounts.md), [Devices](devices.md), [Filtering](filtering.md), [Monitoring](monitoring.md), [API](../reference/api.md).

## Back up and restore

In **Tools**, use **Backup and restore**, or call the API with a signed-in session.

| Action | Call |
| --- | --- |
| Full backup, one JSON document | `GET /api/backup` |
| Without account credentials | `GET /api/backup?accounts=false` |
| Restore | `POST /api/restore` |

> **The default backup contains your AdGuard passwords.** That is the point of it, and it is no more sensitive than the env file on the host, but it leaves the host, so treat it the same way.

### What is in it

| Included | Not included |
| --- | --- |
| Devices: id, name, rules, safe search, block mode and address | Device tags and hourly budgets |
| Rewrites | Rule groups and schedules |
| Blocklists and app blocks | AdGuard policy and its history |
| Accounts (unless `accounts=false`) | Machine tokens and push subscriptions |

### What restore does

Restore is additive and idempotent.

- An existing device stays, and has its rules (if the backup has any) and policy written over it.
- Rewrites, blocklists and app blocks in the backup are written over matching ones.
- An account already in the pool (same username) is skipped, not duplicated.
- Account credentials are proved against AdGuard before being stored, as when added by hand, so a stale backup cannot fill the pool with logins that no longer work.
- Failures come back in `skipped` with the reason, without stopping the rest.

### Why accounts need this

Devices, rules and rewrites live in Postgres and survive a rebuild. Accounts deliberately do not: encrypting them next to the key that decrypts them protects nothing (see [Accounts](accounts.md)). They sit in a 0600 file in the systemd `StateDirectory`, mirrored nowhere, so a rebuilt host needs the backup or re-entry.

## Policy preview, history and undo

AdGuard's settings API replaces the whole object, so every write is read-modify-write. Showing that read is nearly free.

**Preview before writing.** Preview reads what the accounts hold now and shows which rules would be added and removed (`POST /api/policy/preview`, which also reports setting changes).

**Undo afterwards.** Accepted policy writes are recorded with the rules in force, the settings written, who and when. The last `HYDRA_POLICY_VERSIONS_KEPT` (50) are kept, in Postgres. Policy history, under Rules, diffs each against what is live. A version matching the current state says so and its **Restore** button is disabled.

| Action | Call |
| --- | --- |
| List versions | `GET /api/policy/versions` |
| Restore one | `POST /api/policy/versions/{id}/restore` |

Restoring is an ordinary policy write: same path, same cache clear, and recorded as a new version.

What a restore does to your rules:

- A change that did not touch rules still records the rules in force then, so restoring it brings those rules back.
- Older versions saved with an empty list by a settings-only change leave the current rules alone.
- A version where the rules were emptied on purpose empties them.
- A version with nothing to restore is refused with `400 nothing_to_do`.

## Manage devices in bulk

A fleet, not a list: devices carry **tags**. Filter to `kids`, select what you see, and apply a tag, rules or a device policy to all of it in one pass.

A bulk change (`POST /api/devices/bulk`) is one request that writes under a single lock and syncs the registry once. At fifty devices that is the difference between a pause and a stall. It covers at most `HYDRA_BULK_MAX_DEVICES` (50).

### Import and export devices

| Action | Call |
| --- | --- |
| Export CSV | `GET /api/devices/export` |
| Import CSV | `POST /api/devices/import` |

- Export columns: `id`, `name`, `tags`, `rules`, `safe_search`, `block_mode`, `block_address`.
- Import requires `name`, and reads `id`, `tags` and `rules` when present. The policy columns are ignored.
- An existing device keeps its id, and so its URL, and has non-empty tags and rules written over it. Running a file twice makes no duplicates.
- **Dry run** reports what would be added and what updated.
- One import covers at most `HYDRA_BULK_MAX_DEVICES` rows.

## Export query rows

Use the export links in **Tools**, or `GET /api/query-log/export`.

| Parameter | Values | Default |
| --- | --- | --- |
| `source` | `history` (Postgres), `live` (memory) | `history` |
| `format` | `ndjson`, `csv` | `ndjson` |
| `device`, `result`, `q` | filters; `result` is `blocked`, `allowed` or `error` | none |

`history` needs `HYDRA_METRICS_PERSIST` and the Postgres registry. Names hidden from the log are left out.

The export is streamed and paged, not assembled in memory, which on a 1 GB host would kill the resolver.

| Setting | Default |
| --- | --- |
| `HYDRA_EXPORT_PAGE_ROWS` | 250 (clamped 50-500) |
| `HYDRA_EXPORT_MAX_ROWS` | 20,000 |
| `HYDRA_HEAVY_CONCURRENCY` | 1, so one export runs at a time |

It yields to the event loop between pages, so DNS keeps being answered. Each export is [audited](monitoring.md#audit-trail).

## Retention

Stored query rows are limited two ways: a row cap (5,000) and age, `HYDRA_QUERY_RETENTION_DAYS` (30).

## Delete a device's history

```
DELETE /api/query-log?device=<id>
```

This is the request you get when someone leaves or asks to be forgotten. It needs a session, a device, and query history configured. It removes the device's stored rows and totals, its rows in the live buffer, and its [quiet-watch rhythm](monitoring.md#quiet-devices).

It does not clear the in-memory first-seen names, which last until restart, or the all-device domain totals.

## Renew the certificate without a restart

Nothing to do on a server set up by `deploy/install.sh`: the certbot deploy hook runs `systemctl reload hydra-dns`.

| Trigger | Behaviour |
| --- | --- |
| Watcher | Compares the certificate and key mtime and size every `HYDRA_DOT_CERT_POLL` seconds (300), so a renewal is picked up unprompted. |
| `systemctl reload hydra-dns` | Sends SIGHUP and forces the check at once. |

Keep `HYDRA_DOT_CERT_POLL` above 0: at 0 the watcher does not run, and SIGHUP does nothing.

Connections already up keep the certificate they negotiated with; later handshakes get the new one. Nothing is dropped, no port is rebound and no device notices. If the new file is unreadable or malformed, the old one keeps serving and the failure is counted and reported under `certificate_watch` on `/api/health`.

### How it works, and why

A restart on renewal would be a scheduled outage every sixty days, one the fallback cannot cover.

A live `ssl.SSLContext` can be handed a new chain. This covers DoT, HTTPS and DoQ (aioquic's `QuicConfiguration` takes the same `load_cert_chain` call). HTTPS is why the process starts through `python -m hydra_dns.serve` rather than `uvicorn` on the command line: owning the `uvicorn.Config` makes its TLS context reachable.
