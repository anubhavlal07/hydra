# Pooling

How Hydra makes several free AdGuard accounts behave as one: one filtering policy, a balanced allowance, a safe degraded mode and a per-device ceiling.

## One pooled policy

AdGuard configures filtering per account, but Hydra spreads queries across accounts. A rule present on two accounts out of three blocks a domain on roughly two-thirds of lookups. That looks like a site that loads sometimes, not like a broken rule, and is nearly impossible to attribute.

Accounts configured by hand drift badly. A rule can be present on one and missing from the next, or one account can have filtering switched off entirely, so its share of all traffic is answered unfiltered with nothing reporting it. So pooling the policy is a correctness fix.

The **Rules** tab is built around this:

- It shows agreement between accounts, not per-account values. A per-account answer is not actionable when a query lands on one at random.
- Saving writes the same policy to every account, disabled ones included. There is deliberately no way to edit one account, because a per-account rule *is* the bug.
- The query log has a Block/Allow button on every row. It writes to all accounts at once and drops the answer cache, so the rule applies on the next lookup rather than after the record's TTL.

### If you change `adguard/policy.py`

- **The settings API replaces the whole object.** A `PUT` carrying only the rules resets safe browsing, blocking mode and everything else, so writes are always read-modify-write.
- **Rules are normalised before comparison.** Accounts can hold rules ending in `\r`, pasted from a CRLF file. Without stripping it the page reports drift it can never fix, and rewrites every account on every save.

## Keeping accounts in step

Three mechanisms catch drift without anyone opening the Rules tab.

### Master switches are compared

AdGuard has a switch over all filter lists (`filter_lists_settings.enabled`) and one over user rules (`user_rules_settings.enabled`). An account with every list ticked and the list switch off filters nothing from those lists, and comparing only the ticked lists read it as in sync.

- Both switches are their own rows: `filter lists switch` and `user rules switch`.
- A write that sets filter lists turns the list switch back on, unless it sets the switch explicitly.
- Saving rules from the dashboard, and the Block/Allow button, turn the rules switch back on. A direct API write of rules changes the switch only if it also sends `rules_enabled`.

### A new account adopts the pool's policy first

AdGuard creates an account on its defaults, so it would otherwise answer its share of traffic with different lists and none of the rules. After its device is discovered, and before it joins the rotation, Hydra reads the other enabled accounts and writes what they agree on:

- every setting they all hold the same value for;
- the union of their rules (the same union the query log's Block/Allow writes).

A setting they disagree on is left alone, because guessing would be a policy change nobody made. The drift watch then reports it. The write is read-modify-write, so blocking mode, TTL and everything Hydra does not manage stay as they were.

A failed sync does not fail the add. The account still joins, and the response (`policy_sync`), the log and the audit entry say what went wrong. With no other enabled account there is nothing to copy.

### A background watch compares accounts

It runs every `HYDRA_POLICY_CHECK_S` seconds (default `900`; `0` turns it off).

- It reads each enabled account's settings through the same cached fan-out the Rules tab uses, so it costs management API calls, never DNS allowance, and is never on the DNS path.
- An account that differs from the majority, or a setting with no majority, becomes an attention reason. See [monitoring](../guides/monitoring.md).
- It also re-checks straight after every policy write, and when an account is added or switched back on. That catches an account that refused part of a fan-out write, or came back from being off.

The watch never rewrites an account by itself.

### Repairing drift

Click **Sync accounts** on the Rules tab (`POST /api/policy/sync`). It takes, for each setting, the value a majority of the enabled accounts hold, plus the union of their rules, and writes that to every account, disabled ones included, exactly as a Save would.

A setting with no majority is returned as `left` for a person to decide. The sync is audited as `policy.sync`, recorded as a policy version and drops the answer cache.

## Balancing the pool

A battery management system does not drain the fullest cell first. It bleeds charge from the cells that are ahead and pushes current into those behind, so the pack reaches empty together. A pack is dead when its **first** cell is dead, and whatever is left in the others was paid for and never used.

A pool of free accounts is the same: it is spent when the first account hits its monthly limit, and quota left on the others is wasted.

### How weight is computed

Each account's state of charge is `used / limit`. The target is the **most-used** account, and each account's share of the next queries is proportional to how far it sits below the target:

```
weight = limit x (floor + (target - used/limit))
```

With four equal accounts at 3%, 12%, 50% and 90%:

| Account | Used | Share of traffic |
|---|---|---|
| a | 3% | **42.1%** |
| b | 12% | **37.8%** |
| c | 50% | **19.6%** |
| d | 90% | **0.5%** |

- The emptiest account is served hardest, priority runs strictly `3% > 12% > 50% > 90%`, and the one in front is throttled to a trickle until the rest catch up.
- As deficits close, shares even out. Once the pack is level, weight is just `limit x floor`, so traffic splits **in proportion to each account's limit** and the fractions rise in lockstep.
- That second regime matters: an even split across a 300k account and a 50k account pulls them apart again, because the same number of queries is a six times bigger bite out of the smaller one.

### What it is worth

Starting from 3/12/50/90 on four 300k accounts, quota still unused when the first account dies:

| Strategy (`HYDRA_STRATEGY`) | Wasted |
|---|---|
| `balanced` (default) | **0.8%** |
| `least_used` | 0.8% |
| `quota_weighted` | 5.0% |
| `round_robin` | 84.5% |

`round_robin` splits evenly regardless of state, so the account that started at 90% hits its limit after 30k queries while the one at 3% is still at 12%. Four accounts give barely more than one account's worth of DNS.

### Why not always pick the emptiest account?

`least_used` balances just as well (it is bang-bang control, which is time-optimal), but sends *every* query to one account until it ties with the next. Over 2000 queries on a mildly uneven pack, `least_used` put all 2000 on one account; `balanced` never ran more than 2 in a row. One account then owns all the latency and every failure mode, the others go cold, and a broken one is not discovered until it is needed. `balanced` gets the same convergence through a smooth weighted rotation.

### The floor

`HYDRA_BALANCE_FLOOR` (default `0.01`, between 0 and 1) is the share the most-used account keeps while the others catch up, as a fraction of its own limit. The leader is throttled, not frozen.

| Floor | Effect |
|---|---|
| `0` | Freezes the leader until the pack is level. Strands 0.8%. |
| `0.01` | Still takes roughly 1 query in 170, enough to keep its connection warm and prove it authenticates. Strands 0.8%. |
| `0.02` | Waste rises to 1.5%. |
| `0.05` | Waste rises to 13.3%: a leader that keeps moving is a target the others never reach. |

### Who gets a share

- Benched, out-of-quota and switched-off accounts get none. An account counts as out of quota at 99.5% used, and a `429` marks it spent at once.
- An account whose limit is not yet discovered gets the average weight of the others, so a new account joins at a sane rate, not at zero or at everything.
- The balancer reads `used` from AdGuard's own counter, refreshed every `HYDRA_LIMITS_REFRESH` seconds (default `300`) and incremented locally in between, so it corrects against the authoritative number.
- Cache hits never reach an upstream and never count, so cache and balancer compose.

### What the Accounts page shows

| Figure | Meaning |
|---|---|
| **Share of traffic** | The split of the *next* queries over accounts currently taking them (`UpstreamPool.shares()`), renormalised to 100%. |
| **Queries routed here** | A cumulative count, shown as an absolute number so it cannot be mistaken for a live split. |

A share derived from cumulative counters cannot move when an account leaves the rotation, because its counter freezes but stays in the denominator. Switch off the account taking 42% and the other three would keep reading 29/22/7 while carrying 50/38/12.

The page lists enabled accounts first, least used first (by query count used), so it reads roughly as who is taking the load. An account with no reported allowance sorts after those that have one, because zero there means *unknown*, not *empty*.

## Running dry

Free accounts run out. That is the designed-in failure mode, so it is handled as a state, not an error.

### What happens

- **Ready means an account can actually answer:** enabled, not benched and not out of quota. It once meant only that a DoH URL existed, so `/api/health` returned `"status":"ok"` through a total outage while the monitor stayed green.
- `/api/health` returns **`degraded`** when accounts have upstreams but none can answer, so a keyword monitor on `"status":"ok"` alerts with no extra configuration. If no account has ever obtained an upstream, it returns `starting`.
- A query with an [expired answer](#stale-answers) in the cache gets that answer. Any other query goes to `HYDRA_FALLBACK_DOH` (Quad9 by default) so devices keep resolving. The fallback also takes such a query when every account fails it. Quad9 is used because it still blocks malware and phishing: you lose ad-blocking, not all protection. **Your devices resolve unfiltered in this state.** Set the variable empty to fail hard instead.
- Fallback answers are never cached, so filtering resumes the instant an account recovers.
- The Overview shows a red banner naming the resolver that is answering.

A listener that never came up is degraded too. If `HYDRA_DOT_ENABLED` or `HYDRA_DOQ_ENABLED` is on and that listener is not running, `/api/health` says `degraded` and `/api/status` says `attention`. Devices pointed at it have no way in, and one keyword monitor should say so without a second monitor per port.

### Stale answers

Expired answers are kept for `HYDRA_CACHE_STALE_WINDOW` seconds past expiry (a day by default). One is served in two cases:

- No account can answer. The accounts are tried first, and the expired answer is used **before the fallback**, which is not asked. A filtered answer that is slightly old is better than a fresh unfiltered one.
- A device is over its hourly budget.

A working account always refreshes an expired answer. The fallback handles only names with no expired copy.

This is what RFC 8767 calls serving stale. It costs no allowance.

- The stale copy is given a `HYDRA_CACHE_MIN_TTL` lifetime (default `30`), so the device comes back promptly for a real answer.
- It is counted separately on the dashboard and labelled `stale (upstream)` or `stale (budget)` in the query log, so it is never mistaken for a fresh one.

### Recovery

A fallback can starve the recovery path: if it answers everything, benched accounts are never retried and nothing resets their cooldown. This shipped once and was fixed:

- the spent path is `[fallback, *accounts]`, not the fallback alone;
- a successful quota refresh clears the cooldown;
- `MAX_COOLDOWN_S` is 120s, since a fallback makes retrying a dead upstream cheap.

Recovery is bounded by that cap, measured at 118s worst case.

## Per-device hourly budget

A token is 80 bits and unguessable, but a device going wrong behind a valid one (an app in a retry loop, a phone that leaves the house with the token on it) can spend the whole pooled allowance. The first sign used to be `/api/status` reporting that the pool was projected to run out.

`HYDRA_DEVICE_HOURLY_BUDGET` caps **upstream** queries per device per rolling hour. It is **off by default** (`0`).

### Setting it

A ceiling that fires on a device that was only busy is worse than none, and the right number depends on your devices. Read the per-device figures on the dashboard for a week, then set it comfortably above the noisiest device's worst hour.

A device can carry its own ceiling, set from its screen (`PUT /api/devices/{device_id}/budget`, `hourly_budget` up to 1,000,000) and stored beside its rules. A television that should ask for a few hundred names an hour and a laptop that legitimately asks for thousands need very different numbers; one global figure loose enough for the laptop is useless for the television.

| Device ceiling | Default | Result |
|---|---|---|
| set | any | the device's ceiling |
| not set | set | the default |
| not set | `0` | unlimited |

### What counts

- Cache hits, device-rule blocks, rewrites and safe-search substitutions touch no account on the device's behalf, so they are never counted or refused.
- Only a query about to be bought from upstream is counted. It is a budget on spend, not curiosity.
- A [paused](../guides/filtering.md#pausing-filtering) device's queries count too, although the fallback answers them.

### How the hour is counted

Each device has sixty one-minute counters, and the ceiling is compared with their sum. Spend climbs as names are bought and falls only when the minute that bought them is more than an hour old. Lowering a ceiling does not hand back what was spent. The counters live in memory, so a restart clears them.

An earlier build used a continuously refilling token bucket. Its reported figure fell while a device sat idle, because the number was unreplenished capacity, not spend, and it would have gone on selling a device over a 5,000 ceiling roughly a name a second for ever.

### When a device runs out

- It gets a stale answer if one exists, and `SERVFAIL` if not: never a silent block and never a lie.
- `SERVFAIL` is the one failure a client has a way out of: it falls through to its secondary resolver, which is why you should [set one](../getting-started/setup.md). A paused device gets `SERVFAIL` with no stale attempt.
- The breach becomes an attention reason naming the device within the minute, so you need not find it in the log. The public `/api/status` shows only that attention is needed.

### What the dashboard reports

Reporting follows the device registry, not the traffic. A ceiling appears on the device's screen the moment it is set, at nothing spent, and clearing it clears its figures. Counters are reconciled with the registry when the report is built and when a query is answered, so a removed ceiling stops being enforced without a restart.
