# Operations

Everyday tasks, upgrades and what to check when something is wrong. The
[server runbook](../../deploy/README.md) has the server details.

## Day-to-day use

You can do almost everything from the dashboard, and none of it needs a restart:

- **Add or revoke a device:** Devices. Deleting a device revokes all three of its addresses at
  once. See [Devices](devices.md).
- **Block or allow a domain:** press Block/Allow on any row in the query log, or open the domain
  sheet for one domain across every device. See
  [the domain sheet](../explanation/dns-behaviour.md#the-domain-sheet-one-domain-every-answer).
- **Add capacity:** Accounts → Add. Hydra signs in before saving, adds the account to the pool
  live, and writes the pool's policy to it. See [Accounts](accounts.md).
- **Pause filtering for one device:** open the device and pick a duration. The pause lapses on
  its own. See [Filtering](filtering.md#pausing-filtering).
- **Back up:** Tools → Backup and restore. See [Backup and data](backup-and-data.md).

Server-side commands:

```bash
sudo systemctl reload hydra-dns        # re-read the certificate, no outage
sudo systemctl restart hydra-dns       # after editing hydra.env
sudo journalctl -u hydra-dns -f        # logs
sudo certbot renew --dry-run           # prove renewal works
```

## Upgrading

The installer requires the same four settings on every run, so pass them again:

```bash
cd /opt/hydra-dns
sudo HYDRA_DOMAIN=dot.example.com \
     HYDRA_API_DOMAIN=api.dns.example.com \
     HYDRA_DASHBOARD_ORIGIN=https://dns.example.com \
     HYDRA_COOKIE_DOMAIN=.example.com \
     bash deploy/install.sh
```

The installer is idempotent. It resets `/opt/hydra-dns` to the latest `main` (local edits there
are lost), rebuilds the virtualenv, keeps every value already in `hydra.env`, and appends only
settings that are new.

If a release changed `install.sh` itself, run it twice: bash keeps executing the copy it started
with. If you use Supabase, apply any new `supabase/NNN_*.sql` files before restarting.

A restart is a short DNS outage on every device. See
[set a secondary resolver](../getting-started/setup.md#set-a-secondary-resolver-on-every-device).

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Works on the server, **times out** from outside | Your cloud firewall is dropping the port. A *refused* connection means the service is down; a *timeout* means a firewall. Check both the provider firewall and the host firewall. |
| Android says "Couldn't connect" to Private DNS | `*.dot` is proxied (orange cloud), 853/tcp is blocked, or the certificate does not cover `*.dot.example.com`. Test with `kdig +tls @<token>.dot.example.com example.com`. |
| Dashboard says it cannot reach the API | `NEXT_PUBLIC_API_BASE` was wrong at build time, `HYDRA_CORS_ORIGINS` does not match the dashboard origin exactly, or the CSP `connect-src` still points at `example.com`. |
| Sign-in succeeds, then shows signed out | `HYDRA_COOKIE_DOMAIN` is not a parent of both the dashboard and API hosts. |
| An account shows "cannot sign in" | Wrong password, or two-factor authentication is on for that AdGuard account. |
| `/api/health` says `degraded` | No account can answer, either because all of them are spent or because AdGuard is unreachable. Devices still resolve through the fallback, **unfiltered**. Check Accounts. A DoT or DoQ listener that is enabled but not running also reports `degraded`. |
| A paused device is still filtered | The fallback resolver is unreachable from your server, so paused queries go through the pool. Some hosts cannot reach Quad9; set `HYDRA_FALLBACK_DOH=https://cloudflare-dns.com/dns-query`. |
| A site is blocked on some lookups but not others | Accounts disagree on policy. Press **Sync accounts** on Rules. |
| Small queries work, large ones hang | ICMP "fragmentation needed" (type 3 code 4) is blocked. Allow it in the cloud firewall. |
