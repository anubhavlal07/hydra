# Setup

Take a new install from nothing to a device resolving through Hydra.

To try it on your laptop first, see [Development](development.md#run-it-locally).

## What you need

| | |
|---|---|
| **AdGuard DNS accounts** | Two or more free accounts at [adguard-dns.io](https://adguard-dns.io). **Two-factor authentication must be off**, because Hydra signs in with the OAuth password grant. |
| **A Linux server** | Ubuntu 24.04 (Python 3.11+ is required, and 22.04 ships 3.10), a public IPv4 address, and ports 443/tcp, 853/tcp and 853/udp reachable. 1 GB of RAM is enough. Any VPS works, including the Oracle Cloud Always Free micro instance. |
| **A domain** | You will use three names under it, for example `api.dns.example.com`, `dot.example.com` and `*.dot.example.com`. |
| **A wildcard TLS certificate** | `deploy/install.sh` issues one from Let's Encrypt using a **Cloudflare** DNS API token. With another DNS provider, [issue it yourself first](../../deploy/README.md#using-a-dns-provider-other-than-cloudflare). |
| **A static host** for the dashboard | Netlify (config included), Cloudflare Pages, GitHub Pages, Vercel, S3, or nginx on the same server. |
| *Optional:* **Supabase** | A free project gives you an editable device registry and stats, audit and query history that survive restarts. Without it, devices come from `HYDRA_DEVICES` and the dashboard cannot add or remove them. |

The steps below use these example names. Replace `example.com` with your own domain everywhere.

| Purpose | Example |
|---|---|
| Dashboard | `https://dns.example.com` |
| API and DoH | `api.dns.example.com` |
| DoT/DoQ base | `dot.example.com` (devices use `<token>.dot.example.com`) |

## 1. Create the AdGuard accounts

Sign up for two or more free accounts, each with its own email address, and leave two-factor
authentication off. You do not need to create devices or servers in them. Hydra creates its own
`Hydra DNS` device in each account the first time it signs in.

## 2. Create the server

Any Ubuntu 24.04 VPS with a public IPv4 address works. In your provider's firewall (security
group, NSG, firewall rules), allow inbound **22/tcp, 443/tcp, 853/tcp and 853/udp**. 853/udp is
DoQ and needs its own rule. See [the two firewalls](../../deploy/README.md#firewalls-there-are-two).

> On Oracle Cloud Always Free, pick **Canonical Ubuntu 24.04** (not Minimal) on the
> `VM.Standard.E2.1.Micro` shape, and add the ports to the instance's Network Security Group or
> the subnet's Security List.

## 3. Point DNS at the server

Create three records. All of them must be **DNS-only**: on Cloudflare that means a grey cloud,
not orange. A proxy breaks DoT completely and would terminate HTTPS where the certificate is not.

| Name | Type | Value |
|---|---|---|
| `api.dns.example.com` | A | server IP |
| `dot.example.com` | A | server IP |
| `*.dot.example.com` | A | server IP |

The same `*.dot` record serves DoT and DoQ.

## 4. Get a DNS API token for the certificate

A wildcard certificate needs a DNS-01 challenge. On Cloudflare, go to **My Profile → API Tokens
→ Create Token → Edit zone DNS** and scope it to your zone. Copy the token.

## 5. Run the installer

```bash
ssh ubuntu@<server-ip>
git clone https://github.com/anubhavlal07/hydra.git
cd hydra

sudo HYDRA_DOMAIN=dot.example.com \
     HYDRA_API_DOMAIN=api.dns.example.com \
     HYDRA_DASHBOARD_ORIGIN=https://dns.example.com \
     HYDRA_COOKIE_DOMAIN=.example.com \
     CF_API_TOKEN='<token from step 4>' \
     bash deploy/install.sh
```

The installer:

- Installs Python, certbot and a service user.
- Builds a virtualenv in `/opt/hydra-dns`.
- Issues the certificate and installs a renewal hook.
- Writes `/etc/hydra-dns/hydra.env`, with both secrets already generated.
- Opens the host firewall (`ufw` or iptables).
- Installs the hardened `hydra-dns` systemd unit.
- On small machines, also adds swap and caps the journal.

It stops before starting the service, because your AdGuard credentials are not filled in yet.
The [server runbook](../../deploy/README.md#installer-inputs) lists every installer input.

## 6. Fill in the secrets and start

```bash
sudo nano /etc/hydra-dns/hydra.env
```

Set the following:

```dotenv
HYDRA_DASHBOARD_PASSWORD=<what you will type to sign in>
HYDRA_ADGUARD_ACCOUNTS=[{"label":"alpha","username":"a@example.com","password":"…"},{"label":"bravo","username":"b@example.com","password":"…"}]
```

Then start it and check it:

```bash
sudo systemctl restart hydra-dns
sudo systemctl status hydra-dns
curl https://api.dns.example.com/api/health      # {"status":"ok",...}
```

> **Back up `HYDRA_RESOLVER_SECRET`.** Every device address is derived from it. Lose it or
> change it, and every phone and router has to be set up again.

## 7. Deploy the dashboard

The dashboard is a static Next.js export. It needs one build-time variable, which points at your
API:

```
NEXT_PUBLIC_API_BASE=https://api.dns.example.com
```

**Netlify** (config included): import the repository, add the variable above under *Site settings
→ Environment variables*, and in `netlify.toml` replace `https://api.dns.example.com` in the
`Content-Security-Policy` line with your API URL. The build settings (`base = "dashboard"`,
publish `out`) are already in the file. Add `dns.example.com` as the site's custom domain.

**Any other static host:**

```bash
cd dashboard
npm ci
NEXT_PUBLIC_API_BASE=https://api.dns.example.com npm run build
# upload dashboard/out/
```

Configure the host to:

1. Fall back to `/index.html` for unknown paths (SPA routing).
2. Never cache `/sw.js` or `/manifest.webmanifest`.
3. Ideally, send the security headers listed in `netlify.toml`.

Add the DNS record your host asks for, usually a CNAME for `dns.example.com`.

The dashboard's origin must match `HYDRA_CORS_ORIGINS`, and the dashboard and API hosts must
share the parent domain in `HYDRA_COOKIE_DOMAIN`, or sign-in will not stick.

## 8. (Optional) Add Supabase for an editable registry and history

1. Create a free project at [supabase.com](https://supabase.com).
2. In the SQL editor, run every file in `supabase/` **in order**, from `001` to `017`. Each file
   redeclares the functions it touches, so skipping one leaves the registry half-shaped.
3. Insert a long random secret. Hydra presents it on every call, and the database functions
   refuse anything without it:

   ```sql
   insert into hydra.config (key, value) values ('api_secret', '<long random string>');
   ```

4. Add the following to `/etc/hydra-dns/hydra.env`, then restart:

   ```dotenv
   HYDRA_STORE_URL=https://<project-ref>.supabase.co
   HYDRA_STORE_KEY=<publishable / anon key>
   HYDRA_STORE_SECRET=<the secret from step 3>
   HYDRA_STORE_SEED=true            # first start only; remove it afterwards
   HYDRA_METRICS_PERSIST=true       # keep stats across restarts
   HYDRA_AUDIT_PERSIST=true         # keep the audit log
   ```

The installer already writes some of these keys with empty or `false` values. Edit those lines
rather than adding duplicates.

The publishable key grants nothing on its own. Every table sits in a private `hydra` schema
behind `SECURITY DEFINER` functions that check the secret.

## 9. Sign in and finish

1. Open `https://dns.example.com` and sign in.
2. Open **Accounts** and check every account is signed in and showing quota.
3. Open **Rules** and press **Sync accounts** so every account carries the same policy (new
   accounts start on AdGuard's defaults).
4. Open **Devices**, add your first device and [connect it](../guides/devices.md#connect-a-device).

## Set a secondary resolver on every device

A certificate renewal is picked up in place, but a deploy, a reboot or the server being down
still interrupts service. A second resolver lets a device carry on.
`dns.adguard-dns.com` is a natural choice: the same kind of filtering, without the pooled quota.

## Monitors

Point an uptime monitor at two endpoints, each a **keyword** check that alerts when the keyword
is absent.

| Endpoint | Keyword | Catches |
|---|---|---|
| `/api/health` | `"status":"ok"` | The resolver being down, up but unable to answer (`degraded`), or a DoT/DoQ listener that is enabled and never came up |
| `/api/status` | `"state":"nominal"` | Problems that are not yet an outage: an account that cannot sign in or has spent its allowance, or the pool projected to run out within `HYDRA_QUOTA_WARN_DAYS` |

Both are public and return only that word; the reasons need a session and appear on the Overview.
Neither can see a listener that started fine while something outside the server drops the port.
That is a firewall failure, seen from outside as a timeout rather than a refusal.

## Next

- [Operations](../guides/operations.md)
- [Configuration](../reference/configuration.md)
