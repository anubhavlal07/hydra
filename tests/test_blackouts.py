from __future__ import annotations

import datetime as dt
import time
from dataclasses import replace

import httpx
import pytest

from hydra_dns import schedule
from hydra_dns import store as store_module
from hydra_dns.blackouts import FOREVER, Blackout, keeps_resolving
from hydra_dns.config import DeviceConfig
from hydra_dns.resolver.cache import AnswerCache
from hydra_dns.resolver.metrics import Metrics
from hydra_dns.resolver.service import Resolver, build_query
from hydra_dns.resolver.upstream import UpstreamPool
from hydra_dns.store import Device, DeviceStore, StoreError


def at(hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2024, 1, 1, hour, minute, tzinfo=dt.UTC)


def build() -> DeviceStore:
    store = DeviceStore(httpx.AsyncClient(), [DeviceConfig(id="tv", name="TV")])
    store._adopt(
        [
            Device(id="tv", name="TV", source="env", tags=("kids",)),
            Device(id="laptop", name="Laptop", source="env", tags=("work",)),
        ]
    )
    return store


def backed(monkeypatch: pytest.MonkeyPatch) -> tuple[DeviceStore, dict]:
    store = build()
    rows: dict[str, dict] = {}

    async def rpc(function: str, payload: dict) -> object:
        if function == store_module.FN_BLACKOUT_SET:
            rows[payload["p_tag"]] = {key[2:]: value for key, value in payload.items()}
        elif function == store_module.FN_BLACKOUT_REMOVE:
            rows.pop(payload["p_tag"], None)
        return list(rows.values())

    monkeypatch.setattr(store, "_rpc", rpc)
    return store, rows


def test_a_manual_blackout_ends_when_its_timer_does() -> None:
    item = Blackout(tag="kids", manual_until=at(10).timestamp())

    assert item.active(at(9, 59))
    assert not item.active(at(10))


def test_a_blackout_without_a_timer_stays_on() -> None:
    assert Blackout(tag="kids", manual_until=FOREVER).active(at(3))


def test_a_scheduled_blackout_follows_its_window_past_midnight() -> None:
    item = Blackout(tag="kids", starts_at="22:00", ends_at="06:00")

    assert item.active(at(23))
    assert item.active(at(5, 59))
    assert not item.active(at(6))
    assert item.window_end(at(23)) == (at(6) + dt.timedelta(days=1)).timestamp()


def test_a_schedule_without_both_times_never_blacks_out() -> None:
    assert not Blackout(tag="kids").active(at(12))
    assert not Blackout(tag="kids", starts_at="22:00").active(at(23))


def test_hydra_keeps_resolving_its_own_addresses(monkeypatch: pytest.MonkeyPatch) -> None:
    from hydra_dns import blackouts

    monkeypatch.setattr(
        blackouts,
        "settings",
        type(
            "S",
            (),
            {
                "dot_base_domain": "dot.example.com",
                "public_api_base": "https://api.example.com",
                "cors_origins": ["https://panel.example.com"],
            },
        )(),
    )

    assert keeps_resolving("api.example.com")
    assert keeps_resolving("panel.example.com")
    assert keeps_resolving("abc.dot.example.com")
    assert not keeps_resolving("example.com")


async def test_only_devices_with_the_tag_are_blacked_out(monkeypatch) -> None:
    store, _ = backed(monkeypatch)
    await store.start_blackout("kids", 15)

    assert store.blacked_out("tv") == "kids"
    assert store.blacked_out("laptop") is None

    await store.end_blackout("kids")
    assert store.blacked_out("tv") is None
    assert store.blackouts == []


async def test_ending_during_a_window_keeps_the_schedule(monkeypatch) -> None:
    store, rows = backed(monkeypatch)
    now = schedule.now()
    starts = (now - dt.timedelta(hours=1)).strftime("%H:%M")
    ends = (now + dt.timedelta(hours=1)).strftime("%H:%M")
    await store.schedule_blackout("kids", [], starts, ends)
    assert store.blacked_out("tv") == "kids"

    await store.end_blackout("kids")

    assert store.blacked_out("tv") is None
    assert rows["kids"]["starts_at"] == starts
    assert rows["kids"]["skip_until"] > time.time()

    await store.schedule_blackout("kids", [], "", "")
    assert rows == {}


async def test_a_blackout_needs_a_tag_a_device_carries(monkeypatch) -> None:
    store, _ = backed(monkeypatch)

    with pytest.raises(StoreError):
        await store.start_blackout("nobody", 15)
    with pytest.raises(StoreError):
        await store.schedule_blackout("kids", [], "22:00", "22:00")


async def test_a_failed_read_never_lifts_a_blackout(monkeypatch) -> None:
    store, _ = backed(monkeypatch)
    await store.start_blackout("kids", None)

    async def broken(function: str, payload: dict) -> object:
        raise StoreError("down")

    monkeypatch.setattr(store, "_rpc", broken)
    await store._sync_blackouts()

    assert store.blacked_out("tv") == "kids"


async def test_a_blackout_survives_a_restart(monkeypatch, tmp_path) -> None:
    path = tmp_path / "devices.json"
    monkeypatch.setattr(
        store_module,
        "settings",
        replace(store_module.settings, device_cache_file=str(path)),
    )
    store, _ = backed(monkeypatch)
    await store.start_blackout("kids", None)

    restarted = DeviceStore(httpx.AsyncClient(), [])
    restarted._restore_blackouts()
    restarted._adopt([Device(id="tv", name="TV", tags=("kids",))])

    assert restarted.blacked_out("tv") == "kids"


async def test_a_blacked_out_device_is_refused_without_asking_upstream(monkeypatch) -> None:
    store, _ = backed(monkeypatch)
    await store.start_blackout("kids", 15)
    async with httpx.AsyncClient() as http:
        resolver = Resolver(
            AnswerCache(max_entries=10, min_ttl=30, max_ttl=60),
            UpstreamPool(http, timeout_s=1),
            Metrics(),
            store,
        )
        result = await resolver.resolve(build_query("example.com", "A"), "tv")

    assert result.blocked
    assert result.upstream.startswith("blackout kids")
