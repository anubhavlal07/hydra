# Blocklists and app blocking

Subscribe to lists and block whole apps in the resolver itself, per device tag, including trackers hidden behind a CNAME.

- [Hydra blocklists](#hydra-blocklists)
- [Trackers behind a first-party name (CNAME)](#trackers-behind-a-first-party-name-cname)
- [Apps, blocked by name](#apps-blocked-by-name)

Related: [filtering](filtering.md), [the decision order](../explanation/dns-behaviour.md#the-decision-order), [configuration](../reference/configuration.md), [API](../reference/api.md).

## Hydra blocklists

You subscribe to a list by its URL, aim it at device tags, and the resolver answers every name on it itself, without asking an account.

### Add a list

1. Open **Hydra blocklists** on the Rules page: `#rules/lists` on a phone, a card under Schedules on desktop. The lists AdGuard runs sit next to it, called **AdGuard blocklists** so the two are never mistaken for each other.
2. Tap a preset in the add sheet (phone) or add form (desktop) to fill in the name and URL, or type your own. Both can be changed before you save.
3. Pick device tags, or none to reach every device, and save.

The list is fetched in the background as soon as it is saved. The save returns before the download does, so the dashboard reads the list every two seconds for up to thirty, showing `fetching…`, until its fetch time or error moves.

### Why Hydra has its own lists

- **AdGuard's lists cost quota to consult.** They are account-level, so a blocked name that is not in Hydra's cache costs an upstream query just to learn that it is blocked, once per `HYDRA_CACHE_BLOCKED_MIN_TTL` per name. Blocked traffic is the most repeated traffic there is (36.8% measured). A name on a Hydra list is answered the way a device rule is: it costs no allowance, never reaches AdGuard, and is not counted against the device's hourly budget.
- **AdGuard's lists are the same for every device.** That is why Parental control cannot be per device. A Hydra list aimed at a tag can be: `kids` gets a strict list and the laptop gets none.
- **Nothing is taken away.** AdGuard's own lists stay where they are. A Hydra list catches a name first, and AdGuard still filters whatever gets through.

### Which devices a list reaches

Tags work exactly as they do for schedules, through the same function. An empty tag list reaches every device; otherwise a list reaches every device carrying any of its tags. The reaching lists are cached per device and thrown away whenever the roster, a device's tags, a list's settings or a loaded list changes. A list has no hours. For a timed block, put those names in a schedule.

### Where a list sits

A list is checked against the device that asked, after that device's own rules, schedules and [app blocks](#apps-blocked-by-name), and before safe search, which is to say before the cache and before any account. So:

- A `@@` exception on the device, or on a schedule that reaches it, beats every list. That is the fix for a false positive on one device.
- A list's own exceptions (its `allow`, which the domain sheet writes, plus any `@@||name^` lines in the list itself) exempt that list only. Another list that names the same host still blocks it.
- Lists are checked in the order they were created, and the first one that blocks a name labels the answer.

A paused device skips the lists along with its rules and its safe search.

The answer honours the device's [block mode](../explanation/dns-behaviour.md#what-a-block-answers-with) (`0.0.0.0`, `NXDOMAIN` or an address), and the log reads `blocklist HaGeZi Pro → 0.0.0.0` next to `device rule → 0.0.0.0`. A list's name is typed by a person and can be anything, so it rides the same transliteration into `x-hydra-upstream` as an account label does. A test sends a non-latin-1 list name over real DoH, because that exact label path once produced a 500.

### List formats

Parsed one line at a time:

| Format | Example | Notes |
|---|---|---|
| Plain name | `example.com` | |
| Hosts file | `0.0.0.0 example.com` | Any address may come first, several names may follow it, and a trailing ` # comment` is ignored |
| Adblock | `\|\|example.com^` | The `^` is optional. `@@\|\|example.com^` becomes one of that list's own exceptions |

- Blank lines and lines starting with `!` or `#` are ignored and not counted.
- Anything else a DNS resolver cannot apply is skipped and counted in `skipped`: `$` modifiers, paths, wildcards, regexes, cosmetic `##` rules, names that are not ASCII, and IP literals. None of that is an error, because a list written for a browser extension is still worth subscribing to for the names it does carry.
- A name covers everything under it, so a bare `zip` covers the whole zone.
- Hosts file boilerplate (`localhost`, `localhost.localdomain`, `broadcasthost`, `local` and the `ip6-*` names) is dropped quietly from hosts-format lines, those that start with an address. `local` matters most: kept, it would block every `.local` name on the network. A line holding only one of those names is not filtered this way.

### Presets

The catalog is a constant in `blocklist_presets.py`, not configuration, because it is a starting point and not a policy. `GET /api/blocklists/presets` returns it, with `headroom` and `max_bytes`, and three facts per entry:

- whether it `fits` in the headroom left under `HYDRA_BLOCKLIST_MAX_NAMES` (and under `HYDRA_BLOCKLIST_MAX_BYTES`)
- whether it is already `subscribed` (matched by exact URL)
- the reason it is `unavailable`, if it is

A preset that would be refused (already added, too big, too few names or no list slot left) is greyed out with that reason, rather than accepted and then failing on its first fetch.

The counts are what the parser above kept when each URL was last checked; lists grow, so the dashboard shows them rounded (`~228k names`).

| Preset | URL | Names | Download |
|---|---|---|---|
| HaGeZi Light | `…/wildcard/light-onlydomains.txt` | 44,936 | 0.9 MB |
| HaGeZi Multi Normal | `…/wildcard/multi-onlydomains.txt` | 164,218 | 3.3 MB |
| HaGeZi Pro | `…/wildcard/pro-onlydomains.txt` | 228,217 | 4.4 MB |
| HaGeZi Pro++ | `…/wildcard/pro.plus-onlydomains.txt` | 249,395 | 4.8 MB |
| HaGeZi TIF mini | `…/wildcard/tif.mini-onlydomains.txt` | 200,366 | 3.7 MB |
| HaGeZi TIF | `…/wildcard/tif-onlydomains.txt` | 2,291,474 | 39.8 MB |
| OISD small | `https://small.oisd.nl/domainswild2` | 56,387 | 1.1 MB |
| OISD big | `https://big.oisd.nl/domainswild2` | 243,946 | 4.9 MB |

The HaGeZi ones are served from `https://cdn.jsdelivr.net/gh/hagezi/dns-blocklists@latest`.

Why these variants:

- Every preset is the *wildcard, domains only* variant: one plain name per line, each standing for everything under it, which is how Hydra reads every list anyway. So it carries no subdomain another line already covers, and each of those lines would have cost about 105 bytes of memory.
- The `domains/` variants were not an option in any case: jsDelivr answered 403 for all of them.
- OISD's `domainswild` puts `*.` in front of every name and parses to nothing; `domainswild2` is the same list without it.
- Full TIF is in the catalog and, at the default limits, always greyed out. It is nearly twice the download ceiling and more than five times the name ceiling, and it stays listed so that nobody goes hunting for it. TIF mini is the threat-intelligence list that does fit.

### Refreshing

A background loop runs once at startup and then every `HYDRA_BLOCKLIST_REFRESH` seconds (86400, a day, by default).

- Each pass re-reads the list settings from the registry, then fetches every enabled list that is due, one download at a time.
- When a copy is already held it sends `If-None-Match` and `If-Modified-Since`, so an unchanged list costs a 304.
- Parsing and the disk writes run in a thread. Parsing 300,000 lines on an eighth of a core would otherwise stall every DNS answer for seconds. The new set is swapped in with one assignment.
- A new list, a changed URL, or an enabled list holding nothing is fetched as soon as it is saved. A changed URL drops the old address's error at once, since it no longer describes the list, while the held names keep answering until the new copy replaces them.
- **Refresh now** (`POST /api/blocklists/{id}/refresh`) fetches and waits for the result.
- A list that is failing or has never loaded is retried every 15 minutes rather than a day later.

### When a fetch fails

A failure keeps what it had. Each of these keeps the previous set and records `last_error`:

- a download that fails, or runs past 30 seconds
- a status other than 200 (or 304), or more than five redirects
- a body over `HYDRA_BLOCKLIST_MAX_BYTES`, checked against the declared length and again while streaming
- a parse that yields no names
- a list that would take the total past `HYDRA_BLOCKLIST_MAX_NAMES`

The error shows on the list's row and in its editor, never behind a chevron. A failed registry read keeps the list settings already in hand. A successful read is authoritative even when it is empty, so a list deleted elsewhere loses its set and both of its files. That is the same rule the device list follows.

### The disk mirror

`HYDRA_BLOCKLIST_DIR` holds two files per list:

| File | Contents |
|---|---|
| `<id>.txt` | The normalised names sorted, then the list's own `@@` exceptions |
| `<id>.json` | The settings plus `etag`, `last_modified`, `fetched_at`, `names`, `skipped` and `last_error` |

Each file is written to a temporary file, fsynced and moved into place with `os.replace`, so a crash mid-write leaves the old copy.

- Startup reads the directory before any network or registry call, so a resolver that comes up while Supabase is down still enforces the last-known lists with the last-known tags. That is the argument `HYDRA_DEVICE_CACHE` makes.
- Without the directory, lists live in memory only and are downloaded again after a restart.
- Postgres holds only the settings (`014_blocklists.sql`); the names never go there.
- Without a device registry, the lists already on disk are still enforced and refreshed, and the dashboard shows them read-only (`editable: false`), as it does rule groups.

### The SSRF guard

A cloud VM sits next to an instance metadata service, and a list URL is something typed into a form.

- Only `https://` is fetched.
- The host is resolved first and refused if any address it resolves to is loopback, private, link-local (`169.254.169.254` included), multicast, unspecified, reserved or otherwise not global. IPv4-mapped IPv6 and literal addresses in the URL are checked too.
- The check is repeated on every redirect, and a redirect to anything that is not `https` is refused.

**The connection is pinned to the checked address.** Resolving a name to check it and then letting the HTTP client resolve it again to connect would leave a DNS-rebinding hole: a hostile nameserver answers public for the check and `169.254.169.254` for the connect. So:

- Each hop is resolved exactly once, off the event loop, and the download goes through a one-connection client whose network backend dials only the addresses that passed, in resolver order, and refuses any other host.
- Every address but the last gets 3 seconds to connect before the next is tried. Dialling one IP gives up the client's own multi-address fallback, and one dead CDN edge would otherwise spend the whole 30-second budget.
- Only the TCP destination changes. The URL keeps the hostname, so TLS SNI, certificate verification (the default CA bundle, hostname checked) and the `Host` header all stay on the name, and a pinned address that does not hold a valid certificate for it fails the handshake.
- Nothing is kept alive between downloads, so a later hop or refresh never reuses a connection opened for an earlier check. Every redirect is resolved, checked and pinned again.

### Limits

| Limit | Setting | Default |
|---|---|---|
| Lists | `HYDRA_BLOCKLIST_MAX` | 8 |
| Names across all lists | `HYDRA_BLOCKLIST_MAX_NAMES` | 400,000 |
| Bytes per download | `HYDRA_BLOCKLIST_MAX_BYTES` | 20 MiB |
| Exceptions per list | fixed | 500 |
| Name / URL length | fixed | 60 / 2048 characters |
| Tags per list | fixed | 10 |

- A list id is lowercase letters, digits, dashes or underscores, up to 40 characters.
- A disabled list keeps its set in memory, so switching it back on is instant, and it counts toward the names ceiling.
- A list that would push the total past the ceiling is refused whole, never truncated, and its error names `HYDRA_BLOCKLIST_MAX_NAMES`.
- A registry holding more lists than the cap applies the first ones.
- `/metrics` carries `hydra_blocklist_hits_total{list=…}` and `hydra_blocklist_names{list=…}`, labelled by list id and capped at `HYDRA_BLOCKLIST_MAX` series each, with no domain label. `tests/test_footprint.py` proves it.

### Memory cost

Measured on Windows (working set / private bytes), not on a Linux server:

| | Working set | Private bytes | Peak working set |
|---|---|---|---|
| No list | 68.9 MB | 52.9 MB | |
| HaGeZi Pro, 228,409 names, fetched live | 93.4 MB | 78.5 MB | 110.8 MB during the download |
| The same list, reloaded from disk | 92.3 MB | 76.9 MB | 101.6 MB |

That is about 24 MB per 228,000 names (roughly 105 bytes a name) once settled, plus a transient 42 MB while a 5 MB list is fetched and parsed. At the 400,000-name ceiling it comes to about 42 MB steady, well inside the unit's `MemoryHigh=420M`. Linux will not give identical figures; `systemctl status hydra-dns` on your server is the number to trust.

### Lookup cost

The check costs labels, not list size. For `a.b.example.com` it tests `a.b.example.com`, `b.example.com`, `example.com` and `com` against each reaching list's `frozenset`, walking the name by index with `str.find(".")`. A test holds it under 50 µs per query against a 200,000-name list with seven-label names. An exception inside the check is swallowed and means "not blocked": a broken list must never turn a query into an error.

### Overlap between lists

Popular lists copy from each other. HaGeZi Pro++ is mostly Pro, and OISD big holds most of OISD small, so two subscriptions can cost twice the memory and block hardly anything extra.

Each list in `/api/blocklists` carries:

- `overlap`: one `{id, shared}` per other held list, largest first
- `unique`: the number of its names that no other *enabled* list holds

Disabled lists still count in `overlap`, because they still hold their memory. They are left out of `unique`, because they block nothing. The editor shows `shares 91% with hagezi-pro · 3,120 unique`, the percentage taken of the list being viewed. A list that is at least 90% inside another enabled list gets a `covered` badge on the list screen, a hint that on a 1 GB host its memory could go to something else.

How it is counted:

- By exact name, not by walking up the labels, so `ads.example.com` on one list and `example.com` on another count as two different names. It measures duplicated memory, not duplicated blocking.
- Whenever a list's set is loaded or replaced, or a list is switched on or off or removed. Changes come only from a fetch that brings new names or from an edit, never from traffic.
- In `asyncio.to_thread`, like the parse, keeping no copy of any set. Each pair is counted by iterating the smaller set and probing the larger one, and `unique` runs one name at a time through a chain of `filterfalse` probes, so no intersection or union is ever built.
- The thread holds the frozensets it was handed until it finishes, so a list replaced mid-count keeps its old set alive for that long and no longer.
- It is bounded by `HYDRA_BLOCKLIST_MAX`: 8 lists by default, so at most 28 pairs.
- A change that lands during a count starts one more count once it finishes, and never a second thread alongside it.
- Until the first count finishes a list reports `overlap: []` and `unique: null`, and the dashboard shows nothing rather than a zero. A count that raises keeps the previous result.

Measured on Windows, not on a Linux server:

| Case | Result |
|---|---|
| Two 230,000-name lists sharing 210,000 names, both lists' `overlap` and `unique` | 163 ms median (130 ms best of seven) |
| A 1 ms timer on the event loop while that ran | woke up to 53 ms late (the Windows baseline is 16 ms) |
| Eight lists of 50,000 names | 670 ms |

The lateness is the thread contending for the GIL, the same way the parse thread does, for a fraction of the time. On an eighth of a core, expect several times those figures.

### Status and attention

Each list reports `names`, `skipped`, `hits`, `fetched_at` and `last_error`, and `/api/health` carries a `blocklists` summary. Three things become attention reasons, so `/api/status`, the Overview banner, the status strip, the webhook and push all carry them:

- an enabled list that was tried and has never loaded
- an enabled list whose last successful fetch is older than three refresh periods
- an enabled list running on its disk copy with no successful fetch on record and a current error

### How lists interact with other features

| Feature | Behaviour | Why |
|---|---|---|
| **New** (first-seen) | Blocklist answers are noted; they are not in `SKIP_UPSTREAMS` | A device's own rules are left out because you wrote them, whereas a TV that has just started calling a tracker is exactly what **New** exists to show |
| Prefetch and startup warm | Skip any name covered by an enabled, loaded list with no tags, unless some device holds a `@@` exception for it. The prefetch snapshot counts these as `skipped_listed` | Renewing an answer no device can receive spends quota on nothing. A tagged list never excludes a name, because devices outside its tags still need the answer |
| ETag | `/api/blocklists` has none | Its body carries `hits`, which move with traffic, so a validator would never match. It is left out of `CONDITIONAL` for the reason `/api/overview` is |
| Backups | An optional `blocklists` key, settings only. Restore upserts it idempotently | `BACKUP_VERSION` stays 1 because an older backup without the key still restores |

## Trackers behind a first-party name (CNAME)

Nothing to set up: Hydra blocklists and app blocks already apply to CNAME targets. Fix a false positive by allowing the name you asked for, for example `@@||metrics.shop.example^`.

A tracker that does not want to be blocked by name borrows one. The site points `metrics.shop.example` at `collect.tracker.net` with a CNAME, the browser treats it as first-party, and a list that names `tracker.net` never sees `tracker.net` asked for. So every answer that names a CNAME target is checked against the Hydra blocklists and app blocks that reach the device that asked, one hop at a time, the asked name excluded. The first target that a list or an app covers turns the whole answer into that device's [block answer](../explanation/dns-behaviour.md#what-a-block-answers-with), and the log says which hop and which list:

- `cname collect.tracker.net · blocklist HaGeZi Pro → 0.0.0.0`
- `cname rr1.googlevideo.com · app YouTube → 0.0.0.0`

### What wins

In order:

1. A paused device skips the check along with its lists.
2. A `@@` exception for the asked name, on the device or on a schedule that reaches it, passes the answer. Allowing `metrics.shop.example` is how a false positive is fixed, and it would be no fix at all if the name's CNAME could block it again.
3. A `@@` exception for the target passes that hop, the same way it passes the target asked for directly.
4. A list's own exceptions (its `allow` and its `@@` lines) exempt that list if they cover the asked name or the target. Another list can still block.
5. Otherwise the first hop, in answer order, that an app block or a list covers labels the answer. On one hop an app block is named before a list, and lists go in creation order.

An answer AdGuard already blocked is left as it came. The [rebind guard](../explanation/dns-behaviour.md#rebind-guard) is checked first: a private address is the bigger problem, so a chain that is both says `rebind guard`.

### Cost

**It adds no upstream query.** It reads the answer already in hand, as the rebind guard does, on every way out of the cache: a fresh answer, a coalesced one, a cache hit and a stale one. The cache keeps the raw answer, not the block, because the cache is shared and the lists are per device: a tagged `kids` list blocks the cloaked name for the tablet while the laptop gets the real answer out of the same entry, and each device gets its own block mode.

The walk looks only at `CNAME` records in the answer section and costs a few microseconds; `tests/test_cname_uncloak.py` holds it under 50 µs. An answer without a CNAME stops there, a target is only looked up when a list or an app block is loaded, and the allow checks run only once a target has matched.

### Counting and reporting

**It is not quota saved.** The upstream query was already spent to get the CNAME chain, so a cloaked block counts on the list's or the app's hits and in its own counter, never under `saved`. A cache hit that is then blocked still counts as `cache`, because that is the query the cache saved.

| Where | What it shows |
|---|---|
| `/metrics` | `hydra_cname_uncloaked_total` |
| `/api/health` | `cname: {enabled, blocked, failed}` |
| Overview | **Resolver internals**, next to the rebind guard |
| Query log | A block |
| Domain sheet | "blocked by cname collect.tracker.net · blocklist …" on a device's line under **Who asks** |
| Weekly digest | Credits the name to the `cname` layer instead of to AdGuard |

### Failures and the off switch

An exception inside the check means the answer goes through unchanged and `failed` goes up: a failure becomes a DNS answer. The label rides the same transliteration into `x-hydra-upstream` as every other label; `·` is latin-1 and the arrow becomes `->`, and a test sends a list name that is not latin-1 through it over real DoH.

`HYDRA_CNAME_UNCLOAK=false` turns it off. Settings are read at startup, so restart Hydra. There is nothing to clear, because the cache never held the block.

## Apps, blocked by name

Pick an app from a catalog of about 140, such as YouTube, TikTok, Roblox, Discord or ChatGPT, and the resolver answers every domain that app uses, for the devices you choose and the hours you choose.

### Block an app

1. Open **Apps** on the Rules page: `#rules/apps` on a phone, a card under Schedules on desktop.
2. Tap **Block an app**. The sheet has search, category chips (Streaming, Social, Gaming, AI and so on, largest first) and a scrolling list, 24 apps at a time with **Show more**. The chips scroll sideways on a phone and wrap on a wide screen.
3. Switch an app on. It is blocked on every device, always. Switching it off there removes the block.
4. To limit it, tap the app's name in the Apps section and edit the block's tags and hours. The switch on that row pauses the block without forgetting them.

The section lists the apps you have blocked, as NextDNS's parental control does, rather than all 140, plus the apps [seen on your network](#seen-on-your-network). Icons are the catalog's own monochrome SVGs, drawn as a CSS mask over the text colour and never inserted as markup, so they follow the theme and a hostile icon cannot run anything.

### Why Hydra does this itself

It is the Blocked services page from AdGuard's own dashboard, moved into Hydra for the same reasons the Hydra blocklists were:

- **It costs no allowance.** An app's domains are answered in the resolver, before the cache and before any account, so a blocked app never reaches AdGuard. The answer is counted under its own [quota-saved](../explanation/dns-behaviour.md#quota-saved) cause, `app`.
- **It is per device.** AdGuard's blocked services belong to a whole account, which is every device at once. An app block is aimed at tags, through the same `targets()` that schedules and blocklists use: no tags reaches every device.
- **It keeps hours.** A block can carry a window of days and times, read the way a schedule's window is, in `HYDRA_TIMEZONE`: "Roblox, `kids`, 21:00–07:00, Sat Sun". A window whose end is before its start runs into the next day. With no window the block always applies.

### Where an app block sits

- An app is checked after the device's own rules and schedules and before the Hydra blocklists.
- A `@@` exception on the device, or on a schedule that reaches it, beats an app block, so `@@||music.youtube.com^` on one device keeps YouTube Music while YouTube stays blocked.
- A device rule that blocks the same name labels the answer first.
- A paused device skips app blocks along with everything else.
- The answer honours the device's block mode, and the log reads `app YouTube → 0.0.0.0`.
- The domain sheet names every app that covers a domain, and each device's row there shows the `app` layer when that is what decided it.

### The app catalog

It is AdGuard's own [HostlistsRegistry `services.json`](https://adguardteam.github.io/HostlistsRegistry/assets/services.json), the list behind their dashboard's Blocked services.

- A copy is committed as `src/hydra_dns/app_catalog.json`, and it is what Hydra starts with when no downloaded copy is on disk.
- A background loop downloads the live file at startup and then every `HYDRA_APP_CATALOG_REFRESH` seconds (a day by default).
- The download goes through the same SSRF guard and pinned connection as a blocklist fetch, and sends its ETag back, so an unchanged catalog costs a 304. It is capped at 4 MiB.
- A download that fails, is not JSON, or holds fewer than 20 usable apps keeps the copy already in hand, records `catalog_error`, and is retried after 15 minutes.
- Setting `HYDRA_APP_CATALOG_URL` empty stops the downloads. Hydra then uses the bundled copy, or a previously downloaded one if `HYDRA_APP_DIR` holds it.

### Catalog rules

Each app is a list of adblock-style rules:

| Rule | Meaning |
|---|---|
| `\|\|name^` or `\|\|name` | Covers the name and everything under it |
| `\|name^` | Covers that exact name only |
| `$denyallow=a.example\|b.example` | Keeps those names out of the app, which is how QQ's rule leaves WeChat's `wx.qq.com` alone |
| `$dnsrewrite=NXDOMAIN;;` (or `REFUSED`) and `$important` | Block as usual |

Anything else is skipped: wildcards, regexes and `$dnstype`. Skipping `$dnstype` is deliberate. Amazon's catalog entry carries `||amazonaws.com^$dnstype=~CNAME`, and blocking all of `amazonaws.com` would take half the internet with it. The bundled catalog parses to 2,379 domains across 142 apps, with 18 rules skipped.

### App lookup cost

The check costs labels, not catalog size. Every domain in the catalog sits in one dict that maps it to the apps that name it. For `a.b.example.com` the check looks up `a.b.example.com`, `b.example.com`, `example.com` and `com`. Only an app that is blocked, in force now and aimed at this device is then asked whether it covers the name.

Measured on Windows, the walk takes about 2.4 µs, and a test holds it under 50 µs. Which blocks are in force is recomputed at most every 20 seconds. Which of them reach a device is cached per device, and the cache is thrown away when the roster, the blocks, the catalog or the active set changes. An exception inside the check means "not blocked".

### Seen on your network

Every answer, blocked or not, is also run through the catalog, and the app it belongs to records the device and the time.

- The Apps section lists the apps devices have been using that are not blocked yet, newest first, each with a switch.
- The catalog sheet has a **Seen** filter.
- An app block's editor shows which devices asked for it and when.

It is held in memory since start, at most 256 devices per app, and costs the same label walk as the check.

### App block storage

- Postgres holds only the blocks (`015_app_blocks.sql`: app id, tags, days, window, enabled), never the catalog.
- `HYDRA_APP_DIR` mirrors them to `blocks.json`, along with the last downloaded catalog, and startup reads that directory before any network call. A resolver that comes up while Supabase is down still enforces the last-known blocks.
- A failed registry read keeps the blocks in hand, and a successful one is authoritative even when empty.
- A block for an app the catalog no longer holds is kept but inert, and is shown as `not in catalog`.
- Without a registry, app blocks are read-only in the dashboard, as blocklists are.

### Prefetch, metrics, audit and backup

- Prefetch and the startup warm skip any name covered by a block with no tags and no window, unless some device holds a `@@` exception for it. A tagged or timed block never excludes a name, because some device, or some hour, still needs the answer.
- `/metrics` carries `hydra_app_hits_total{app=…}` (one series per block, bounded by the catalog) and `hydra_app_blocks{state="held"|"active"}`.
- Writes are audited as `app.block` and `app.unblock`.
- Backups carry an optional `apps` key, and restore upserts it.
- `/api/apps` has no ETag, because its body carries hit counts and seen times that move with traffic. `/api/apps/catalog` does, and the dashboard fetches it once per catalog fingerprint.

### App routes

| Route | Purpose |
|---|---|
| `GET /api/apps` | Blocks, seen apps and catalog status |
| `GET /api/apps/catalog` | The catalog |
| `PUT /api/apps/{app_id}` | Create or change a block (`tags`, `days`, `starts_at`, `ends_at`, `enabled`) |
| `DELETE /api/apps/{app_id}` | Remove a block |
