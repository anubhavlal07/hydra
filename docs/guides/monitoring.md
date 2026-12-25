# Monitoring

Watch the resolver: dashboard warnings, alerts, digests, the audit trail, machine tokens and metrics.

Related: [Query analysis](../explanation/query-analysis.md), [Backup and data](backup-and-data.md), [Configuration](../reference/configuration.md), [API](../reference/api.md).

## Where warnings appear

Hydra turns things that will bite into "needs attention" reasons.

| Place | What it shows |
| --- | --- |
| **Status strip** (header, every section) | A count, with the reasons when opened. Fed by `/api/health`. |
| **Overview** "Needs attention" card | The reasons. |
| `GET /api/health` | The reasons under `attention`, for a signed-in session only. |
| `GET /api/status` | Only `state`: `nominal` or `attention`. No sign-in needed, for a keyword monitor. |
| `/metrics` | The number of reasons. |
| Alerts | The reasons, pushed to you. |

The strip exists because the page you are on when something breaks is usually not the page that would tell you.

The Overview card builds a shorter list than the others. It leaves out the hourly budget, stale registry, failing queries, failed sign-ins and silent listener reasons.

## Warning reasons

| Reason | Fires when | Setting (default) |
| --- | --- | --- |
| No account configured | There is no AdGuard account. No other reason is listed with it. | |
| Budget spent | A device has spent its hourly budget and is answered from cache only. | `HYDRA_DEVICE_HOURLY_BUDGET` (0, off) |
| No account can answer | The pool is spent, with or without a fallback resolver. | |
| Listener not listening | DoT or DoQ is enabled but not listening. | |
| [Quiet device](#quiet-devices) | A regular device has stopped querying. | `HYDRA_QUIET_HOURS` (8) |
| [Drifting account](#an-account-that-filters-differently) | An account filters differently. | `HYDRA_POLICY_CHECK_S` (900) |
| Cannot sign in | An enabled account cannot sign in to AdGuard. | |
| Allowance spent | Some, not all, accounts have spent the monthly allowance. | |
| Token renewal failing | A signed-in account fails to renew its token repeatedly. | `HYDRA_AUTH_WARN_FAILURES` (3) |
| Certificate | It expires within the window, or has expired. Checked only with DoT enabled. | `HYDRA_CERT_WARN_DAYS` (14) |
| Registry quiet | The device registry has been unreadable for over 15 minutes. Devices still resolve from the cached list, but your changes to them will not apply. | |
| Blocklist | An enabled list never loaded, is over three refresh intervals old, or has only a disk copy after failed fetches. | `HYDRA_BLOCKLIST_REFRESH` (86400) |
| Queries failing | At least 200 queries and a 10% failure rate, so one bad lookup on a quiet resolver stays quiet. This is losing name resolution, not being filtered. | |
| Failed sign-ins | 5 or more recent failed dashboard sign-ins, which matters more with one shared password. | |
| Allowance running short | Projected days of headroom are below the threshold. | `HYDRA_QUOTA_WARN_DAYS` (5) |

**Certificate expiry** is read straight from the PEM file, not from a handshake, because a handshake tells you nothing once the certificate has expired, which is when the number matters.

**The projection counts hours, not days.** Month-to-date use is divided by the time actually elapsed, and nothing is projected in the first hour of a month. Dividing by the day of the month read one hour of traffic on the 1st as a whole day, making the burn rate up to 24 times too low just after AdGuard's counter reset, when a misbehaving device is cheapest to catch.

## Quiet devices

Hydra only filters what reaches it. A phone with Private DNS switched off, an iPhone with its profile removed, or anything resolving around Hydra does not fail. It just stops asking, and nothing else would notice.

The reason reads "Pixel has stopped querying Hydra; its Private DNS or profile may be off".

| Term | Rule | Setting (default) |
| --- | --- | --- |
| Regular device | Queried in at least this many distinct hours of the 24 up to its latest query. A phone or TV reaches it; a laptop that sleeps overnight does not. | `HYDRA_QUIET_ESTABLISHED` (16, clamped 1-24) |
| Quiet | A regular device with nothing for this long. | `HYDRA_QUIET_HOURS` (8; 0 turns the watch off) |

So a laptop is never called quiet for being shut, and fifty queries in one minute are not a rhythm.

- On `/api/devices`, `quiet_since` is the time of the device's last query.
- The dashboard shows "Quiet for 7h" on the card, at the head of the phone row and at the top of the device screen.
- The reason text has no duration on purpose: the alert dispatcher treats changed text as a new reason.
- It alerts **once per episode** (webhook and Web Push), never repeated on `HYDRA_ALERT_REPEAT`. Recovery is sent when the device asks for anything again.
- A paused device is not watched, since pausing is a deliberate change. Nor is one no longer in the registry.
- Deleting a device or forgetting its history drops its rhythm, and rewrites the presence file immediately, so a crash cannot bring it back. A device re-added under the same id starts from nothing.
- The hot-path cost is stamping the last-query time and hour in memory, inside the lock the counters already take. No database read, no upstream query.
- At most 500 devices are tracked.

### Keeping the rhythm across restarts

Set `HYDRA_PRESENCE_FILE`. The service unit in `deploy/` sets it to `/var/lib/hydra-dns/presence.json`.

Hours and last query are written every five minutes and on shutdown, and read back before any listener opens. The write is a temporary file renamed over the old one, mode 0600, from a background task off the DNS path. Nothing goes to Postgres. The last-seen time in `hydra.metrics` is not enough: it says when a device last asked, not whether it asks every hour.

On restore the watch is settled at once. A regular device whose silence already covered `HYDRA_QUIET_HOURS` is quiet immediately, and one switched off just before a deploy is caught a window after its last query, not after the boot.

**Downtime is not silence.** No device can reach a resolver that is down, so every last query and hour is moved forward by the time between the file's `saved_at` and the boot.

- A phone that last asked two hours before a three-hour outage, with an 8-hour window, is called quiet six hours after the restart, not five hours early.
- After a crash the gap is measured from the last save, so up to five minutes of uptime are also forgiven, erring towards fewer alarms.
- The shift only affects the decision. `quiet_since` and "Last query at" show the real time, downtime included. A device can be called quiet later than `quiet_since` suggests, never earlier.

**Grace window.** If nothing can be restored, the watch starts empty and calls nothing quiet until the process has been up for `HYDRA_QUIET_HOURS`. That happens when the setting is unset, there is no file, it cannot be read or parsed, its version is unknown, or it was saved more than 24 hours plus `HYDRA_QUIET_HOURS` ago (which says little about today and usually means a rebuilt or restored host). None of these stops the resolver starting.

`/api/health` carries the state under `quiet`, including `restored`, `restored_gap_s`, `settles_at` and `file.load_error`. Unreadable rows are skipped, and at most the 500 most recently seen devices are restored.

## An account that filters differently

Each query lands on one account, so an account with different filtering lets through what the others would block, on its share of traffic.

The reason reads "echo filters differently from the other accounts (filter lists, user rules); ads can get through on its share of queries". With no majority (two accounts that disagree, say) it reads "the accounts filter differently from each other (…)".

- Only accounts taking traffic are compared; the odd one out differs from what a majority holds.
- Checked every `HYDRA_POLICY_CHECK_S` seconds (default 900; 0 turns it off) and after a policy write from Hydra.
- Appears on every surface above, alerts once per episode, and sends recovery when the accounts agree.
- Disabling the account clears it at once.
- An account that cannot be read keeps its last finding rather than being taken as fixed.
- `/api/health` carries `policy_drift`: when it last checked, which accounts it compared and what differs.

## Dismiss the card for today

Press **Dismiss for today** on the Overview's "Needs attention" card. A reason you already know about, such as a scheduled certificate renewal, otherwise tops every visit.

- The dismissal is the resolver's, not the browser's, so laptop and phone agree. `POST /api/attention/dismiss` records the day in `HYDRA_TIMEZONE`, and `/api/overview` reports `attention_dismissed_until` (next local midnight).
- It hides the whole card, not individual reasons, because reasons carry live figures that would never match the next poll.
- Only the card is affected. `/api/status`, `/api/health`, the header strip, alerts and Web Push still see every reason. Setup warnings and the fallback notice cannot be dismissed.
- It is held in memory, so a restart brings the card back: better told again than silenced longer than asked.

## Alerts

`/api/status` only answers when asked. Alerts make the reasons come to you.

### Turn them on

| Channel | Needs |
| --- | --- |
| Webhook (JSON POST) | `HYDRA_ALERT_WEBHOOK` |
| Web Push to the dashboard | `HYDRA_VAPID_PUBLIC_KEY`, `HYDRA_VAPID_PRIVATE_KEY`, the Postgres registry, and a subscribed device |

Test with **Send a test** in Tools (`POST /api/alerts/test`, webhook only) or `POST /api/push/test`.

| Setting | Default | Meaning |
| --- | --- | --- |
| `HYDRA_ALERT_EVERY` | 600 s (minimum 60) | How often reasons are checked. |
| `HYDRA_ALERT_REPEAT` | 21600 s, six hours (minimum 60) | How long a reason stands before it is sent again. |
| `HYDRA_ALERT_TIMEOUT` | 8 s | Delivery timeout. |
| `HYDRA_VAPID_SUBJECT` | `mailto:admin@example.com` | Contact in the VAPID signature. The installer sets it to `mailto:<HYDRA_ADMIN_EMAIL>`. |

The webhook body has `service`, `instance`, `event` (`attention`, `resolved` or `test`), `at`, `reasons` (what this message is about), `active` and `attention`.

### Behaviour

- **Deduplicated**, which is what makes it usable. A reason fires when it opens, once when it resolves, and in between only after `HYDRA_ALERT_REPEAT`. A certificate expiring in ten days should not send 1,440 identical messages before it expires in nine.
- A webhook that refuses or cannot be reached is counted and reported, not retried in a loop. On a host this small a retry storm is worse than a late alert.
- **Unclean restart.** After a crash, an OOM kill or a host reboot, a Web Push (not the webhook) is sent. `systemctl restart` writes a clean marker, so an ordinary deploy says nothing. The marker lives beside `HYDRA_CACHE_FILE`, `HYDRA_DEVICE_CACHE` or `HYDRA_ACCOUNTS_FILE`, so one of them must be set.

### Why Web Push

The dashboard is already an installable PWA with a service worker, so the resolver pushes to it directly, with no alerting service or account.

Each message is signed with the resolver's VAPID key and encrypted to the subscribing device's key, so Google's, Mozilla's or Apple's push service sees only ciphertext. It leaves from your server, not your home network, so it arrives even when the broken thing is DNS at home. The encryption is RFC 8291 on `cryptography`, which `aioquic` already pulls in, so it adds no dependency to a deliberately short requirements file.

A subscription reported as gone is dropped at once. One with 5 failures is skipped. At most 20 devices can subscribe.

## Weekly digest

Alerts only speak when something is wrong, so a silent fortnight says nothing about whether the pool is holding. The digest is the other half.

### Turn it on

1. Set up Web Push and subscribe a device.
2. Set `HYDRA_DIGEST=true`.
3. Press **Send one now** (`POST /api/alerts/digest`) to check delivery without waiting.

Without a subscribed device the digest goes nowhere, and Tools says so rather than reporting success.

| Setting | Default |
| --- | --- |
| `HYDRA_DIGEST` | `false` |
| `HYDRA_DIGEST_DAY` | `Mon` |
| `HYDRA_DIGEST_HOUR` | 9, in `HYDRA_TIMEZONE` |
| `HYDRA_DIGEST_DEVICES` | 10 (clamped 1-50) |

### What it says

- Queries, share blocked, share answered from cache.
- The busiest device, ranked by its total queries rather than this window's.
- Names seen for the first time, and how many look machine-generated.
- Pooled allowance left and days of headroom.
- The three devices with the most new names, and a link to the report.

It counts by remembering the counters when it last spoke and subtracting: nothing is queried and no history accumulates. A restart resets the mark, so the next digest covers less than a week and states the span it measured. **Send one now** also resets the mark.

### Per-device report

For the busiest `HYDRA_DIGEST_DEVICES` devices since the last digest, ranked by queries in that window: up to 10 new names and up to 10 most-blocked names, each with the layer that blocks it. Every name opens the domain sheet.

On a desktop it is the **Devices this week** card on Tools. On a phone it is **Weekly digest** under More, also reached from the digest's own group.

| Layer shown | Meaning |
| --- | --- |
| `blocklist <name>` | A Hydra blocklist. |
| `device rule` | The device's own rules. |
| `schedule <name>` | A scheduled rule group. |
| `rebind guard` | The answer pointed a public name at a private address. |
| CNAME uncloaking | A CNAME target is on a Hydra blocklist or app block. |
| AdGuard | No Hydra layer claims it. |

A name a Hydra layer now allows says so instead.

The report uses only what the process already holds:

- New names come from the first-seen memory, filtered to the window and past each device's warm-up, so they match the New log.
- Blocked names come from a per-device tally of at most 200 names, trimmed to the top 100 when full, and reset when the digest is sent.
- The layer comes from the same in-memory `decide()` call the domain sheet uses, so it is the layer deciding **now**: a removed list no longer takes credit. The rebind guard and CNAME uncloaking judge the answer, which `decide()` runs before, so the tally remembers which names they refused. They apply unless a Hydra layer blocks the name outright now.
- No AdGuard API is called and nothing is resolved, so reading costs no quota.
- Names hidden from the log stay out.

The push carries only the summary. A Web Push message is capped at about 4 KB once encrypted, so the payload is fitted to 3,000 bytes by dropping trailing lines rather than failing to send. `GET /api/digest/devices` returns the full report; it needs a session or a `read` token and never answers `304`, because it moves with traffic.

## Audit trail

See who changed what, in the **Audit** section.

Each entry records the action, target, source address, outcome, status and the request id that ties it to the log line.

- **Recorded:** requests that change something, applied or refused. Also sign-in, sign-out, lookups, `GET /api/backup` and `GET /api/query-log/export`, because a trail that cannot say when the passwords were downloaded is not worth keeping.
- **Not recorded:** other reads, `/api/policy/preview`, `/dns-query`, and requests rejected with 400, 404, 405 or 422 (except the always-recorded actions above).
- It is middleware, not a call in each handler, so a route added later is audited automatically. It runs after the response, so it records the status: a refused change is as interesting as an applied one, and a failed sign-in more so than a successful one.
- `/dns-query` is excluded by a prefix check first, so the hot path pays nothing.
- **Redacted on the way in:** anything keyed `password`, `secret`, `token`, `accounts` or `authorization`, so a leaked trail is not a leaked credential.

| Mode | Storage |
| --- | --- |
| Default | Last 250 changes in memory, about 120 KB, lost on restart. |
| `HYDRA_AUDIT_PERSIST=true` | Also written to Postgres every `HYDRA_AUDIT_FLUSH` seconds (120), kept for `HYDRA_AUDIT_RETENTION_DAYS` (365). |

The dashboard says which you are looking at. The API is `GET /api/audit?source=live|history`, filtered by `actor`, `action`, `outcome` (`ok`, `denied`, `failed`) and `q`.

**The actor is not a person yet.** Everyone signed in is `dashboard`, because there is one shared password. Token reads show as `token:<name>` and unauthenticated requests as `anonymous`. The column, schema and UI are ready for real identities without a migration, but today the trail says what, when and from where, not who.

## Machine tokens

Give a monitor a token, not the password that can delete every device.

1. Open **Tools**, then machine tokens. This needs the Postgres registry.
2. Name it and choose a scope.
3. Copy the secret. It is shown once; only a SHA-256 hash is stored.

| Scope | Reaches |
| --- | --- |
| `metrics` | `/metrics` only. |
| `read` | `/metrics` and the read-only dashboard API. |

Send it as `Authorization: Bearer <token>`. At most 25 tokens, names up to 60 characters. Routes: `GET`/`POST /api/tokens`, `DELETE /api/tokens/{id}`.

**Read-only by structure.** Reading needs a session or a token; every changing route needs a session as well. A `read` token on a write gets a 403 that says so, not a 401 that suggests trying harder.

Verification compares hashes against an in-memory list refreshed every `HYDRA_STORE_REFRESH` seconds (300), so a scrape touches no database. Last-used is recorded at most once every five minutes per token.

## Metrics scrape

Point Prometheus at `/metrics` with a `metrics` token.

| Setting | Default | Meaning |
| --- | --- | --- |
| `HYDRA_METRICS_ENDPOINT` | `true` | `false` makes `/metrics` answer 404. |
| `HYDRA_METRICS_CACHE` | 30 s | How long a render is reused. |
| `HYDRA_METRICS_TOP_DEVICES` | 20 | Devices that get their own series. |

It exports queries, cache hits and stale hits, block rate, latency percentiles, per-account quota and availability, pool and fallback state, prefetch, budget, coalescing, quota saved this month by cause, registry sync age, blocklist and app block figures, and the number of attention reasons.

`hydra_account_requests_used` and `hydra_account_requests_limit` come from AdGuard's limits endpoint. An account whose limits are not yet read has no sample, not a 0, which would read as nothing spent.

Two constraints shape it:

- **Cardinality is capped.** The busiest 20 devices get a series; `hydra_devices_seen` counts all devices with traffic. There is no per-domain series: domains are unbounded and would kill your Prometheus.
- **Scrapes are cheap.** A render is about 4 KB in under 2 ms, cached for 30 seconds, and a cached scrape costs 7 µs. On a shared eighth of a core that difference is the whole argument.

`tests/test_footprint.py` asserts that the render does not grow with device count, has no domain label, and is served from cache on repeats.
