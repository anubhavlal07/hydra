from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import respx
from test_doh import client, mock_upstream

from hydra_dns.dismissal import AttentionDismissal

PASSWORD = "hunter2"
KOLKATA = ZoneInfo("Asia/Kolkata")


def at(hour: int, day: int = 20) -> dt.datetime:
    return dt.datetime(2026, 10, day, hour, 0, tzinfo=KOLKATA)


def test_nothing_is_dismissed_until_asked() -> None:
    assert AttentionDismissal().until(at(9)) is None


def test_a_dismissal_lasts_until_local_midnight() -> None:
    dismissal = AttentionDismissal()
    until = dismissal.dismiss(at(9))

    midnight = dt.datetime(2026, 10, 21, tzinfo=KOLKATA).timestamp()
    assert until == midnight
    assert dismissal.until(at(23)) == midnight


def test_a_dismissal_lapses_the_next_day() -> None:
    dismissal = AttentionDismissal()
    dismissal.dismiss(at(23))

    assert dismissal.until(at(0, day=21)) is None
    assert dismissal.until(at(23)) is None


async def signed_in(http) -> None:
    await http.post("/api/login", json={"password": PASSWORD})


@respx.mock
async def test_the_overview_reports_a_dismissal_made_over_the_api() -> None:
    mock_upstream()
    async with client() as http:
        await signed_in(http)
        before = (await http.get("/api/overview")).json()
        dismissed = await http.post("/api/attention/dismiss")
        after = (await http.get("/api/overview")).json()

    assert before["attention_dismissed_until"] is None
    assert dismissed.status_code == 200
    until = dismissed.json()["attention_dismissed_until"]
    assert until > 0
    assert after["attention_dismissed_until"] == until


@respx.mock
async def test_dismissing_needs_a_session() -> None:
    mock_upstream()
    async with client() as http:
        response = await http.post("/api/attention/dismiss")

    assert response.status_code == 401
