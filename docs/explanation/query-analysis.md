# Query analysis

How Hydra DNS records queries, spots new and machine-generated names, and keeps the dashboard cheap to poll on a small host.

Related: [Monitoring](../guides/monitoring.md), [Backup and data](../guides/backup-and-data.md), [Dashboard](dashboard.md).

## The query logs

The dashboard's log has four tabs: three logs of queries, and **New**.

| Tab | What it holds | What it cannot show |
| --- | --- | --- |
| **Live** | The last 600 queries, held in memory. | Older queries. Without `HYDRA_METRICS_PERSIST` it dies with the process; with it, the buffer is refilled from Postgres at startup. |
| **History** | The same rows read back from Postgres, where the metrics flush writes them. Survives restarts, and is the one that can say what a device was doing yesterday. | Anything, unless `HYDRA_METRICS_PERSIST` and the Postgres registry are configured. Rows are limited by a row cap and by [retention](../guides/backup-and-data.md#retention). |
| **AdGuard** | What the accounts themselves recorded. | Everything answered from cache, and everything a device rule or a Hydra blocklist blocked. |
| **New** | Names a device had never asked for before. | See below. |

The first three take a domain search. Live and History filter server-side across everything they hold, not only the page on screen.

## New: names a device had never asked for

New holds only the moment a device asked for a name for the first time. That answers most of the interesting questions: a TV talking to somewhere new, a laptop that picked something up, a phone contacting an address it did not use last week.

- **Per device**, because "new" only means something against what that device asked before.
- **Names Hydra answered itself are left out**: `local zone`, `rewrite`, `device rule` and `designated` answers. They are not discoveries, and would bury the real ones under every `.local` name on the network.
- **Hydra blocklist answers are noted.** A device that has just started calling a tracker is what New exists to show.
- **NXDOMAIN answers from upstream are noted**, for the reason under [NXDOMAIN](#an-nxdomain-is-still-a-discovery).
- **A device is watched quietly for its first hour** (`HYDRA_FIRST_SEEN_WARMUP`, 3600 s). Everything is new to a resolver that has just started, so the warm-up only populates.

### Limits

| Limit | Default | Setting |
| --- | --- | --- |
| Feature on | yes | `HYDRA_FIRST_SEEN` |
| Names remembered per device | 2000 | `HYDRA_FIRST_SEEN_MAX` |
| Devices remembered | 20 | `HYDRA_METRICS_TOP_DEVICES` |
| Recent discoveries listed | 100 | none |

The least recently used name or device is evicted, so memory has a ceiling and does not grow with uptime: about 5 MB at the very top, on a box with 1 GB. The memory is not saved, so a restart starts it again. The cost per query is a dictionary lookup, on the same lock the counters already take.

The count also appears in the [weekly digest](../guides/monitoring.md#weekly-digest).

### Paging

New pages at 25, like the other logs. The dashboard fetches up to 100 names and pages through them without further requests, so a device that has just met sixty things reads as three short pages. Changing the device or the suspicion filter returns to the first page.

## Machine-generated names

Most new names are ordinary: an app update, a CDN edge, a site someone opened. The ones worth stopping for are names a person would never type, such as `xjw4k2qzp9v.com` or `a1b2c3d4e5f6g7h8.top`. That is what malware that generates its rendezvous names (a DGA) looks like from a resolver.

Every New row carries a **suspicion score** from 0 to 100 with short reasons. A row at or above `HYDRA_SUSPICIOUS_SCORE` (default 50, clamped to 1-100) is marked **suspicious**.

The score is a handful of string checks, run once, when a name is recorded as new. It asks nothing of the network, spends no upstream query and reads no list. A name the device asked for before, or one seen during the warm-up, is never scored for New.

| Reason | Points | Meaning |
| --- | --- | --- |
| `entropy` | 40 | At least 8 characters with 3 or more bits of entropy per character, and either under 25% of letters are vowels or the label switches between letters and digits at least three times. Entropy alone would flag `stackoverflow`. |
| `digits` | 20 | A quarter or more of the label is digits, with at least three switches between digits and non-digits. `office365` is one switch, not three. |
| `consonants` | 20 | Six or more characters in a row with no vowel (`y` counts as a vowel). |
| `hex` | 25 | Ten or more characters, all hex, with at least two letters and two digits. |
| `length` | 10 | The label is 20 characters or longer. |
| `tld` | 20 | The TLD is on a short built-in list that abuse reports keep naming: `top`, `xyz`, `tk`, `ml`, `ga`, `cf`, `gq`, `icu`, `buzz`, `cyou`, `sbs`, `cfd`, `bond`, `click`, `rest`, `monster`, `quest`, `surf`, `lol`, `work`, `zip`, `mov`. |
| `punycode` | 25 | A label starts `xn--`. Not suspicious alone, since many real names are IDNs, but it adds up. |
| `labels` | 10 | Four or more labels in front of the registrable domain. |
| `subdomain` | 15 | Fifty or more characters in front of the registrable domain, the shape of DNS tunnelling. |

The total is capped at 100. Hyphens are ignored for most label checks, and labels shorter than six characters (without hyphens) get none of `entropy`, `digits`, `consonants`, `hex` or `length`. A registrable label that is punycode gets `punycode` instead of those checks.

### Only the registrable label is read closely

The label checks run on the registrable label: `bbc` in `news.bbc.co.uk`, `xjw4k2qzp9v` in `xjw4k2qzp9v.com`. That is the part someone registered. Everything to its left is the owner's own naming, which CDNs and telemetry fill with random-looking machine names, so it counts only for how many labels it has, how long it is, and whether it holds punycode.

The resolver has no public-suffix list and the score does not add one. The suffix is the last label, or the last two when the TLD is two letters and the label before it is one of `co`, `com`, `net`, `org`, `ac`, `gov`, `edu`, `ne`, `or`, `ltd`, `plc`. That gets `co.uk`, `com.au` and `co.jp` right. A wrong split only moves which label is read closely.

### Names that score 0

- **CDNs whose names look generated**, whatever is in front of them: `1e100.net`, `aaplimg.com`, `akadns.net`, `akamai.net`, `akamaiedge.net`, `akamaihd.net`, `akamaized.net`, `amazonaws.com`, `apple-dns.net`, `azureedge.net`, `azurefd.net`, `cloudapp.net`, `cloudflare.net`, `cloudfront.net`, `edgekey.net`, `edgesuite.net`, `fastly.net`, `fbcdn.net`, `googleusercontent.com`, `googlevideo.com`, `gstatic.com`, `trafficmanager.net`, `windows.net`. So `d3c33hcgiwev3.cloudfront.net` and `r3---sn-abc.googlevideo.com` are ordinary traffic.
- **Single-label names and IP literals.**
- **`.arpa`, `.local`, `.lan`, `.home`, `.internal`, `.localhost` and `.test`**, though most never reach New anyway.

### An NXDOMAIN is still a discovery

A DGA-infected machine asks for dozens of names that do not exist and gets NXDOMAIN. Leaving those out would hide exactly the pattern the score is for, so they stay in New with a score. Only the zones Hydra answers itself are left out.

### Where the score appears

- **New log.** A suspicious row has a `suspicious <score>` badge with the reasons on hover. On a phone the badge replaces `new` and the reasons go on the row's second line.
- **Domain sheet.** The row's detail lists the score and reasons. **How it looks** shows them for any name scoring above 0, wherever the sheet was opened from.
- **All / Suspicious** narrows the log server-side and sits in the URL as `new.show=suspicious` next to `new.device`, so "look at these" is a link.
- **Weekly digest.** Beside "N domains seen for the first time" it adds "M of them look machine-generated" when M is not 0. That is the only alert the score feeds. Nothing pages on a single name, because one odd label is a reason to look, not to wake someone.

### API

`GET /api/resolver/first-seen` accepts:

| Parameter | Default | Effect |
| --- | --- | --- |
| `limit` | 50 (maximum 200) | Rows returned. At most 100 are held. |
| `device` | all | One device. |
| `suspicious` | `false` | `true` returns only suspicious rows. |

Each row carries `score`, `reasons` and `suspicious`. `tracking` includes the running `suspicious` count and the `threshold`. `GET /api/domain` adds a `suspicion` object with `score`, `reasons` and `threshold`.

## Links that keep their filters

The section is in the URL hash, and filters sit in the query string beside it, so "look at this" is a link and not a paragraph of instructions. This covers the log's device, result and search, the device search and tag, and the chart window.

The selected log tab is there too, as `log.source`. It is read on the first render, so a reload of **New** (the tab most worth watching) opens New rather than opening Live and correcting itself. An unknown source opens Live.

Reading the query string on the first render also matters for the search box: it is local state seeded from those filters, and seeding it too early left it empty on reload, which then erased `log.q` from the URL. A shared search link now survives being opened.

A command palette on **Cmd-K** or **Ctrl-K** covers the sections and the main global actions.

## Polls that answer "nothing has changed"

The dashboard polls: devices and accounts every 30 seconds, the status strip on every section, rewrites and rule groups every minute. Most answers are byte for byte the previous one.

These endpoints carry an `ETag`, and a poll that sends it back as `If-None-Match` gets a bare `304`:

- `/api/accounts`
- `/api/apps/catalog`
- `/api/devices`
- `/api/native-dns`
- `/api/rewrites`
- `/api/rule-groups`
- `/api/status`

`/api/accounts` is 11 KB of live quota figures and `/api/devices` 5.8 KB of fleet. On a dashboard left open, that is most of a megabyte an hour no longer sent.

The validator is a hash of the response body, so it cannot drift from what it describes. The work behind the response still runs; what is saved is the transfer and the client's re-render.

**Left out on purpose:** `/api/overview`, `/api/resolver` and `/api/health` carry `uptime_s` and counters that change with every query, so an ETag would be computed, compared and thrown away. `/api/blocklists` carries each list's `hits` and `/api/domain` the askers' counts, so they are left out too.

The browser cache is not involved and must not be: responses stay `no-store`, so nothing authenticated is written to disk. The dashboard keeps the last body and validator in memory, drops them on sign-out, and drops the entry for any request that is refused. `If-None-Match` is not a CORS-safelisted header, so the poll preflights; `access-control-max-age` is a day, and one `OPTIONS` buys hours of 304s.

## One request instead of three

Overview asked three things every 15 seconds (pooled figures, resolver counters, host health), each paying for a TLS record, a request id, a trip through the middleware and a CORS check. `GET /api/pulse` answers all three in one body. The most-open screen went from ten requests a minute to six.

The three parts are the same objects the three endpoints return, produced by the same handlers, so nothing can drift. `minutes` (default 60, 5-1440) sets the resolver timeline length.

The old three still work: the status strip polls `/api/health` from every section, and a machine token reading `/api/overview` is unaffected. `/api/pulse` is not conditional, because it contains counters that move.

## Cost on the smallest host

The target is a very small VPS with **an eighth of a core and 1 GB of RAM**, such as an Oracle Cloud Always Free E2.1.Micro. Three rules apply: nothing new touches the DNS hot path, everything expensive is off until asked for, and every buffer has a ceiling.

**Off or empty by default:** `HYDRA_METRICS_PERSIST`, `HYDRA_AUDIT_PERSIST`, `HYDRA_LOG_JSON`, `HYDRA_ALERT_WEBHOOK`.

**Always on, and bounded:**

| Structure | Ceiling |
| --- | --- |
| Audit ring | 250 entries, about 120 KB |
| Metrics scrape | 4 KB, rendered in under 2 ms, cached 30 s |
| Export | pages of 250, one at a time |
| Bulk change | 50 devices |
| Hydra blocklists | `HYDRA_BLOCKLIST_MAX_NAMES`, about 42 MB at its default of 400,000 |

Blocklists are the one structure measured in tens of megabytes, so they have the hardest ceiling.

The request middleware runs on every HTTP request, including DoH. There is exactly one, and it returns from a prefix check on `/dns-query` before generating a request id or considering an audit entry.

`deploy/` covers the rest: a swapfile created before anything is compiled, and a unit with `MemoryHigh=420M`, `CPUWeight=800` and `OOMScoreAdjust=-500`, so memory pressure shows up as a smaller cache rather than as a resolver that is not running.
