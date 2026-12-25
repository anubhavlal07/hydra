# Accounts

Add, remove and switch AdGuard accounts from the dashboard, without restarting the resolver.

Changes need `HYDRA_ACCOUNTS_FILE`. On an env-only pool there is nowhere to write, so Add, Remove and the on/off switch are not offered.

## Add an account

Add it on the Accounts page (`POST /api/accounts` with `username`, `password` and an optional `label`).

What happens:

1. Hydra signs in to AdGuard before storing anything, so a typo fails in front of the person who typed it, not as a permanently failing row with the reason buried in a log. An address already in the pool is refused.
2. The account joins the live pool and discovers its upstream inline. There is no restart: the process *is* the resolver, so restarting would be a short DNS outage on every device.
3. Hydra uses the account's `Hydra DNS` device, creating it if missing. If it cannot create one, it borrows an existing device, and that device's AdGuard statistics then include Hydra traffic.
4. Before the account takes traffic, Hydra writes to it the policy the other enabled accounts agree on. The response's `policy_sync` says what was written, what was left because the pool disagrees, and any error. See [keeping accounts in step](../explanation/pooling.md#keeping-accounts-in-step).

### Names

An account is named by callsign, not by address. It takes the first free NATO callsign (`alpha`, `bravo`, … `zulu`, then `alpha2`) unless you type a label (lowercase letters, digits or dashes, up to 24 characters).

Labels appear in the query log, audit trail and metrics, where an email fragment leaked the address and said nothing about which account it was. A stored label still in the old email-derived form is renamed on load and saved; hand-picked labels are left alone. Query-log rows written before the rename keep the old name.

## Turn an account off

Use the switch on the account card (`PATCH /api/accounts/{label}` with `enabled`). Use it when an account is rate-limited, throttled or slow, instead of deleting and re-adding it, which means re-entering the password and re-provisioning the device.

The balancer then offers it no queries, not even as the last resort a benched account still is. Traffic moves to the others on the next lookup; nothing restarts and no cached answer is invalidated.

Off is not removed:

| While off | Why |
|---|---|
| Policy, rule and safe-search writes still reach it | AdGuard's settings API replaces the whole object, so a gap is drift you only find on switching it back on. Re-syncing later would trade a few API calls, which are not scarce, for a window of inconsistent filtering. |
| It stays signed in and keeps its allowance figure | The card stays truthful, and switching it on serves immediately. |
| Its headroom leaves the pooled total | "Days of allowance left" describes the capacity actually in front of your devices. |
| It is dropped from the attention list | An account you switched off is not a fault. |

The state is stored in `HYDRA_ACCOUNTS_FILE` and survives a restart. An account stored before the switch existed reads as on.

## Remove an account

Remove it on the Accounts page (`DELETE /api/accounts/{label}`). Its in-memory sign-in token is revoked and forgotten.

## The last account is protected

You cannot remove the only account, or switch off or remove the only one taking traffic. Either would empty the pool, turning a failure into a dropped DNS answer.

## Where accounts are stored

`HYDRA_ADGUARD_ACCOUNTS` is only the **seed and the floor**:

- it fills `HYDRA_ACCOUNTS_FILE` on first run;
- the service falls back to it if that file cannot be read or is empty (the file is left alone).

Once the file exists it is authoritative, even when it disagrees with the variable. Otherwise the next restart would undo a removal made in the UI.

The file holds AdGuard passwords in plain text, deliberately. They are already plain text in the host env file and process environment. The file sits in the systemd `StateDirectory` (0700, service-owned) and is written 0600. Encrypting it with a key kept beside it would protect nothing.

For the same reason it is **not** mirrored to Postgres, unlike devices and metrics, which hold identifiers and counters rather than logins. A rebuilt host needs its accounts re-entered.

## Sign-in survives restarts

Each account signs in with its password once. The refresh token AdGuard returns is saved to `adguard-sessions.json` next to `HYDRA_ACCOUNTS_FILE` (0600, keyed by username; `HYDRA_SESSIONS_FILE` moves it). After a restart the account uses the token and does not send its password.

- A rate limit, 5xx or network error never discards the token. The account backs off and retries it.
- Only AdGuard rejecting it (400, 401, 403, `invalid_grant`) drops it and falls back to the password.
- The password must work once, because a token is only saved from a successful sign-in. An account whose password sign-in already needs 2FA has nothing to save until it signs in once without it.
- Deleting `adguard-sessions.json` costs one password sign-in per account on the next restart, nothing more.
- A failed sign-in backs off, starting at 10 seconds and doubling up to 30 minutes.
- Keep two-factor authentication **off**, so the password sign-in can succeed.

Why: a second factor can be asked for at any password sign-in. Tokens held only in memory were lost on a restart, every account had to send its password again, and AdGuard answered most with `2fa_required`. A refresh token is not asked for a second factor.

## Related

- [How the pool is balanced](../explanation/pooling.md#balancing-the-pool)
- [Configuration reference](../reference/configuration.md)
