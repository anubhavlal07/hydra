# Architecture

What Hydra is for, how the parts fit, and the decisions behind them.

## The problem

A free AdGuard DNS account gives a monthly request allowance and a handful of device slots. One account runs out. Several would be plenty, except that:

- nothing spreads traffic across them,
- each account's dashboard shows only its own slice,
- a device lives inside exactly one account,
- every filter rule has to be typed into every account by hand.

Hydra inverts that. Each AdGuard account contributes one DNS server and one device, created and owned by Hydra, and does nothing else. Real devices live in Hydra's registry. One filtering policy is written to every account. Each query goes to whichever account has the most allowance left.

## Components

```
   your devices                    your server                         AdGuard
┌──────────────┐              ┌────────────────────────┐        ┌──────────────────┐
│ Android      │── DoT 853 ──▶│  DoT / DoQ (SNI)       │        │ account A  300k  │
│ laptop       │── DoH 443 ──▶│  DoH endpoint          │  DoH   │ account B  300k  │
│ iPhone       │              │      ↓ one resolver    │───────▶│ account C  300k  │
│ router       │              │  answer cache          │weighted│ account D  300k  │
└──────────────┘              │  quota-weighted pool   │by quota└──────────────────┘
                              │  per-device metrics    │                  │
┌──────────────┐◀── cookie ───│  dashboard API         │◀─────────────────┘ quota, stats,
│ dashboard    │     auth     └────────────────────────┘            OAuth2  query log,
│ (static site)│                    │           │                          filtering policy
└──────────────┘                    ▼           ▼
                    Postgres: devices     fallback resolver
                    + metrics             (only when every account is spent)
```

| Host | Runs | Why |
|---|---|---|
| A Linux server | The resolver: DoT on 853/tcp, DoQ on 853/udp, DoH on 443, the dashboard API | It can accept a raw TLS connection, which is the whole of DoT. It must never sleep. |
| Any static host | The dashboard, a static export | No server side; every byte it shows comes from the API at runtime. |
| Supabase (optional) | The device registry and persisted metrics | Durable, and deliberately off the DNS path. |

Many application platforms cannot serve DoT: they terminate TLS at their own edge and hand the process a single HTTP port, so nothing can answer on 853. A plan that stops an idle instance is also unsuitable, because during a cold start every device loses name resolution.

**Set a secondary resolver on every device anyway.** A certificate renewal is an in-place reload, but a deploy, a reboot or the host being down still interrupts service. In those cases Hydra answers SERVFAIL rather than dropping the connection, so a client falls through. `dns.adguard-dns.com` is the natural choice: same filtering, without the pooled quota.

## Three addresses, one identity

Every device has one token, derived from `HYDRA_RESOLVER_SECRET`, which appears in all three addresses, deliberately the shape AdGuard uses:

```
DoH   https://api.dns.example.com/dns-query/<token>     browsers, Apple, apps
DoT   <token>.dot.example.com                           Android Private DNS, routers
DoQ   quic://<token>.dot.example.com                    AdGuard's own clients, 853/udp
```

All three end at Hydra, so they are pooled across every account, share one answer cache, appear per device in the query log, and are revoked together when the device is deleted. Per-platform instructions are in [Devices](../guides/devices.md#connect-a-device).

**Why a token and not a friendly name.** The DoT hostname is the credential, because TLS offers only SNI to carry identity. A wildcard certificate publishes its base domain in certificate-transparency logs, so `phone.dot.example.com` would be one guess from an open resolver spending your allowance. The token is 80 bits of base32, which is both a legal DNS label and a legal URL path segment.

### DoQ

- DNS over TLS runs over TCP, so one lost packet stalls every query behind it, which is what happens to a phone moving between cells. QUIC gives each query its own stream, so a loss costs only that query.
- RFC 9250 carries identity in SNI like DoT, so the token, the wildcard certificate and `token_from_sni` are shared unchanged.
- It listens on **853/udp**, which needs its own UDP rule in both firewalls. `install.sh` adds the host one.
- aioquic exposes no SNI hook, so the listener wraps its private `_server_handle_hello` to read the server name. The wrapper takes only the first buffer and passes everything else through: aioquic 1.7 added a parameter, and a wrapper that spelled out the old four broke every DoQ handshake when CI installed the new release.

## What it buys you

| Benefit | How |
|---|---|
| Pooled allowance | *n* accounts give *n* times the monthly allowance. Selection is smooth weighted round-robin over remaining quota, so no account runs dry while another sits unused. See [Pooling](pooling.md). |
| One filtering policy | Rules, AdGuard blocklists, safe browsing and parental control are written to every account. This is [a correctness requirement](pooling.md). |
| Caching | A cache hit never reaches AdGuard and never counts against any allowance. The rate depends on traffic mix and uptime, so read it on the dashboard. |

### The cache survives a restart

Starting cold threw away the one thing whose job is not spending allowance, including the valuable blocked entries at their 30-minute floor.

- `HYDRA_CACHE_FILE` is written on a timer and on shutdown, and read back at startup.
- Expiry is stored as time remaining, so an entry keeps ageing while the process is down. Anything that expired is dropped on load.
- A host with no usable snapshot warms the top `HYDRA_CACHE_WARM` domains from persisted counts, only if the cache really came up cold.

### Identical queries are asked once

Two devices missing the same name in the same second used to cost two upstream requests. The second now waits for the first and gets the same answer with its own message id. This matters most in the miss storm after a restart, and when several devices open the same sites together.

### Blocked answers are held long and advertised short

| Setting | Default | Meaning |
|---|---|---|
| `HYDRA_CACHE_BLOCKED_MIN_TTL` | 30 minutes | How long Hydra answers without asking AdGuard again |
| `HYDRA_CACHE_MIN_TTL` | 30 seconds | The TTL handed to the device |

- Blocked domains are the most repeated traffic, because apps retry hard. 36.8% of measured traffic was blocked, and five domains accounted for ~570 queries of which ~530 were blocked. Holding the answer means retries cost nothing upstream, and a `0.0.0.0` answer cannot go stale.
- Advertising 30 seconds keeps the device asking, which is what makes unblocking fast. If the device cached the block for 30 minutes, Block/Allow could not take effect until it expired: Hydra can clear its own cache, never the phone's.

The short floor stays on ordinary answers because it protects DNS-based failover.

## Design rules

### Never fail a query

- **A failure becomes a DNS answer**, never a 500 or a dropped connection. A client that gets either has no path to its secondary. An upstream outage is answered from an expired cache entry if there is one, otherwise by the fallback; only total failure becomes SERVFAIL.
- **A query never fails while any account can answer it.** Selection returns a preference order; unhealthy accounts are demoted, not dropped.
- **Self-healing is verified.** If the pool is empty for 60s the manager discards every token, backoff and discovered URL and rediscovers. Drilled by blocking AdGuard at the firewall: 0/4 accounts, recovered 11s after reachability returned, no restart.
- **Nothing authenticates before the port is bound.** Discovery, token renewal and quota refreshes run in background tasks; the hot path needs only a cached DoH URL. A certificate problem costs DoT and leaves DoH running.

### Answers stay honest

- **A stale answer is labelled.** `stale (upstream)` and `stale (budget)` are distinct from a cache hit in the log and counted separately.
- **`blocked` in Hydra's log is a heuristic and labelled as one.** DNS has no blocked flag. AdGuard's log is authoritative.
- **Two sources of truth, both shown.** Hydra sees every query including cache hits and knows which device asked. AdGuard is durable and authoritative about filtering but never sees cache hits.
- **Cached answers have TTLs rewritten on the way out**, or every downstream cache would hold a record for its full lifetime starting now.

### Protocol details

- **The coalescer is keyed on the cache key, not the name.** The DO bit is part of it, so a query wanting DNSSEC records is never answered from one that did not ask.
- **DoT answers out of order on purpose.** Android pipelines A and AAAA; DNS matches by message id.
- **`x-hydra-upstream` is transliterated.** It repeats the query log's label, but HTTP header values are latin-1 and labels such as `device rule → 0.0.0.0` carry an arrow. Sending it raw raised inside the response and turned a good DNS answer into a 500.
- **The process owns its TLS.** Starting through `hydra_dns.serve` instead of passing the certificate to `uvicorn` makes the HTTPS context reachable, so a renewal is a reload, not a restart.

### Firewalls

A cloud provider's firewall is separate from the host firewall, and a service healthy locally is invisible from the internet until both allow the port. See the [server runbook](../../deploy/README.md#firewalls-there-are-two).

## Limitations

- Hydra forwards **from your server**. AdGuard sees the server's IP, not your devices', so AdGuard-side per-client rules (`$client=…`) and AdGuard's own per-device statistics do not apply. Hydra's per-device rules and statistics replace them.
- AdGuard accounts with two-factor authentication cannot be pooled.
- One instance holds the cache, counters and rate limits in memory. Running two instances gives you two of everything.
- A restart is a short DNS outage, because the process is the resolver.
- Using several free accounts is your decision. Read AdGuard DNS's terms of service and make sure your use complies with them.

## Small-host budget

Hydra is sized to run on a very small VPS (an eighth of a core, 1 GB), such as an Oracle Cloud Always Free micro instance. See [Query analysis](query-analysis.md) for what each feature costs there, and the [server runbook](../../deploy/README.md#running-on-a-1-gb-host) for the swap and systemd limits.

Interface decisions are in [Dashboard](dashboard.md).
