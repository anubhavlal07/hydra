from __future__ import annotations

import json
import os

import httpx
import pytest
import respx

from hydra_dns.adguard.auth import AuthError, TokenManager
from hydra_dns.adguard.sessions import SessionStore

TOKEN_URL = "https://api.adguard-dns.io/oapi/v1/oauth_token"
REVOKE_URL = "https://api.adguard-dns.io/oapi/v1/revoke_token"
USER = "first@example.test"


def granted(refresh: str = "r1") -> httpx.Response:
    return httpx.Response(
        200, json={"access_token": "a", "refresh_token": refresh, "expires_in": 604800}
    )


def two_factor() -> httpx.Response:
    return httpx.Response(
        401, json={"error_code": "2fa_required", "error_description": "2FA is required"}
    )


def grants(route: respx.Route) -> list[str]:
    return [dict(httpx.QueryParams(c.request.content.decode()))["grant_type"] for c in route.calls]


@pytest.fixture
def path(tmp_path):
    return tmp_path / "adguard-sessions.json"


@respx.mock
async def test_password_sign_in_saves_the_refresh_token(path):
    respx.post(TOKEN_URL).mock(return_value=granted("r1"))
    async with httpx.AsyncClient() as client:
        await TokenManager("alpha", USER, "pw", client, SessionStore(path)).token()

    saved = json.loads(path.read_text())
    assert saved["sessions"][USER]["refresh_token"] == "r1"
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600


@respx.mock
async def test_restart_signs_in_with_the_saved_token_not_the_password(path):
    SessionStore(path).put(USER, "r1")
    route = respx.post(TOKEN_URL).mock(return_value=granted("r2"))
    async with httpx.AsyncClient() as client:
        assert await TokenManager("alpha", USER, "pw", client, SessionStore(path)).token() == "a"

    assert grants(route) == ["refresh_token"]
    assert SessionStore(path).get(USER) == "r2"


@respx.mock
async def test_saved_token_survives_when_the_password_needs_2fa(path):
    SessionStore(path).put(USER, "r1")

    def answer(request: httpx.Request) -> httpx.Response:
        body = dict(httpx.QueryParams(request.content.decode()))
        return granted("r1") if body["grant_type"] == "refresh_token" else two_factor()

    respx.post(TOKEN_URL).mock(side_effect=answer)
    async with httpx.AsyncClient() as client:
        assert await TokenManager("alpha", USER, "pw", client, SessionStore(path)).token() == "a"


@pytest.mark.parametrize(
    "failure",
    [httpx.Response(429), httpx.Response(503), httpx.ConnectError("down")],
    ids=["rate-limited", "server-error", "network"],
)
@respx.mock
async def test_transient_refresh_failure_keeps_the_token_and_skips_the_password(path, failure):
    SessionStore(path).put(USER, "r1")
    route = respx.post(TOKEN_URL).mock(side_effect=[failure])
    async with httpx.AsyncClient() as client:
        with pytest.raises(AuthError):
            await TokenManager("alpha", USER, "pw", client, SessionStore(path)).token()

    assert grants(route) == ["refresh_token"]
    assert SessionStore(path).get(USER) == "r1"


@respx.mock
async def test_rejected_refresh_token_is_dropped_and_the_password_used(path):
    SessionStore(path).put(USER, "stale")
    route = respx.post(TOKEN_URL).mock(
        side_effect=[httpx.Response(400, json={"error": "invalid_grant"}), granted("fresh")]
    )
    async with httpx.AsyncClient() as client:
        await TokenManager("alpha", USER, "pw", client, SessionStore(path)).token()

    assert grants(route) == ["refresh_token", "password"]
    assert SessionStore(path).get(USER) == "fresh"


@respx.mock
async def test_rejected_refresh_with_2fa_password_leaves_nothing_saved(path):
    SessionStore(path).put(USER, "stale")
    respx.post(TOKEN_URL).mock(side_effect=[httpx.Response(401), two_factor()])
    async with httpx.AsyncClient() as client:
        with pytest.raises(AuthError):
            await TokenManager("alpha", USER, "pw", client, SessionStore(path)).token()

    assert SessionStore(path).get(USER) == ""


@respx.mock
async def test_revoking_an_account_forgets_its_saved_token(path):
    store = SessionStore(path)
    store.put(USER, "r1")
    store.put("second@example.test", "r9")
    revoke = respx.post(REVOKE_URL).mock(return_value=httpx.Response(200))
    async with httpx.AsyncClient() as client:
        await TokenManager("alpha", USER, "pw", client, store).revoke()

    assert revoke.called
    reloaded = SessionStore(path)
    assert reloaded.get(USER) == ""
    assert reloaded.get("second@example.test") == "r9"


def test_unreadable_file_starts_empty_and_is_left_alone(path):
    path.write_text("{not json")
    store = SessionStore(path)
    assert store.get(USER) == ""
    assert store.last_error
    assert path.read_text() == "{not json"


def test_no_path_keeps_tokens_in_memory_only(tmp_path):
    store = SessionStore(None)
    store.put(USER, "r1")
    assert store.get(USER) == "r1"
    assert list(tmp_path.iterdir()) == []


def test_default_path_sits_next_to_the_accounts_file(monkeypatch, tmp_path):
    import dataclasses

    from hydra_dns.adguard import sessions

    monkeypatch.setattr(
        sessions,
        "settings",
        dataclasses.replace(
            sessions.settings, accounts_file=str(tmp_path / "accounts.json"), sessions_file=""
        ),
    )
    assert sessions.sessions_path() == tmp_path / "adguard-sessions.json"
