# Security model

What protects your devices, your dashboard and your AdGuard accounts.

- **Device tokens are the credential.** They are HMAC-derived from `HYDRA_RESOLVER_SECRET`.
  Hydra never stores them, so rotating that secret revokes every device at once.
- **The dashboard** uses one password, a signed `HttpOnly` cookie, rate-limited login and HSTS.
  Six failed sign-ins lock an address out for 15 minutes, with a global limit of 40 failures in 15
  minutes. For automation, mint read-only [machine tokens](../guides/monitoring.md#machine-tokens)
  from Tools. Only their hash is stored.
- **Public health endpoints** (`/api/health`, `/api/status`) return only a status word, plus the
  uptime on `/api/health`. Detail needs a session.
- **AdGuard passwords** sit in `/etc/hydra-dns/hydra.env` and
  `/var/lib/hydra-dns/accounts.json` (both 0600). They are deliberately never sent to Postgres.
  AdGuard refresh tokens sit beside them in `adguard-sessions.json` (0600).
  A full [backup](../guides/backup-and-data.md) contains them, so protect that file too.
- **The service** runs as an unprivileged user under a hardened systemd unit
  (`ProtectSystem=strict`, `NoNewPrivileges`, capability limited to binding low ports).
- **Hydra refuses queries without a token.** It is not an open resolver unless you set
  `HYDRA_ALLOW_ANONYMOUS=true`. Don't.
- **No OpenAPI schema is published** unless `HYDRA_DOCS` is set.

`tests/test_security.py` fails the build if a new unguarded route appears in the API routers.

To report a vulnerability, open a private security advisory on GitHub rather than a public issue.
