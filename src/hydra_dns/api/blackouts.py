from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from .. import schedule
from ..blackouts import MAX_BLACKOUT_MINUTES
from ..store import StoreError
from .access import ReadDep, WriteDep
from .setup import _guard_writable

log = logging.getLogger(__name__)

router = APIRouter(tags=["blackouts"])


class StartBody(BaseModel):
    minutes: int | None = Field(default=None, ge=1, le=MAX_BLACKOUT_MINUTES)


class ScheduleBody(BaseModel):
    days: list[int] = Field(default_factory=list, max_length=7)
    starts_at: str = Field(default="", max_length=5)
    ends_at: str = Field(default="", max_length=5)


def _listing(store) -> dict:
    moment = schedule.now()
    return {
        "blackouts": [item.as_dict(moment) for item in store.blackouts],
        "tags": store.tags(),
        "devices": {
            tag: [device.name for device in store.devices if tag in device.tags]
            for tag in store.tags()
        },
        "editable": store.writable,
        "timezone": str(schedule.zone()),
    }


async def _write(request: Request, change) -> dict:
    store = request.app.state.devices
    _guard_writable(store)
    try:
        await change(store)
    except StoreError as exc:
        raise HTTPException(
            status_code=400, detail={"code": "store_error", "message": str(exc)}
        ) from exc
    return _listing(store)


@router.get("/api/blackouts", dependencies=[ReadDep])
async def list_blackouts(request: Request) -> dict:
    return _listing(request.app.state.devices)


@router.put("/api/blackouts/{tag}", dependencies=[WriteDep])
async def start_blackout(request: Request, tag: str, body: StartBody) -> dict:
    listing = await _write(request, lambda store: store.start_blackout(tag, body.minutes))
    request.state.audit_detail = {"tag": tag, "minutes": body.minutes}
    log.info("blackout started for %s (%s)", tag, body.minutes or "until ended")
    return listing


@router.put("/api/blackouts/{tag}/schedule", dependencies=[WriteDep])
async def schedule_blackout(request: Request, tag: str, body: ScheduleBody) -> dict:
    listing = await _write(
        request,
        lambda store: store.schedule_blackout(tag, body.days, body.starts_at, body.ends_at),
    )
    request.state.audit_detail = {"tag": tag, **body.model_dump()}
    return listing


@router.post("/api/blackouts/{tag}/end", dependencies=[WriteDep])
async def end_blackout(request: Request, tag: str) -> dict:
    listing = await _write(request, lambda store: store.end_blackout(tag))
    request.state.audit_detail = {"tag": tag}
    log.info("blackout ended for %s", tag)
    return listing
