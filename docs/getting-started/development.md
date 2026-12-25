# Development

Run Hydra locally and check a change.

## Run it locally

You can run the whole stack on a laptop to see the dashboard. Local mode runs DoH only, with no
TLS.

```bash
git clone https://github.com/anubhavlal07/hydra.git
cd hydra

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

cp .env.example .env
```

Edit `.env` and set at least these values:

```dotenv
HYDRA_ADGUARD_ACCOUNTS=[{"label":"main","username":"you@example.com","password":"…"}]
HYDRA_DASHBOARD_PASSWORD=pick-something
HYDRA_RESOLVER_SECRET=<python -c "import secrets; print(secrets.token_urlsafe(32))">
HYDRA_SESSION_SECRET=<another one>
```

To try it without AdGuard credentials, give an account a `doh_url` and Hydra will forward to it
directly (only the quota figures go missing):

```dotenv
HYDRA_ADGUARD_ACCOUNTS=[{"label":"test","username":"x","password":"x","doh_url":"https://dns.quad9.net/dns-query"}]
```

Start the API and resolver. It reads `.env` itself, so there is nothing to export. Do not
`source` the file: a shell strips the quotes from the JSON.

```bash
PYTHONPATH=src python -m hydra_dns.serve          # http://localhost:8080
```

On Windows PowerShell:

```powershell
$env:PYTHONPATH = "src"; python -m hydra_dns.serve
```

For reload on code changes, run `python -m uvicorn hydra_dns.main:app --app-dir src --reload --port 8080`.

In a second terminal, start the dashboard:

```bash
cd dashboard
echo "NEXT_PUBLIC_API_BASE=http://localhost:8080" > .env.local
npm install
npm run dev                         # http://localhost:3200
```

Sign in with `HYDRA_DASHBOARD_PASSWORD`. To send a query through it, copy a device's DoH URL
from the Devices page:

```bash
curl -s "http://localhost:8080/dns-query/<token>?name=example.com&type=A"
```

- The service worker is registered only in production builds, so a development page never serves a
  cached copy of another build.
- **Leave `HYDRA_STORE_*` empty** unless you have a separate database for development. See
  [Devices](../guides/devices.md#local-development).

## Check a change

```bash
python -m pytest                          # resolver tests
python -m ruff check src tests
python -m ruff format --check src tests

cd dashboard
npm ci
npx tsc --noEmit && npm run lint && npm run test && npm run build
```

`bash scripts/check.sh` runs all of it, and GitHub Actions runs the same checks on every push to
`main` and every pull request (`.github/workflows/ci.yml`).

## What the tests cover

The suite covers what is invisible until it matters:

- TTL rewriting, DO-bit cache keying, negative caching from the SOA minimum
- quota-weighted selection, circuit-breaker backoff and recovery, the fallback and what readiness means
- policy drift and the whole-object write, account add/remove including a refused password, merging when accounts disagree
- the full DoH surface end to end
- registry failure modes (a failed read must never empty the device list)
- every route's method surviving a CORS preflight
- the cache snapshot round trip, including an entry that expired while the process was down
- in-flight coalescing under real concurrency, a device budget that never charges for a cache hit, a certificate swapped under a live listener
- **DoT and DoQ over real handshakes**, with a generated wildcard certificate, real SNI and real RFC 7858 and RFC 9250 framing, because what matters in those protocols is exactly what a mock would paper over

Dashboard tests are described in [Dashboard](../explanation/dashboard.md#tests).

## Layout

```
src/hydra_dns/          FastAPI app, resolver, AdGuard client and pool manager
  resolver/             DoH, DoT, DoQ listeners, cache, upstream selection, metrics
  adguard/              OAuth, management API client, policy sync
  api/                  dashboard API routes
dashboard/              Next.js static dashboard (PWA)
supabase/               optional Postgres schema, applied in order
deploy/                 installer, systemd unit, certificate renewal hook
tests/                  pytest suite
```

## Contributing

Issues and pull requests are welcome. Before opening a pull request:

1. Run `bash scripts/check.sh`. CI runs the same checks.
2. Add tests for behaviour changes. The suite deliberately covers the failure paths (an empty
   pool, an unreachable registry, an expired certificate), so please keep it that way.
3. If you add an HTTP method to a route, add it to `CORS_METHODS` in `src/hydra_dns/main.py`.
   `tests/test_security.py` checks this.
4. Keep the resolver path lean. The process *is* the resolver, so heavy dependencies and slow
   startup cost DNS availability.
5. The source has no comments. Explanations go in `docs/`, in `deploy/README.md`, or in the
   commit message.
