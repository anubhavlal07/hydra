# DNS behaviour

How Hydra decides an answer, what a block looks like, what it answers without going upstream, and what that saves.

- [The decision order](#the-decision-order)
- [The domain sheet: one domain, every answer](#the-domain-sheet-one-domain-every-answer)
- [Temporary entries](#temporary-entries)
- [What a block answers with](#what-a-block-answers-with)
- [Upstream block detection](#upstream-block-detection)
- [Reverse lookups for your own machines](#reverse-lookups-for-your-own-machines)
- [Resolver discovery](#resolver-discovery)
- [Names with no public answer](#names-with-no-public-answer)
- [Rebind guard](#rebind-guard)
- [Cache warming](#cache-warming)
- [Quota saved](#quota-saved)

## The decision order

`Resolver.decide(name, qtype, device)` is the one path that picks the deciding layer. In order:

| Order | Layer (as shown) | Applies to |
|---|---|---|
| 1 | `rewrite` | `A` and `AAAA` for a rewritten name |
| 2 | `designated` | `SVCB` for `_dns.resolver.arpa` ([discovery](#resolver-discovery)) |
| 3 | `local ptr` | `PTR` for an address a rewrite names |
| 4 | `local zone` | [Names with no public answer](#names-with-no-public-answer) |
| 5 | `paused` | A paused device |
| 6 | `device rule` or `schedule <name>` | A block from the device's rules or a schedule |
| 7 | `app <name>` | [App blocks](../guides/blocklists.md#apps-blocked-by-name) |
| 8 | `blocklist <name>` | [Hydra blocklists](../guides/blocklists.md#hydra-blocklists) |
| 9 | `safe search` | `A` and `AAAA` on a device with safe search on |
| 10 | `allowed by @@ device` or `allowed by @@ schedule <name>` | A `@@` exception, which also skips steps 7 and 8 |

It returns nothing when the name goes to the cache and then upstream.

- A pause outranks every rule and list, but not a rewrite or a local zone.
- A `@@` does not switch off safe search.
- A schedule block reads `schedule Bedtime` in the domain sheet but is still logged as `device rule → …`, so the answer bytes and first-seen did not change.

`resolve()` calls `decide()`, and so does `/api/domain`, so the sheet cannot drift away from what the resolver does. `decide()` is pure: no network, no database and no hit counting, which is why only a real resolve counts a list hit. `DeviceStore.explain()` names the rule or schedule that decided, built from the same compiled sets as `blocks()`. Extracting it changed no answer: the existing resolver tests pass untouched, a test checks the answers are byte-identical, and the [blocklist lookup timing bound](../guides/blocklists.md#lookup-cost) still holds.

## The domain sheet: one domain, every answer

Tap a domain anywhere it appears to see what is deciding its answer right now, on which device, and to change it.

### Why it exists

Every Block button in the dashboard calls `changeRule`, which writes the name to every AdGuard account. That is the bluntest tool there is. A device rule is cheaper (it costs no quota), more precise, and takes effect at once, but adding one used to mean opening the device and typing into its textarea. The sheet puts the three scopes side by side, after first answering what is deciding the name now.

### Where it opens

It opens from Live, History, New and AdGuard (on desktop the domain cell is a button and the row's Block button stays where it was), the phone log (where it replaces the old per-row dialog), Overview's Most queried and Most blocked, the Tools domain rankings, a device's own top domains, and the digest's device names.

It is one `Dialog`: a bottom sheet on a phone (760px and narrower) and centred above that. The open name lives in the URL as `?domain=`, read on the first render, so a link to it works and a refresh keeps it open. Closing removes it.

### What it shows, top to bottom

| Section | Contents |
|---|---|
| **This query** | Time, device, type, answered by and latency, only when a log row opened it |
| **On each device** | The deciding layer (`blocklist HaGeZi Pro`, `device rule`, `schedule Bedtime`, or `AdGuard` when nothing here decides) and a Blocked / Allowed / Answered / Forwarded badge. The row's device comes first. At most `HYDRA_BULK_MAX_DEVICES` (50) devices |
| **How it looks** | The suspicion score and its reasons, when the score is above zero |
| **Who asks** | `412 queries · last 2m ago · first seen 3 Nov`, from the 600-row live buffer and the first-seen tracker. A name hidden from the log has no askers |
| **Hydra blocklists** | Every list naming it, disabled ones included, each with **Allow despite this list** or **Remove exception** |
| **Apps** | Every app that covers it, and whether it is blocked |
| **Actions** | Block, Allow or Clear on the device by name, Block for a tag (which picks an existing schedule), and Everywhere, which is the existing `BlockButton`, 44px tall on a phone |

The sheet opens with focus on itself rather than on its first control, because the first control used to be Everywhere, and one Enter would have written to every account unasked. On a phone the dialog's close button is 44px too, placed so its icon sits where the 32px desktop one does.

After any write the sheet fetches `/api/domain` again and shows the decision the resolver now makes, rather than assuming it. A failed read shows `ErrorNote` inside the sheet, and a write that only partly applied shows `PartialNote`. On a registry that cannot be written, only Everywhere is offered.

The sheet asks each device's question as an `A` query.

### It costs no quota

The cache is read with a peek, which never resolves. `AnswerCache.peek()` reports `live` with the seconds left, `stale` with a negative figure, or `absent`, for `A` and `AAAA`. It does not touch the LRU order or any counter. Opening the sheet never calls `/api/lookup`, and a test asserts that `/api/domain` touches neither the pool nor AdGuard.

AdGuard's global state is not read either: that would cost an account API call every time the sheet opened. The sheet already knows from its row whether the name read as blocked, and Everywhere does its own read-modify-write when pressed. `/api/domain` has no ETag, because the counts in it move with traffic.

### The three scopes

| Scope | Route | Notes |
|---|---|---|
| Device | `POST /api/devices/{id}/rules/entry` | Costs no quota, applies at once |
| Tag | `POST /api/rule-groups/{id}/rules/entry` | On a schedule's own rules; keeps every other field exactly as stored, as the schedule switch does |
| Everywhere | `POST /api/policy/rule` (through `BlockButton`) | On every AdGuard account |

Both entry routes take `{domain, action: "block" | "allow" | "clear"}`: add the name, add `@@name`, or remove both, matching existing lines after normalising `||x^`, `*.x` and case. Each is a read-modify-write under the store's lock, so two sheets open at once cannot overwrite each other's edit, which is the argument `/api/policy/rule` makes for AdGuard. A device holds at most 200 rules. The audit actions are `device.rule` and `schedule.rule`.

## Temporary entries

Above the device actions choose **1h**, **8h**, **1d** or **Always**. The action then reads, for example, `Allow on TV for 1 hour`.

- The device route takes an optional `minutes`, from 5 to 10080 (seven days). Without it the write is permanent.
- The sheet shows a temporary decision as `allowed by @@ device · 43m left`.
- The device's Rules view lists its temporary entries under **Temporary**, each with the time left and a Remove button, while its textarea holds only the permanent lines.
- The audit detail records the `minutes`.

**Why:** false positives. A list blocks something a TV app needs tonight, and the fix you want is a short exception, not an `@@` that stays on the device long after anyone remembers why. A permanent exception quietly weakens every list behind it. One that expires on its own cannot be forgotten.

### Storage

A temporary entry is an ordinary device rule with an AdGuard-style modifier: `@@ads.example$expires=2027-01-01T13:00:00Z`. Keeping the expiry on the rule line needs no new column and no migration. The registry, the on-disk device cache and a backup all carry it already, so it survives a restart and a registry outage.

### Rules

- A temporary entry outranks the device's permanent lines. A temporary allow over a permanent block lets the name through until it lapses, and then the block is back. A temporary block over a permanent `@@` works the same way.
- A temporary write keeps the permanent line for the name and replaces any earlier temporary one. It adds nothing when the same action is already permanent.
- A permanent write for the name replaces the temporary entry, and `clear` removes both.
- `clear` with `temporary: true` removes only the temporary entry. That is what Remove sends. It goes through the same locked read-modify-write as every other entry, so it cannot save the textarea's unsaved edits, or undo a sweep or another sheet's write that landed since the page last loaded, which rewriting the whole list from the browser's copy would.
- A device holds at most 20 temporary entries. Schedules refuse them, because the duration belongs to one device's exception.

### Expiry

**The hot path needs no clock read per rule.** Compiling a device's rules leaves out anything already lapsed, and records the earliest expiry left as `next_expiry`. `rules_for()` compares that one number with the time, and when it has passed, recompiles that device alone. There is no I/O and no per-query parse, so an entry stops applying the second it lapses, however late the sweep runs. `decide()` and `explain()` return the entry's `expires_at` on the `Decision`, and `/api/domain` passes it through. The field only appears when it is set.

**The sweep tidies the registry.** The device loop reads the registry every `HYDRA_STORE_REFRESH` seconds. After each read, `sweep_expired()` takes the store's lock, writes back each device that has a lapsed line with only that line removed, then reads the registry again. If a write fails, that device keeps its lines until the next pass; nothing is lost, and the hot path already ignores the entry. Until the sweep runs, a lapsed line is also left out of the device's `rules` in every response, so it disappears from the dashboard on time.

## What a block answers with

Set per device, beside the rules.

| Block mode | Answer |
|---|---|
| Zero (default) | `0.0.0.0` for `A`, `::` for `AAAA`, an empty `NOERROR` for other types |
| `NXDOMAIN` | `NXDOMAIN` |
| Address | The address you choose (or a hostname, which is resolved) for `A` and `AAAA` of the matching family; other types get the zero-mode answer |

`0.0.0.0` is the default because a connection that fails immediately is the least confusing thing to hand a browser.

Sending a blocked name somewhere else is the thing people ask for and the thing that disappoints. An HTTPS site pointed at a block page makes the browser ask for a certificate in the blocked site's name; nothing else can produce one, so the visitor gets a security warning rather than an explanation, and learns to click through security warnings. Doing it properly needs a private CA installed on every device, which means the box can then read all their traffic. The option is here because it is occasionally what you want. The default is not it.

## Upstream block detection

How Hydra tells an AdGuard block from a real answer:

| Signal | Setting | Default |
|---|---|---|
| An `A` or `AAAA` answer holding a sentinel address | `HYDRA_BLOCK_SENTINELS` | `0.0.0.0`, `::`, `94.140.14.35`, `94.140.14.36` |
| An empty answer whose authority section carries a made-up SOA | `HYDRA_BLOCK_SOA` | `fake-for-negative-caching.adguard.com` |
| A `REFUSED` response code | | |

AdGuard blocks `A` with `0.0.0.0` and `AAAA` with `::`. Every other type it blocks with an empty `NOERROR` and the made-up SOA. Phones and browsers ask for an `HTTPS` record beside nearly every `A` lookup, so before this was recognised a blocked name showed up twice in the log: blocked for `A`, then **Allowed** for `HTTPS` from whichever account answered. Nothing was reaching the device; the second row read as an account letting an ad through, which is exactly the drift the Rules page exists to catch, and sent the investigation the wrong way.

A real empty answer carries the zone's own SOA, and a safe-search rewrite carries a CNAME, so neither is mistaken for a block. A recognised block is held for `HYDRA_CACHE_BLOCKED_MIN_TTL` (1800 s) like any other, so the `HTTPS` lookup for a blocked name stops spending quota every 30 seconds.

## Reverse lookups for your own machines

A rewrite says `nas.lan` is `192.168.1.9`, which is all anyone needs to answer the reverse question. So the same table serves PTR: `9.1.168.192.in-addr.arpa` comes back as `nas.lan.` without leaving your server.

- Nothing new is stored or configured. The index is rebuilt from the rewrites whenever the registry syncs, so adding a rewrite in the dashboard adds its reverse at the same moment.
- Two names on one address both answer, because a PTR set may hold more than one record.
- The lookup is a dictionary hit on the query name exactly as it arrived: addresses are turned into `in-addr.arpa` and `ip6.arpa` names once, when the table changes, never per query.
- It is checked before the local zone rule, which would otherwise answer `NXDOMAIN` for the whole of `168.192.in-addr.arpa`, and still does for every address in there that no rewrite covers.

## Resolver discovery

RFC 9462 lets a client ask the resolver it already uses whether there is an encrypted one it should use instead: an `SVCB` query for `_dns.resolver.arpa`. Hydra answers it **per device**. The query arrives on a device's own DoH URL or under its own DoT hostname, so the records it gets back are its own address and nobody else's, with the `dohpath` carrying that device's token.

- DoH is offered at the host of `HYDRA_PUBLIC_API_BASE`.
- DoT and DoQ are offered only when their listeners are actually up. Both can be switched on in the environment and still fail to bind (a certificate that is not there yet is the ordinary case), and advertising a port nothing is listening on tells a client to go somewhere it cannot be reached. `designated.listening()` is set from the result of starting them, not from the setting that asked for them, so the answer describes the process rather than its configuration.
- `HYDRA_DDR=false` stops advertising any records; the name is still answered locally, with an empty answer.
- It is answered from a comparison against one name, and never counted as a domain a device newly met.

## Names with no public answer

A phone on a local network spends a surprising share of its queries on names that cannot exist in public DNS:

- `printer.local` and `_companion-link._tcp.local` are mDNS and belong on the LAN's multicast address. RFC 6762 is explicit that a unicast resolver answers those `NXDOMAIN`.
- A reverse lookup for `192.168.1.9` lands in `168.192.in-addr.arpa`, which is delegated to nobody.
- `.lan`, `.home`, `.corp` and `.internal` are names ICANN will never delegate.

Each of those was a query spent to be told `NXDOMAIN`. They are now answered here, from a suffix check that runs before the cache and before the budget:

| Name | Answer |
|---|---|
| Under a local zone | `NXDOMAIN` with a synthetic SOA, so the client negative-caches it |
| `localhost` | `127.0.0.1` / `::1`, which RFC 6761 says is the only correct answer; other types get an empty answer |

The query log labels them `local zone`, next to `rewrite` and `device rule`, because an answer this host invented should never look like one an upstream gave. A rewrite still wins: `HYDRA_REWRITES` and the registry's rewrites are checked first, so pointing `nas.lan` at `192.168.1.9` works.

### Default zones

Set with `HYDRA_LOCAL_ZONES`; the synthetic answer's TTL is `HYDRA_LOCAL_ZONE_TTL` (3600 s).

- `local`, `localhost`, `home.arpa`, `internal`, `intranet`, `lan`, `home`, `corp`, `invalid`, `onion`
- `0`, `10` and `127.in-addr.arpa`, `254.169.in-addr.arpa`, `168.192.in-addr.arpa`, `255.in-addr.arpa`, and `16.172` to `31.172.in-addr.arpa`
- `8.e.f`, `9.e.f`, `a.e.f`, `b.e.f`, `c.f` and `d.f.ip6.arpa`

The check costs a handful of string comparisons. A reverse IPv6 name is 34 labels long, but only as many trailing labels as the deepest configured zone (five by default) can match, so the loop is bounded rather than proportional to the name.

**`.test` is deliberately not in the default list**, though RFC 6761 reserves it exactly like `.invalid`. It is what Valet, dnsmasq and a good deal of local tooling point at a development machine, and a resolver that `NXDOMAIN`s it breaks that in a way that is hard to trace back to DNS. The saving would have been nil; add it to `HYDRA_LOCAL_ZONES` if you want it.

## Rebind guard

Hydra refuses to hand a device a private address for a public name.

**Why:** a web page cannot reach the router, NAS or printer directly, because the browser will not let `attacker.example` read a response from `192.168.1.1`. It will let `attacker.example` read a response from `attacker.example`, and the page's author controls what that name resolves to. Answer it with the attacker's server the first time and with `192.168.1.1` a few seconds later, and the page is talking to the router's admin interface as a same-origin request. That is DNS rebinding.

### What is refused

Every answer from an AdGuard account or the fallback is checked before it is handed over. Any one of these, anywhere in the answer, CNAME targets included, refuses the whole answer:

| Record | Ranges |
|---|---|
| `A` | loopback `127/8`; RFC 1918 `10/8`, `172.16/12`, `192.168/16`; CGNAT `100.64/10`; link-local `169.254/16` (the cloud metadata address among them); `0/8` |
| `AAAA` | `::1`, `::`, `fe80::/10`, `fec0::/10`, unique-local `fc00::/7` |
| `AAAA` wrapping a refused IPv4 | IPv4-mapped, IPv4-compatible, IPv4-translated (`::ffff:0:0:0/96`) and NAT64 (`64:ff9b::/96`) |
| `HTTPS`, `SVCB` | `ipv4hint` / `ipv6hint`, which a browser uses exactly like an address |

The device gets its own [block answer](#what-a-block-answers-with) and the log says `rebind guard → 0.0.0.0`, next to `device rule` and `blocklist`. A device whose last answer the guard refused has "refused by the rebind guard" on its line under **Who asks** in the domain sheet, because the sheet's per-device layers are decided before any answer exists and cannot know.

### What is exempt

- Hydra's own answers (rewrites, local zones, local PTR, `_dns.resolver.arpa` and safe search) are never checked. They are the ones you wrote, and `nas.lan` pointing at `192.168.1.9` is the point of a rewrite.
- Reverse names (`in-addr.arpa`, `ip6.arpa`) and `localhost`.
- Everything else is exempt only through `HYDRA_REBIND_ALLOW`, a comma list of up to 64 suffixes matched against the name the device asked for, not the CNAME it ended at. A public name that CNAMEs into an allowed zone is still refused, so allowing a zone cannot be borrowed by someone else's domain.

The default is `plex.direct` and nothing else. Plex hands each server a certificate for `*.<hash>.plex.direct` and a name like `192-168-1-9.<hash>.plex.direct` that resolves to the server's LAN address, so the secure local connection needs a private answer for a public name. It is the one exception dnsmasq, Unbound, pfSense and OpenWrt users are told to add. Wildcard services like `nip.io` and `sslip.io` are deliberately not in it: they exist to turn any address into a name, which is useful on a developer's machine and exactly what an attacker's page wants. A router's own name (`fritz.box`, `router.asus.com`) or a Synology QuickConnect host that should point inside the house belongs in `HYDRA_REBIND_ALLOW` or, better, as a rewrite.

### Cost

**It adds no upstream query.** The cache keeps the raw answer and the check runs on every way out of it (fresh, cache hit, stale), so later asks cost nothing upstream.

- A refused answer is held at the blocked TTL floor (`HYDRA_CACHE_BLOCKED_MIN_TTL`). One with a TTL of zero, which is how a rebinding answer is usually shaped, is held for that floor too instead of being refused the cache and asked for again every time.
- Keeping the raw answer rather than the refusal means two devices with different block answers each get their own, and turning the guard off needs nothing cleared.
- The prefetcher will not renew an entry the guard would refuse: that spends quota on an answer no device can receive.

**It is cheap.** Only `A`, `AAAA`, `HTTPS` and `SVCB` records are looked at, the question name is compared against the exemptions with one `endswith` over a tuple, and an address whose first octet (or, for IPv6, first digit) cannot be private is passed without being parsed. The check measured about 9 µs on a public answer and 18 µs on a refused one on a busy development machine, where parsing the same message, which the hot path has already paid for, took far longer. `tests/test_rebind.py` holds it under 50 µs and under half of that parse. An exception inside it means the answer goes through unchanged: a failure becomes a DNS answer.

### Settings

**Why it is on by default:** the cost is nil for the names people actually use, and the harm it stops lands on the devices least able to defend themselves: routers, cameras and TVs with admin pages that trust anything on the LAN. A public name that really does point at a private address is rare, and when it happens the log says exactly which name and why.

`HYDRA_REBIND_GUARD=false` turns it off after a restart. `/metrics` carries `hydra_rebind_refused_total`, a single counter, and **Resolver internals** on Overview shows the same count and the allowed suffixes.

## Cache warming

An entry that expires is a miss the next time it is wanted, and a miss spends allowance. The prefetcher renews entries about to expire, but only an entry read at least `HYDRA_PREFETCH_MIN_HITS` times since it was last stored. Demand that recent will ask again, so the renewal costs the query the expiry was going to cost anyway and the answer is never missing in between. A renewal starts the count again from zero, so an answer nobody reads after its renewal is left to expire.

| Setting | Default | Meaning |
|---|---|---|
| `HYDRA_PREFETCH` | on | The prefetcher |
| `HYDRA_PREFETCH_EVERY` | 30 s | How often it runs |
| `HYDRA_PREFETCH_WINDOW` | 90 s | How close to expiry an entry must be |
| `HYDRA_PREFETCH_MIN_HITS` | 4 | Reads needed since last stored |
| `HYDRA_PREFETCH_MAX` | 20 | Renewals per pass |
| `HYDRA_CACHE_WARM` | 50 | Answers to warm at startup |

**Demand is measured per entry and per lifetime, never from the domain's all-time query count.** An all-time count only grows: once a name crossed the threshold it was renewed every TTL forever, whether or not anyone still asked for it, which once had the prefetcher spend 132K queries against 29K saved, taking a month's net saving to zero. Startup warming and restored snapshot entries begin unread, so they are renewed only once clients read them.

Prefetch and warming also skip names that [blocklists](../guides/blocklists.md#how-lists-interact-with-other-features) or app blocks cover for every device.

## Quota saved

Overview shows how many AdGuard queries Hydra has answered itself this month, as a count and as a share of the pooled monthly allowance: "12,480 · 2.1% of allowance". Under it is the split by cause, less what the prefetcher spent. It is also in the Overview payload under `saved`, and in `/metrics` as `hydra_quota_saved_total{cause=…}` and `hydra_quota_prefetch_spent_total`.

### What counts

A query that reached Hydra, would have been forwarded to an AdGuard account, and was answered without being forwarded. There are five causes, and the set is fixed:

| Cause | Answered by |
|---|---|
| `app` | An app block |
| `blocklist` | A Hydra blocklist |
| `rule` | A device rule or schedule |
| `cache` | A live cache entry, including one the rebind guard or CNAME uncloaking then refuses: the refusal is built from the cached answer, so no upstream query was spent on it |
| `coalesced` | Joining an identical lookup already in flight and sharing its answer. Joining one the fallback resolver is answering does not count, since that saves no AdGuard query |

### What does not count

| Not counted | Why |
|---|---|
| Rewrites, local zones, private reverse lookups, the designated resolver answer | Those names have no public answer and are answered so they never reach an upstream, so there was no query to save. Counting them would pad the figure with queries AdGuard would never have billed |
| Stale answers | A stale entry is served only when the upstream failed (the query was already tried) or the device's budget refused the query (it would have been refused anyway) |
| Paused devices, safe search, fallback answers | Each still sends a query somewhere |
| A fresh answer blocked for its CNAME target | The query that fetched the chain was already spent |

### The prefetch offset

Every query the prefetcher or startup warming sends to an AdGuard account is counted against the savings. The headline is `net = saved − prefetch` (never below zero), so the prefetcher can only raise the figure by earning its own queries back in cache hits. The block-address lookup for a device whose block mode names a host is not tracked; it goes through the cache and is rare.

### The month

It is AdGuard's billing month, the UTC calendar month, the same boundary the headroom projection uses. At 00:00 UTC on the 1st every cause and the offset go back to zero. A clock that steps backwards never rolls the month back.

### Surviving a restart

With metrics persistence on (`HYDRA_METRICS_PERSIST`, off by default), no migration is needed: the counts go into the totals object that `hydra_metrics_flush` already upserts into `hydra.metrics` as `saved_month`, `saved_<cause>` and `saved_prefetch_cost`, and `hydra_metrics_load` returns them.

- A load for a different month is ignored.
- A failed load leaves the count at "this run only": the Overview line says "since restart", and flushes leave the `saved_*` keys out, so this run's small number never overwrites the persisted one. Each later flush retries the load first.
- Once a load succeeds, the persisted count is added to what this run has counted, and flushes carry the combined count again.
- A load that succeeds with no `saved_*` keys is authoritative, the same rule the registry follows.

Every other persisted counter follows this too. A flush replaces the stored totals, per-device counts, timeline and domain counts rather than adding to them, so until a load has succeeded it writes only this run's query rows; the first successful load adds the stored values to this run's, and the flush after it carries both.

### Why show it

Headroom tells you how long the allowance lasts. This tells you how much of that headroom Hydra created. It is the one number that says whether the blocklists, the cache and the coalescer are paying for the host they run on.
