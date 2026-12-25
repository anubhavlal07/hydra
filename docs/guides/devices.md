# Managing devices

Add, set up, count, forget and remove the devices that resolve through Hydra, all from the dashboard.

With a [device registry](../getting-started/setup.md#8-optional-add-supabase-for-an-editable-registry-and-history) configured, the device list lives in Postgres (a `hydra` schema in your Supabase project), not in an environment variable. Changing an environment variable needs a restart, and a restart is a DNS outage for every device already using the service.

## Add, rename and delete

| Task | Where in the dashboard | API |
|---|---|---|
| Add | **Devices**, then **Add device** | `POST /api/devices` |
| Rename | **Rename** on the device | `PATCH /api/devices/{device_id}` |
| Delete | **Delete device** on a phone, **Remove** on a wide screen | `DELETE /api/devices/{device_id}` |

- A name is 1 to 60 characters.
- An id is up to 40 lowercase letters, digits and inner dashes, because it becomes a DNS hostname label. It is derived from the name if you do not give one.
- **Deleting a device is how you revoke it.** Its URL stops working immediately.
- Changes are refused (HTTP 503) when device storage is not configured or has not been reachable since startup.
- A device shown from `HYDRA_DEVICES` because the registry could not be read cannot be deleted from the dashboard. Remove it from the variable instead.

## Connect a device

Each device has one token and three addresses (see [Architecture](../explanation/architecture.md#three-addresses-one-identity)). Every device on the **Devices** page has a QR code and a setup page (`https://api.dns.example.com/setup/<token>`) you can open on the device itself.

| Platform | Use |
|---|---|
| Android 9+ | The **DoT hostname** (`<token>.dot.example.com`), in Settings → Network & internet → **Private DNS** → *Private DNS provider hostname*. No app, system-wide, survives reboots. |
| AdGuard apps | The **DoQ URL** (`quic://<token>.dot.example.com`), which is the same hostname over QUIC. |
| Chrome, Edge, Firefox | The **DoH URL** (`https://api.dns.example.com/dns-query/<token>`), in the browser's secure-DNS setting as a custom provider. |
| iOS, iPadOS, macOS | The generated configuration profile, device-wide and apps included. Open the setup page on the device, install the profile, then approve it under Settings → General → VPN & Device Management. |
| Router / whole LAN | Run [`dnsproxy`](https://github.com/AdguardTeam/dnsproxy) on an always-on machine: `dnsproxy -l 0.0.0.0 -p 53 -u tls://<token>.dot.example.com`, then hand that machine's IP out via DHCP. |
| Windows 11 | Native DoH wants a fixed server IP, so use the browser setting or `dnsproxy`. |

Within a few seconds the device's queries show up in the dashboard's query log under its name.

## Set up a device by QR code

Open a device's setup instructions and scan the code. There is no token to type.

| Screen | What you see first |
|---|---|
| Wide | The device card's setup instructions lead with the QR code |
| Phone | **Devices**, a device, **Setup instructions**: **Open setup link** and copy, then the QR code sized to the screen |

The phone layout leads with the link because the dashboard is usually open on the very phone being set up.

The code switches between three targets, each with its text shown and a copy button:

| Target | Contents |
|---|---|
| **Setup link** | `GET /setup/{token}` |
| **Private DNS** | The bare hostname for Android Private DNS |
| **DoH URL** | The DNS-over-HTTPS URL |

A target is left out when the device payload has no value for it. For example, a dashboard ahead of the resolver gets no `setup_url` and drops **Setup link**.

### The setup link

A page with no script and no session that offers the Apple profile, the Private DNS hostname and the DoH URL. It is authenticated by the token, like the profile beside it (`/setup/{token}/hydra.mobileconfig`). It is sent `no-store`, `noindex` and `no-referrer`, so the token in its path is not cached, indexed or passed on. The device payload carries it as `setup_url`.

### Why the codes are built this way

- **The Private DNS code holds a hostname, not a URL.** The Android camera then offers *copy*, and the value pastes straight into Private DNS, which rejects a scheme or a port.
- **The code is always black on white with a four-module quiet zone**, in light, dark, pure black and forced colours. Many scanners cannot read an inverted code, so the two colours are literals rather than theme tokens.
- **Codes are drawn in the browser** as inline SVG, one path per code, from the matrix [`uqr`](https://github.com/unjs/uqr) returns. Nothing leaves the browser, and the token never enters the dashboard's own URL.
- **`uqr` was picked over `qrcode-generator`** because it has no dependencies, ships its own types and ESM, and returns a plain boolean matrix, so the dashboard owns the colours and quiet zone.
- **Tests decode the rendered SVG with `jsqr`**, so an encoder that draws something plausible but wrong cannot pass.

## This month or all time

Every query count shows the current UTC calendar month by default, the same month AdGuard's allowance resets on. A lifetime count says little about how busy a device is now.

One **This month / All time** toggle switches all of these together:

- Device rows and cards
- A device's **Traffic**
- The Overview's queries served
- The Log's device picker

The toggle sits beside the device list, on a device's **Traffic** and on **Resolver detail**. The choice is kept per browser and falls back to **This month**.

### How the counts are kept

| Count | Behaviour |
|---|---|
| Lifetime | Per-device and resolver-wide counters that never reset |
| Month | A tally per device and for the whole resolver, tagged with its `YYYYMM` |
| Top domains per device | Since the resolver started; never persisted |

- A tally rolls over on the first query or read of a new month.
- A persisted tally from an earlier month is dropped on load, not carried in.
- The resolver-wide tally is stored in `hydra.metrics` with the savings counters. The per-device tally needs `supabase/016_device_month.sql`.
- Without that migration, a restart starts each device's month from zero. Lifetime counts are unaffected.
- A dashboard ahead of the resolver, with no month in the payload, shows lifetime counts rather than zeros.

## Forget a device's history

On the device, choose **Forget its query history** (phone) or **Forget history** (wide screen), then confirm. The device keeps resolving. This calls `DELETE /api/query-log?device={device_id}`, which needs `HYDRA_METRICS_PERSIST` and the Postgres registry.

It removes:

- The device's stored query rows in Postgres. They cannot be recovered.
- The device's counters in memory.
- Its unsaved and recent queries in memory, including the live log.

It is recorded in the audit trail like any other change, so nothing removes data quietly.

Memory must be cleared as well as Postgres because every flush writes the resolver's whole in-memory counter set back: deleting only stored rows was undone a minute later. A flush marks rows as written by the exact rows it sent, not by a count, so a forget that lands mid-flush cannot discard another device's unsaved queries.

## Registry safety

Three properties make editing the list at runtime safe.

### Tokens are derived, never stored

A token comes from `HMAC(resolver_secret, id)`, so the registry records only which ids exist. A leaked row leaks nothing, and adding a device creates no new secret.

### The DNS path never touches the database

The list is held in memory. Lookups are a constant-time comparison with no I/O, on both DoH and DoT.

### A failed read never empties the list

If startup cannot reach Postgres, the resolver falls back in this order:

1. The on-disk mirror of the last successful read (`HYDRA_DEVICE_CACHE`).
2. `HYDRA_DEVICES`.

The mirror is rewritten on every successful read, so it is current by construction. `HYDRA_DEVICES` is a hand-maintained copy that goes stale as soon as a device is added from the dashboard.

Every swap of the list (registry, mirror or environment) drops the compiled rules with it, and rewrites restored from the mirror rebuild the reverse-lookup index. A query that lands while the startup read is still failing compiles the device from the seed list; keeping that compile would ignore the rules the mirror then restores.

**A successful read is authoritative, even when empty.** A failed read raises and never reaches the swap, so an empty result means the table really is empty. Serving stale devices then would mean deleting your last device did not revoke it.

## Database schema

`supabase/001_device_registry.sql` creates the registry. The table is in its own `hydra` schema, which is deliberately **not** exposed to PostgREST. The only way in is through `SECURITY DEFINER` functions, each requiring a shared secret that the publishable key does not carry. That first file defines four (list, add, remove, seed); later migrations add more under the same rule.

## Local development

> **Leave `HYDRA_STORE_*` empty for local development.** The registry is durable, so a local run pointed at your server's registry would add and delete real devices.

Seeding is gated behind `HYDRA_STORE_SEED`, off by default. With it on, a run that finds the table empty seeds it from that machine's `HYDRA_DEVICES`, replacing the real names. Locally, devices come from the seed list, and the store is covered by tests against a mocked Supabase.

See [development setup](../getting-started/development.md) and the [configuration reference](../reference/configuration.md).
