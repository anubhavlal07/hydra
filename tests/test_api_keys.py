from __future__ import annotations

import contextlib
import json

import httpx
import respx
from test_doh import client, mock_upstream

from hydra_dns.adguard.client import API_BASE, AdGuardAccount
from hydra_dns.config import AccountConfig

PASSWORD = "hunter2"
USER = "first@example.test"


def config(api_key: str = "") -> AccountConfig:
    return AccountConfig(label="one", username=USER, password="pw", api_key=api_key)


@respx.mock
async def test_an_account_with_a_key_never_signs_in() -> None:
    sign_in = respx.post(f"{API_BASE}/oapi/v1/oauth_token")
    limits = respx.get(f"{API_BASE}/oapi/v1/account/limits").mock(
        return_value=httpx.Response(200, json={})
    )
    async with httpx.AsyncClient() as http:
        account = AdGuardAccount(config("k1"), http)
        await account._request("GET", "/oapi/v1/account/limits")

    assert sign_in.call_count == 0
    assert limits.calls.last.request.headers["authorization"] == "ApiKey k1"
    assert account.snapshot()["auth"]["authenticated"] is True


@respx.mock
async def test_a_rejected_key_is_reported() -> None:
    respx.get(f"{API_BASE}/oapi/v1/account/limits").mock(return_value=httpx.Response(401))
    async with httpx.AsyncClient() as http:
        account = AdGuardAccount(config("k1"), http)
        with contextlib.suppress(Exception):
            await account._request("GET", "/oapi/v1/account/limits")

    assert account.snapshot()["auth"]["status"] == "error"


@respx.mock
async def test_a_key_is_saved_only_for_its_own_account(monkeypatch, tmp_path) -> None:
    mock_upstream()
    owner = respx.get(f"{API_BASE}/oapi/v2/devices")
    owner.side_effect = [
        httpx.Response(200, json={"items": [{"id": "someone-else"}]}),
        httpx.Response(200, json={"items": [{"id": "dev1"}]}),
    ]
    async with client() as http:
        from hydra_dns import accounts_store
        from hydra_dns.main import app

        path = tmp_path / "accounts.json"
        monkeypatch.setattr(
            accounts_store,
            "settings",
            type("S", (), {"accounts_file": str(path)})(),
        )
        app.state.manager.accounts = [AdGuardAccount(config(), app.state.http)]
        app.state.manager.accounts[0].device_id = "dev1"
        app.state.account_store._accounts = [config()]
        await http.post("/api/login", json={"password": PASSWORD})
        wrong = await http.put("/api/accounts/one/api-key", json={"api_key": "k1"})
        right = await http.put("/api/accounts/one/api-key", json={"api_key": "k1"})

    assert wrong.status_code == 400
    assert right.status_code == 200
    assert right.json()["account"]["api_key"] is True
    assert "k1" not in right.text
    assert json.loads(path.read_text())["accounts"][0]["api_key"] == "k1"
