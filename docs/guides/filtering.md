# Filtering per device

Block or allow names for one device, pause filtering, schedule rules by hour and apply safe search.

## Rules for one device

Set them on the device's screen (`PUT /api/devices/{device_id}/rules`).

- One domain a line, covering everything under it. `@@` in front makes an exception.
- They apply the moment they are saved. The resolver holds them compiled rather than re-parsing per query.
- They live in the device registry beside the device and are mirrored into the on-disk cache with it.

Every query reaches AdGuard as one device per account, so a rule written there applies to every device. Hydra is the only thing in the chain that knows which device asked. It checks the rule against the device id carried by the token or SNI, before the cache and any upstream. The television can lose `tracking.tiktok.com` while the laptop keeps it, the answer never leaves the box, and it costs no allowance.

### Rewrites

`HYDRA_REWRITES` seeds a few name-to-address rewrites. Once device storage is configured they live in the registry and are managed from the dashboard (`/api/rewrites`). A NAS or printer has no business being resolved on the internet, and should not need an env edit and restart.

## Pausing filtering

Press **Pause filtering** on a device's screen and choose 15 minutes, an hour or four (`POST /api/devices/{device_id}/pause`; `DELETE` resumes early). The API accepts 1 to 480 minutes.

Pausing stops the device's rules, the schedules covering it, the Hydra blocklists and app blocks reaching it, and its safe search, then they return on their own. Its budget, block answer and address are unchanged.

While paused:

- The device skips the cache and in-flight coalescer and is answered by the non-AdGuard fallback (`HYDRA_FALLBACK_DOH`, Quad9 by default, which blocks only malware). Pausing Hydra's rules alone would not be enough: AdGuard's blocklists would still block its telemetry and ad hosts, and the shared cache would hand it block answers fetched for others.
- Its answers are not cached, so nothing unfiltered reaches another device, and the fallback spends no AdGuard quota.
- If the fallback is unreachable or not configured, the query goes to the pool: filtered, but answered.
- The query log labels fallback answers `paused → fallback`.

A benched fallback is skipped rather than tried on every paused query. Trying it cost a full timeout each time and grew its failure streak until the doubled cooldown (`2**n`) overflowed a float past about a thousand failures, turning every paused query into `SERVFAIL` until a restart. Doubling now stops at `MAX_DOUBLINGS`, well past where `MAX_COOLDOWN_S` caps it.

The pause lives only in memory, by design:

- one dictionary lookup on the hot path, no writes, no column or migration;
- a restart ends it, so every failure mode is *filtering back on*, never a device left unprotected by a row not cleaned up;
- nothing polls it and no timer fires; a lapsed pause is noticed the next time anything asks.

A pause is not a device setting, so it works even on a read-only fleet from `HYDRA_DEVICES`. Both ends are audited, as `device.pause` and `device.resume`.

## Schedules

A schedule is a list of names, the device tags it reaches, and the hours it applies. It covers cases like "TikTok is fine after school and not at midnight", which is a rule about a device *and a time*.

### Create one

1. Name it and list the names (same syntax as device rules, up to 200).
2. Pick tags. `kids` means every device tagged `kids`, and a new tablet inherits the set the moment it is tagged. Picking none reaches every device.
3. Pick days and hours, then Save (`PUT /api/rule-groups/{group_id}`).

Because a tag no device carries does nothing silently (typing `personal` where devices say `phone`), the editor offers the tags devices actually carry as buttons, shows chosen ones, and still accepts an unused tag for a device not tagged yet. Below them it says what the schedule reaches, and a schedule matching no device is marked `no devices` in the list.

### The on/off switch

On an existing schedule the switch saves immediately, like other switches, so it does not look broken by only editing a draft. It sends the stored schedule with only `enabled` changed, so it never commits half-typed edits; those wait for Save. For a new schedule the switch waits for Save.

### Times and days

| Setting | Meaning |
|---|---|
| No times | All day |
| No days | Every day |
| End before start | Wraps midnight: `22:00` to `07:00` on `Mon` starts Monday night and lifts Tuesday morning. It only spills out of a selected day. |

`HYDRA_TIMEZONE` decides whose midnight it is. It defaults to UTC, which is probably not what you want.

Hours are picked from Hydra's own hour and minute lists, not the browser's time field. That field follows the OS clock, so on a 12-hour phone `12:00 PM` is noon: a "Night" schedule meant to start at midnight can be saved as `12:00`–`05:00` and block seventeen hours a day instead of five. The list now names `12 AM · midnight` and `12 PM · noon`, a line under the picker states the window before Save (`noon → 5 AM next day · 17 hours`), and lists show hours the same way (`10 PM–7 AM`, `midnight–5 AM`). The stored value is `HH:MM` on a 24-hour clock.

The zone data comes from `tzdata`, a dependency because schedules are checked per query. Relying on the host's copy would behave differently on a full Ubuntu image, a slim container and a Windows dev box, and fail silently: `ZoneInfo` raises, the code falls back to UTC, and a 22:00 bedtime fires at 03:30. `/api/rule-groups` therefore reports the *effective* zone, so a fallback shows in the dashboard as `Times are UTC`.

### How schedules are applied

- Checked where device rules are: against the asking device, before the cache and any account. A blocked name costs no allowance and leaves other devices alone.
- The device's own rules and every schedule reaching it are merged, and `@@` in any of them makes an exception.
- Which schedules are in force is recomputed at most every twenty seconds, and each device's composed rule set is cached until that changes. The hot-path cost is a set membership test, the same during a schedule as outside one.

## Safe search

Switch **Safe search** on for a device. Search engines publish stand-in hosts that serve the same names with their own filtering, each with a certificate valid for the original name. That is why this works over HTTPS where pointing a domain at a block page does not.

Hydra resolves the stand-in and answers under the name that was asked for, so the browser opens TLS with the original name in SNI and accepts the certificate. Nothing is installed on the device and it cannot be turned off from the browser.

| Platform | Stand-in host |
|---|---|
| Google, including country domains | `forcesafesearch.google.com` |
| YouTube | `restrictmoderate.youtube.com` |
| Bing | `strict.bing.com` |
| DuckDuckGo | `safe.duckduckgo.com` |
| Pixiv | `safe.pixiv.net` |

- Applies to `A` and `AAAA` queries, with a TTL of `HYDRA_SAFE_SEARCH_TTL` (default 300 seconds).
- The stand-in is cached under its own name, so the answer is shared between devices while substitution stays per device.
- A device rule still wins: a name blocked outright stays blocked.
- If the stand-in cannot be resolved, the query is resolved normally, unfiltered by safe search.

### Let one platform out

With safe search on, the device lists each platform with its own switch. Useful for YouTube, whose Restricted Mode hides every comment section and many ordinary videos. A platform switched off resolves normally on that device.

The choice is stored as `safe_search_skip` (platforms left alone), so an untouched device has an empty list and filters everything. A policy write omitting the field keeps the stored value, so switches that only send safe search and block mode never undo it.

### Account-level switches override this

AdGuard's parental control has `youtube_safe_search_enabled` and `engines_safe_search_enabled`. When on, they apply to every device and outrank Hydra's setting. With YouTube's on, the account answers `youtubei.googleapis.com` with `restrictmoderate.youtube.com` itself, so a device let out of YouTube safe search still gets Restricted Mode on queries reaching that account. If only some accounts have it on, comments vanish on a share of videos.

Both are on the Rules page as **YouTube restricted mode** and **Search engine safe search**. They are written to every account read-modify-write, like parental control, and disagreement shows as drift. **Leave both off to let each device's safe search decide.**

## Blocking categories of site

Whole categories are a blocklist job.

| Scope | Use |
|---|---|
| Every device | **Parental control** on the Rules page (AdGuard's category filter). It cannot be per device: it is an account setting and a query goes to whichever account has allowance. |
| One device or tag | Leave Parental control off and subscribe to a category list as a [Hydra blocklist](blocklists.md) aimed at that tag. It is checked before the query reaches an account. |
| A handful of names | Device rules. |

## How AdGuard blocks are recognised

AdGuard answers its own blocks with its own host addresses, not only `0.0.0.0`, so those count as blocked too (`HYDRA_BLOCK_SENTINELS`, default `0.0.0.0`, `::`, `94.140.14.35`, `94.140.14.36`). Without that every such block read as allowed and the block rate was wrong. They are matched by value, not spelling, because one address arrives written several ways.
